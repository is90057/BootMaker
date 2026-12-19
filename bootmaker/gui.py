"""PyQt6 主視窗。"""

from __future__ import annotations

import os

from PyQt6.QtCore import QLibraryInfo, QProcess, QProcessEnvironment, QSettings, Qt, QTimer, QTranslator, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDropEvent, QFont, QTextCursor
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__, catalog, checksum, i18n, image, system
from .splash import make_splash
from .i18n import WEBSITE, tr
from .image import ImageInfo
from .worker import PROGRESS_SCALE, HashWorker, InspectWorker, RestoreWorker, WriteWorker

GB = 1000**3
_INFO_NOTES = {"n_winpe", "n_batocera", "n_batocera_secureboot"}  # 說明性質的提示 (灰色 ℹ️)，其餘為警告 (橘色 ⚠️)
_settings = QSettings("siomue", APP_NAME)
_qt_translator: QTranslator | None = None


def apply_language(code: str) -> None:
    """切換程式語言，並載入 Qt 內建按鈕 (是/否/取消…) 的翻譯。"""
    global _qt_translator
    i18n.set_language(code)
    app = QApplication.instance()
    if app is None:
        return
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    qm = {"zh_TW": "qtbase_zh_TW", "zh_CN": "qtbase_zh_CN", "ja": "qtbase_ja"}.get(code)
    if qm:
        t = QTranslator(app)
        if t.load(qm, QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(t)
            _qt_translator = t


def _accepts(path: str) -> bool:
    low = path.lower()
    return low.endswith(image.IMAGE_EXTS) or low.endswith(tuple(image.COMPRESSED_EXTS))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(780, 720)
        self.resize(860, 860)
        self.setAcceptDrops(True)

        self.info: ImageInfo | None = None
        self.image_error = ""
        self.expected: tuple[str, str] | None = None  # (hash, 校驗檔)
        self.actual_hash = ""
        self.inspect_worker: InspectWorker | None = None
        self.hash_worker: HashWorker | None = None
        self.write_worker: WriteWorker | None = None
        self.restore_worker: RestoreWorker | None = None
        self.brew_proc: QProcess | None = None
        self.disks: list[system.Disk] = []

        self._build_ui()
        self._build_menu()
        self.retranslate_ui()

        self.disk_timer = QTimer(self)
        self.disk_timer.timeout.connect(self._auto_refresh)
        self.disk_timer.start(3000)

    # ------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)

        h = QHBoxLayout()
        self.title_label = QLabel()
        f = self.title_label.font()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        self.title_label.setFont(f)
        h.addWidget(self.title_label)
        h.addStretch(1)
        self.lang_label = QLabel()
        self.lang_combo = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.lang_combo.addItem(name, code)
        self.lang_combo.setCurrentIndex(list(i18n.LANGUAGES).index(i18n.current()))
        self.lang_combo.currentIndexChanged.connect(self._language_changed)
        h.addWidget(self.lang_label)
        h.addWidget(self.lang_combo)
        root.addLayout(h)

        # 1. 映像檔
        self.g_img = QGroupBox()
        v = QVBoxLayout(self.g_img)
        h = QHBoxLayout()
        self.img_edit = QLineEdit()
        self.img_edit.setReadOnly(True)
        self.btn_img = QPushButton()
        self.btn_img.clicked.connect(self.choose_image)
        self.btn_get = QPushButton()
        self.btn_get.clicked.connect(lambda: self.menu_live.exec(
            self.btn_get.mapToGlobal(self.btn_get.rect().bottomLeft())))
        h.addWidget(self.img_edit, 1)
        h.addWidget(self.btn_img)
        h.addWidget(self.btn_get)
        v.addLayout(h)
        self.img_info = QLabel("")
        self.img_info.setWordWrap(True)
        self.img_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.img_info)
        h = QHBoxLayout()
        self.hash_edit = QLineEdit()
        self.hash_edit.textChanged.connect(self._render_hash)
        self.btn_hash = QPushButton()
        self.btn_hash.clicked.connect(self.start_hash)
        h.addWidget(self.hash_edit, 1)
        h.addWidget(self.btn_hash)
        v.addLayout(h)
        self.hash_label = QLabel("")
        self.hash_label.setWordWrap(True)
        self.hash_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.hash_label)
        root.addWidget(self.g_img)

        # 2. USB
        self.g_usb = QGroupBox()
        h = QHBoxLayout(self.g_usb)
        self.disk_combo = QComboBox()
        self.disk_combo.currentIndexChanged.connect(self._disk_changed)
        self.btn_refresh = QPushButton()
        self.btn_refresh.clicked.connect(lambda: self.refresh_disks(force=True))
        h.addWidget(self.disk_combo, 1)
        h.addWidget(self.btn_refresh)
        root.addWidget(self.g_usb)

        # 3. 選項
        self.g_opt = QGroupBox()
        v = QVBoxLayout(self.g_opt)
        self.chk_verify = QCheckBox()
        self.chk_verify.setChecked(True)
        v.addWidget(self.chk_verify)
        h = QHBoxLayout()
        self.chk_persist = QCheckBox()
        self.chk_persist.toggled.connect(self._update_persist_ui)
        self.spin_persist = QSpinBox()
        self.spin_persist.setRange(0, 4096)
        self.spin_persist.setSuffix(" GB")
        self.spin_persist.setMinimumWidth(160)
        self.spin_label = QLabel()
        h.addWidget(self.chk_persist)
        h.addStretch(1)
        h.addWidget(self.spin_label)
        h.addWidget(self.spin_persist)
        v.addLayout(h)
        h = QHBoxLayout()
        self.persist_hint = QLabel()
        self.persist_hint.setWordWrap(True)
        self.persist_hint.setStyleSheet("color: gray;")
        self.btn_mke2fs = QPushButton()
        self.btn_mke2fs.clicked.connect(self.install_e2fsprogs)
        h.addWidget(self.persist_hint, 1)
        h.addWidget(self.btn_mke2fs, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(h)
        # ReactOS 0.4.16+：預設改用 RAM 磁碟開機 (避開 xHCI 0x7B)，只對有該項目的映像顯示
        self.chk_reactos = QCheckBox()
        self.chk_reactos.setChecked(True)
        self.chk_reactos.setVisible(False)
        v.addWidget(self.chk_reactos)
        self.chk_eject = QCheckBox()
        self.chk_eject.setChecked(True)
        self.chk_eject.setVisible(system.IS_MAC)  # Windows 寫完直接拔除即可
        v.addWidget(self.chk_eject)
        h = QHBoxLayout()
        self.fda_label = QLabel()
        self.fda_label.setWordWrap(True)
        self.btn_fda = QPushButton()
        self.btn_fda.clicked.connect(system.open_fda_settings)
        h.addWidget(self.fda_label, 1)
        h.addWidget(self.btn_fda, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(h)
        root.addWidget(self.g_opt)

        # 進度
        self.stage_label = QLabel()
        f = self.stage_label.font()
        f.setBold(True)
        self.stage_label.setFont(f)
        root.addWidget(self.stage_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, PROGRESS_SCALE)
        self.progress.setFormat("%p%")
        root.addWidget(self.progress)
        self.speed_label = QLabel("")
        root.addWidget(self.speed_label)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        mono = QFont("Consolas" if system.IS_WIN else "Menlo")
        mono.setPointSize(11)
        self.log_view.setFont(mono)
        self.log_view.setMinimumHeight(110)
        root.addWidget(self.log_view, 1)

        h = QHBoxLayout()
        self.btn_restore = QPushButton()
        self.btn_restore.clicked.connect(self.start_restore)
        h.addWidget(self.btn_restore)
        h.addStretch(1)
        self.btn_cancel = QPushButton()
        self.btn_cancel.clicked.connect(self.cancel_write)
        self.btn_cancel.setEnabled(False)
        self.btn_start = QPushButton()
        self.btn_start.setDefault(True)
        self.btn_start.setMinimumWidth(140)
        self.btn_start.clicked.connect(self.start_write)
        h.addWidget(self.btn_cancel)
        h.addWidget(self.btn_start)
        root.addLayout(h)

        self.footer = QLabel()
        self.footer.setOpenExternalLinks(True)
        self.footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.footer.setStyleSheet("color: gray;")
        root.addWidget(self.footer)

        self.setCentralWidget(central)

    def _build_menu(self) -> None:
        self.menu_live = self.menuBar().addMenu("")
        self.menu_help = self.menuBar().addMenu("")
        self.act_about = QAction(self)
        self.act_about.setMenuRole(QAction.MenuRole.AboutRole)
        self.act_about.triggered.connect(self.show_about)
        self.act_web = QAction(self)
        self.act_web.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(WEBSITE)))
        self.menu_help.addAction(self.act_web)
        self.menu_help.addAction(self.act_about)

    def _fill_live_menu(self) -> None:
        self.menu_live.clear()
        for cat in catalog.CATEGORIES:
            sub = self.menu_live.addMenu(tr(f"cat_{cat}"))
            for os_ in catalog.CATALOG:
                if os_.category != cat:
                    continue
                text = os_.name + ("  ★" if os_.persistence else "")
                act = sub.addAction(text)
                act.triggered.connect(lambda _=False, u=os_.url: QDesktopServices.openUrl(QUrl(u)))
        self.menu_live.addSeparator()
        note = self.menu_live.addAction(tr("cat_note"))
        note.setEnabled(False)

    def retranslate_ui(self) -> None:
        self.setWindowTitle(f"{tr('app_title')}  v{__version__}")
        self.title_label.setText(tr("app_title"))
        self.lang_label.setText(tr("language") + ":")
        self.g_img.setTitle(tr("grp_img"))
        self.img_edit.setPlaceholderText(tr("img_placeholder"))
        self.btn_img.setText(tr("browse"))
        self.btn_get.setText(tr("get_live"))
        self.btn_get.setToolTip(tr("get_live_tip"))
        self.hash_edit.setPlaceholderText(tr("hash_placeholder"))
        self.btn_hash.setText(tr("hash_btn"))
        self.g_usb.setTitle(tr("grp_usb"))
        self.btn_refresh.setText(tr("refresh"))
        self.g_opt.setTitle(tr("grp_opt"))
        self.chk_verify.setText(tr("opt_verify"))
        self.chk_persist.setText(tr("opt_persist"))
        self.chk_persist.setToolTip(tr("opt_persist_tip"))
        self.spin_label.setText(tr("persist_size"))
        self.spin_persist.setSpecialValueText(tr("persist_all"))
        self.chk_eject.setText(tr("opt_eject"))
        self.chk_reactos.setText(tr("opt_reactos_ramdisk"))
        self.btn_mke2fs.setText(tr("brew_btn"))
        self.btn_fda.setText(tr("open_settings"))
        self.btn_restore.setText(tr("restore_btn"))
        self.btn_restore.setToolTip(tr("restore_tip"))
        self.btn_cancel.setText(tr("cancel"))
        self.btn_start.setText(tr("start"))
        self.footer.setText(f"{APP_NAME} v{__version__}　·　{tr('website')}: <a href='{WEBSITE}'>{WEBSITE}</a>")
        self.menu_live.setTitle(tr("menu_live"))
        self._fill_live_menu()
        self.menu_help.setTitle(tr("menu_help"))
        self.act_about.setText(tr("menu_about"))
        self.act_web.setText(tr("menu_website"))
        if not self.busy:
            self.stage_label.setText(tr("ready"))
        self.update_fda_status()
        self.update_mke2fs_status()
        self._render_info()
        self._render_hash()
        self.refresh_disks(force=True)

    def _language_changed(self) -> None:
        code = self.lang_combo.currentData()
        _settings.setValue("language", code)
        apply_language(code)
        self.retranslate_ui()

    def show_about(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(tr("menu_about"))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(tr("about_body", version=__version__, url=WEBSITE))
        box.exec()

    def append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    @property
    def busy(self) -> bool:
        return any(w is not None and w.isRunning()
                   for w in (self.write_worker, self.restore_worker))

    def update_buttons(self) -> None:
        inspecting = self.inspect_worker is not None and self.inspect_worker.isRunning()
        hashing = self.hash_worker is not None and self.hash_worker.isRunning()
        self.btn_start.setEnabled(not self.busy and not inspecting and not hashing and self.info is not None
                                  and self.selected_disk() is not None)
        self.btn_cancel.setEnabled((self.write_worker is not None and self.write_worker.isRunning())
                                   or hashing)
        self.btn_restore.setEnabled(not self.busy and self.selected_disk() is not None)
        self.btn_hash.setEnabled(not self.busy and not hashing and self.info is not None)
        files_mode = self.info is not None and self.info.write_mode == "files"
        self.chk_verify.setEnabled(not self.busy and not files_mode)
        self.chk_verify.setToolTip(tr("verify_files_tip") if files_mode else "")
        ramdisk = self.info.reactos_ramdisk if self.info is not None else ""
        self.chk_reactos.setVisible(bool(ramdisk))
        self.chk_reactos.setEnabled(not self.busy)
        self.chk_reactos.setToolTip(tr("opt_reactos_ramdisk_tip", entry=ramdisk) if ramdisk else "")
        self._update_persist_ui()

    # ------------------------------------------------------------ 權限 / 工具

    def update_fda_status(self) -> None:
        if system.IS_WIN:
            admin = system.is_admin()
            self.fda_label.setVisible(not admin)
            self.fda_label.setText(tr("not_admin_win"))
            self.fda_label.setStyleSheet("color: #d33;")
            self.btn_fda.hide()
            return
        if system.has_full_disk_access():
            self.fda_label.hide()
            self.btn_fda.hide()
        else:
            self.fda_label.show()
            self.fda_label.setText(tr("fda_missing", app=system.host_app()))
            self.btn_fda.show()

    def _permission_problem(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("fda_title"))
        box.setText(tr("fda_body", app=system.host_app()))
        b_open = box.addButton(tr("open_settings"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is b_open:
            system.open_fda_settings()

    def update_mke2fs_status(self) -> None:
        path = system.find_mke2fs()
        if path or not system.IS_MAC:
            self.btn_mke2fs.hide()
        else:
            self.btn_mke2fs.show()
            has_brew = system.find_brew() is not None
            self.btn_mke2fs.setEnabled(has_brew)
            self.btn_mke2fs.setToolTip("" if has_brew else tr("brew_missing"))
        self._update_persist_ui()

    def install_e2fsprogs(self) -> None:
        brew = system.find_brew()
        if not brew:
            return
        self.btn_mke2fs.setEnabled(False)
        self.append_log("$ brew install e2fsprogs")
        self.brew_proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PATH", "/opt/homebrew/bin:/usr/local/bin:" + env.value("PATH"))
        env.insert("HOMEBREW_NO_AUTO_UPDATE", "1")
        self.brew_proc.setProcessEnvironment(env)
        self.brew_proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.brew_proc.readyReadStandardOutput.connect(
            lambda: self.append_log(
                bytes(self.brew_proc.readAllStandardOutput()).decode(errors="replace").rstrip()))
        self.brew_proc.finished.connect(self._brew_done)
        self.brew_proc.start(brew, ["install", "e2fsprogs"])

    def _brew_done(self, code: int, _status) -> None:
        self.append_log(tr("brew_installed") if code == 0 else tr("brew_failed", code=code))
        self.update_mke2fs_status()

    # ------------------------------------------------------------ 映像檔

    def choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("choose_img_title"), os.path.expanduser("~/Downloads"),
            f"{tr('img_filter')} ({image.FILE_FILTER});;{tr('all_files')} (*)")
        if path:
            self.load_image(path)

    def dragEnterEvent(self, e: QDragEnterEvent) -> None:
        urls = e.mimeData().urls()
        if urls and _accepts(urls[0].toLocalFile()) and not self.busy:
            e.acceptProposedAction()

    def dropEvent(self, e: QDropEvent) -> None:
        self.load_image(e.mimeData().urls()[0].toLocalFile())

    def load_image(self, path: str) -> None:
        if self.busy or (self.inspect_worker and self.inspect_worker.isRunning()):
            return
        if self.hash_worker and self.hash_worker.isRunning():
            self.hash_worker.cancel()
            self.hash_worker.wait()
        self.img_edit.setText(path)
        self.info = None
        self.image_error = ""
        self.expected = None
        self.actual_hash = ""
        self.hash_edit.clear()
        self.img_info.setText(tr("analyzing"))
        self.inspect_worker = InspectWorker(path)
        self.inspect_worker.done.connect(self._inspected)
        self.inspect_worker.start()
        self.update_buttons()

    def _inspected(self, info: ImageInfo | None, expected, err: str) -> None:
        if info is None:
            self.image_error = err
            self.append_log(tr("img_invalid", err=err))
        else:
            self.info = info
            self.expected = expected
            self.append_log(tr("img_loaded", path=info.path))
            if expected:
                self.append_log(tr("hash_found", file=os.path.basename(expected[1])))
        self._render_info()
        self._render_hash()
        self._update_spin_range()
        self.update_buttons()

    def _render_info(self) -> None:
        info = self.info
        if self.image_error:
            self.img_info.setText(f"<span style='color:#d33'>❌ {self.image_error}</span>")
            return
        if info is None:
            if not (self.inspect_worker and self.inspect_worker.isRunning()):
                self.img_info.setText("")
            return
        yes, no = "✅", "—"
        size = image.human_size(info.need_size) if info.need_size else tr("unknown")
        if info.write_mode == "files":
            kind = tr("kind_winpe")
        else:
            kind = "ISO (isohybrid)" if info.is_iso else tr("disk_image")
        if info.compression:
            kind += f" · {info.compression}"
        lines = [tr("info_summary", name=info.name, kind=kind, size=size)]
        if info.volume_id and info.volume_id != info.name:
            lines.append(tr("info_label", label=info.volume_id))
        boot = [f"BIOS {yes if info.bios_boot else no}", f"UEFI {yes if info.uefi_boot else no}"]
        if info.efi_arch:
            boot.append("EFI: " + ", ".join(info.efi_arch))
        table = {"gpt": "GPT", "mbr": "MBR"}.get(info.table.scheme, "?")
        if info.write_mode == "files":
            table = "MBR + FAT32"
        lines.append(tr("info_boot", boot="　".join(boot), table=table))
        cfg = info.persistence
        if info.builtin_storage:
            lines.append(tr("info_persist_builtin", label=info.builtin_storage))
        else:
            lines.append(tr("info_persist_yes", label=cfg["label"]) if cfg else tr("info_persist_no"))
        for key, kw in info.notes:
            if key in _INFO_NOTES:
                lines.append(f"<span style='color:gray'>ℹ️ {tr(key, **kw)}</span>")
            else:
                lines.append(f"<span style='color:#c80'>⚠️ {tr(key, **kw)}</span>")
        self.img_info.setText("<br>".join(lines))

    # ------------------------------------------------------------ SHA-256

    def _expected_hash(self) -> tuple[str | None, str]:
        typed = checksum.normalize(self.hash_edit.text())
        if typed:
            return typed, tr("hash_src_typed")
        if self.expected:
            return self.expected[0], os.path.basename(self.expected[1])
        return None, ""

    def _render_hash(self) -> None:
        self._render_hash_text()
        self.hash_label.setVisible(bool(self.hash_label.text()))

    def _render_hash_text(self) -> None:
        want, src = self._expected_hash()
        if self.hash_worker and self.hash_worker.isRunning():
            self.hash_label.setText(tr("hash_running"))
            return
        if not self.actual_hash:
            self.hash_label.setText(tr("hash_expected", src=src, hash=want) if want else "")
            return
        if want is None:
            self.hash_label.setText(tr("hash_actual", hash=self.actual_hash))
        elif want == self.actual_hash:
            self.hash_label.setText(f"<span style='color:#2a2'>✅ {tr('hash_match', src=src)}</span>")
        else:
            self.hash_label.setText(
                f"<span style='color:#d33'>❌ {tr('hash_mismatch', src=src, want=want, got=self.actual_hash)}</span>")

    def hash_status(self) -> str:
        """'match' / 'mismatch' / 'unchecked'"""
        want, _ = self._expected_hash()
        if not self.actual_hash or want is None:
            return "unchecked"
        return "match" if want == self.actual_hash else "mismatch"

    def start_hash(self) -> None:
        if not self.info or self.busy:
            return
        self.actual_hash = ""
        self.stage_label.setText(tr("hash_stage"))
        self.progress.setValue(0)
        self.speed_label.setText("")
        w = HashWorker(self.info.path)
        w.progress.connect(self.progress.setValue)
        w.done.connect(self._hash_done)
        self.hash_worker = w
        w.start()
        self._render_hash()
        self.update_buttons()

    def _hash_done(self, digest: str, err: str) -> None:
        if self.hash_worker:
            self.hash_worker.wait()
        self.hash_worker = None
        self.actual_hash = digest
        if err:
            self.append_log(tr("w_error", e=err))
        else:
            self.append_log(f"SHA-256: {digest}")
        self.stage_label.setText(tr("ready"))
        self._render_hash()
        self.update_buttons()

    # ------------------------------------------------------------ 磁碟 / Persistence

    def selected_disk(self) -> system.Disk | None:
        idx = self.disk_combo.currentIndex()
        if 0 <= idx < len(self.disks):
            return self.disks[idx]
        return None

    def _auto_refresh(self) -> None:
        if not self.busy:
            self.refresh_disks()
            self.update_fda_status()

    def refresh_disks(self, force: bool = False) -> None:
        disks = system.list_external_disks()
        if not force and disks == self.disks and self.disk_combo.count():
            return
        prev = self.selected_disk()
        self.disks = disks
        self.disk_combo.blockSignals(True)
        self.disk_combo.clear()
        if not disks:
            self.disk_combo.addItem(tr("no_disk"))
            self.disk_combo.setEnabled(False)
        else:
            self.disk_combo.setEnabled(not self.busy)
            for d in disks:
                self.disk_combo.addItem(d.label)
            if prev in disks:
                self.disk_combo.setCurrentIndex(disks.index(prev))
        self.disk_combo.blockSignals(False)
        self._disk_changed()

    def _disk_changed(self) -> None:
        self._update_spin_range()
        self.update_buttons()

    def _free_after_image(self) -> int | None:
        disk, info = self.selected_disk(), self.info
        if not disk or not info or info.data_size is None:
            return None
        return disk.size - info.data_size

    def _update_spin_range(self) -> None:
        free = self._free_after_image()
        if free is not None and free > 0:
            self.spin_persist.setMaximum(max(int(free // GB), 0))

    def _update_persist_ui(self) -> None:
        info = self.info
        cfg = info.persistence if info else None
        has_tool = system.find_mke2fs() is not None
        free = self._free_after_image()
        possible = (cfg is not None and has_tool and not self.busy
                    and (free is None or free >= 1 * GB))
        self.chk_persist.setEnabled(possible)
        if not possible and self.chk_persist.isChecked():
            self.chk_persist.setChecked(False)
        self.spin_persist.setEnabled(possible and self.chk_persist.isChecked())
        if cfg is None:
            self.persist_hint.setText(tr("persist_hint_none"))
        elif not has_tool:
            self.persist_hint.setText(tr("persist_hint_tool" if system.IS_MAC else "persist_hint_win"))
        else:
            self.persist_hint.setText(tr("persist_hint", label=cfg["label"], param=cfg["param"]))

    # ------------------------------------------------------------ 製作

    def start_write(self) -> None:
        disk, info = self.selected_disk(), self.info
        if not disk or not info:
            return
        if info.need_size is not None and info.need_size > disk.size:
            QMessageBox.warning(self, tr("small_usb_title"), tr(
                "small_usb_body", need=image.human_size(info.need_size), have=image.human_size(disk.size)))
            return
        if self.hash_status() == "mismatch":
            ans = QMessageBox.warning(
                self, tr("hash_bad_title"), tr("hash_bad_body"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if ans != QMessageBox.StandardButton.Yes:
                return

        ans = QMessageBox.warning(
            self, tr("erase_title"), tr("erase_body", disk=disk.label, name=info.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if ans != QMessageBox.StandardButton.Yes:
            return

        persist = self.chk_persist.isEnabled() and self.chk_persist.isChecked()
        self.log_view.clear()
        self.progress.setValue(0)
        self.speed_label.setText("")
        self._set_inputs_enabled(False)

        w = WriteWorker(info, disk, verify=self.chk_verify.isChecked(), persist=persist,
                        persist_bytes=self.spin_persist.value() * GB, eject=self.chk_eject.isChecked(),
                        reactos_ramdisk=bool(info.reactos_ramdisk) and self.chk_reactos.isChecked())
        w.log.connect(self.append_log)
        w.stage.connect(self.stage_label.setText)
        w.stage.connect(lambda s: self.append_log(f"▶ {s}"))
        w.progress.connect(self.progress.setValue)
        w.speed.connect(self.speed_label.setText)
        w.permission_problem.connect(self._permission_problem)
        w.finished_ok.connect(self._write_done)
        self.write_worker = w
        w.start()
        self.update_buttons()

    def cancel_write(self) -> None:
        if self.hash_worker and self.hash_worker.isRunning():
            self.hash_worker.cancel()
        if self.write_worker and self.write_worker.isRunning():
            self.btn_cancel.setEnabled(False)
            self.stage_label.setText(tr("cancelling"))
            self.write_worker.cancel()

    def _write_done(self, ok: bool, msg: str) -> None:
        if self.write_worker:
            self.write_worker.wait()
        self.write_worker = None
        self._set_inputs_enabled(True)
        self.stage_label.setText(tr("done_ok") if ok else tr("failed_or_cancelled"))
        self.append_log(msg)
        self.refresh_disks(force=True)
        if ok:
            QMessageBox.information(self, tr("done"), msg + "\n\n" + tr("usage_hint"))
        else:
            QMessageBox.critical(self, tr("not_completed"), msg)

    # ------------------------------------------------------------ 還原

    def start_restore(self) -> None:
        disk = self.selected_disk()
        if not disk or self.busy:
            return
        ans = QMessageBox.warning(
            self, tr("restore_title"), tr("restore_confirm", disk=disk.label),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.log_view.clear()
        self.stage_label.setText(tr("restore_stage"))
        self._set_inputs_enabled(False)
        w = RestoreWorker(disk)
        w.log.connect(self.append_log)
        w.finished_ok.connect(self._restore_done)
        self.restore_worker = w
        w.start()
        self.update_buttons()

    def _restore_done(self, ok: bool, msg: str) -> None:
        if self.restore_worker:
            self.restore_worker.wait()
        self.restore_worker = None
        self._set_inputs_enabled(True)
        self.stage_label.setText(tr("done_ok") if ok else tr("failed"))
        self.append_log(msg)
        self.refresh_disks(force=True)
        if ok:
            QMessageBox.information(self, tr("done"), msg)
        else:
            QMessageBox.critical(self, tr("failed"), msg)

    def _set_inputs_enabled(self, on: bool) -> None:
        for w in (self.disk_combo, self.chk_verify, self.chk_eject, self.img_edit, self.btn_img,
                  self.lang_combo, self.hash_edit, self.btn_refresh):
            w.setEnabled(on)
        self.setAcceptDrops(on)
        self.update_buttons()

    def closeEvent(self, e) -> None:
        if self.busy:
            ans = QMessageBox.question(self, tr("busy_title"), tr("busy_body"))
            if ans != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            if self.write_worker and self.write_worker.isRunning():
                self.write_worker.cancel()
                self.write_worker.wait(30000)
            if self.restore_worker and self.restore_worker.isRunning():
                self.restore_worker.wait(30000)
        for w in (self.inspect_worker, self.hash_worker):
            if w is not None and w.isRunning():
                if isinstance(w, HashWorker):
                    w.cancel()
                w.wait(15000)
        e.accept()


def main() -> int:
    import sys

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("siomue")
    app.setOrganizationDomain("siomue.com")

    lang = _settings.value("language", "", type=str) or i18n.detect_system_language()
    apply_language(lang)

    splash = make_splash()
    if splash:
        splash.show()
        app.processEvents()

    win = MainWindow()
    if os.environ.get("BOOTMAKER_SELFTEST"):
        return _selftest(app, win, splash)

    args = [a for a in sys.argv[1:] if not a.startswith("-")]

    def show_main() -> None:
        win.show()
        win.raise_()
        win.activateWindow()
        if splash:
            splash.finish(win)
        if args and os.path.isfile(args[0]):
            win.load_image(args[0])

    # 啟動畫面至少顯示 5 秒 (建立主視窗的時間也算在內)
    QTimer.singleShot(int(splash.remaining() * 1000) if splash else 0, show_main)
    return app.exec()


def _selftest(app: QApplication, win: MainWindow, splash) -> int:
    """打包後的煙霧測試 (CI 使用)：BOOTMAKER_SELFTEST=1 執行後印出結果並結束。"""
    import json
    import sys

    win.show()
    app.processEvents()
    checks = {
        "frozen": bool(getattr(sys, "frozen", False)),
        "platform": sys.platform,
        "splash": splash is not None,
        "qt_translation_zh_TW": False,
        "mke2fs": system.find_mke2fs(),
        "language": i18n.current(),
        "window_title": win.windowTitle(),
    }
    apply_language("zh_TW")
    checks["qt_translation_zh_TW"] = _qt_translator is not None
    win.close()
    if splash:
        splash.finish(win)
    line = "BOOTMAKER_SELFTEST " + json.dumps(checks, ensure_ascii=False)
    if sys.stdout:  # Windows 視窗程式可能沒有 stdout
        print(line, flush=True)
    out = os.environ.get("BOOTMAKER_SELFTEST_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(line + "\n")
    required = ["qt_translation_zh_TW", "splash"]
    if os.environ.get("BOOTMAKER_SELFTEST") == "require-mke2fs":
        required.append("mke2fs")
    return 0 if all(checks[k] for k in required) else 1
