"""背景工作執行緒：分析映像、SHA-256 檢查、寫入 USB、建立 Persistence、還原 USB。"""

from __future__ import annotations

import hashlib
import os
import time

from PyQt6.QtCore import QThread, pyqtSignal

from . import checksum, image, persistence, reactos, system, winpe
from .i18n import tr
from .rawdisk import PermissionDenied, Target

CHUNK = 4 << 20
PROGRESS_SCALE = 1000  # 進度條 0..1000
TAIL_WIPE = 1 << 20  # 清除磁碟最後 1 MiB (舊的備份 GPT 會讓部分系統誤判)


class Cancelled(Exception):
    pass


class InspectWorker(QThread):
    """選取映像後在背景分析，並尋找同資料夾的 SHA-256 校驗檔。"""

    done = pyqtSignal(object, object, str)  # (ImageInfo | None, (hash, file) | None, error)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self) -> None:
        try:
            info = image.analyze(self.path)
        except Exception as e:  # noqa: BLE001
            self.done.emit(None, None, str(e))
            return
        try:
            expected = checksum.find_expected(self.path)
        except Exception:  # noqa: BLE001
            expected = None
        self.done.emit(info, expected, "")


class HashWorker(QThread):
    progress = pyqtSignal(int)
    done = pyqtSignal(str, str)  # (sha256 或空字串, 錯誤)

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            h = checksum.sha256_file(
                self.path, lambda f: self.progress.emit(int(f * PROGRESS_SCALE)), lambda: self._cancel)
            self.done.emit(h or "", "" if h else tr("cancelled"))
        except Exception as e:  # noqa: BLE001
            self.done.emit("", str(e))


class _ProgressMixin:
    progress: pyqtSignal
    speed: pyqtSignal

    def _reset_progress(self, total: int | None) -> None:
        self._total = total
        self._t0 = time.monotonic()
        self._last_emit = 0.0
        self.progress.emit(0)
        self.speed.emit("")

    def _emit(self, done: int, fraction: float, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_emit < 0.2:
            return
        self._last_emit = now
        self.progress.emit(int(min(max(fraction, 0.0), 1.0) * PROGRESS_SCALE))
        elapsed = max(now - self._t0, 0.001)
        rate = done / elapsed
        if fraction > 0.01:
            remain = elapsed * (1 - fraction) / fraction
            eta = tr("w_eta", m=int(remain // 60), s=int(remain % 60))
        else:
            eta = ""
        total = image.human_size(self._total) if self._total else "?"
        self.speed.emit(tr("w_speed", done=image.human_size(done), total=total,
                           rate=image.human_size(rate)) + eta)


class WriteWorker(QThread, _ProgressMixin):
    log = pyqtSignal(str)
    stage = pyqtSignal(str)
    progress = pyqtSignal(int)
    speed = pyqtSignal(str)
    finished_ok = pyqtSignal(bool, str)
    permission_problem = pyqtSignal()

    def __init__(self, info: image.ImageInfo, disk: system.Disk, verify: bool = True,
                 persist: bool = False, persist_bytes: int = 0, eject: bool = True,
                 reactos_ramdisk: bool = False):
        super().__init__()
        self.reactos_ramdisk = reactos_ramdisk
        self.info = info
        self.disk = disk
        self.verify = verify
        self.persist = persist
        self.persist_bytes = persist_bytes
        self.eject = eject
        self._cancel = False
        self.warnings: list[str] = []

    def cancel(self) -> None:
        self._cancel = True

    def _check(self) -> None:
        if self._cancel:
            raise Cancelled()

    # ------------------------------------------------------------ 主流程

    def run(self) -> None:
        try:
            self._run_job()
            msg = tr("w_done", name=self.info.name)
            if self.warnings:
                msg += "\n\n⚠️ " + "\n⚠️ ".join(self.warnings)
            self.finished_ok.emit(True, msg)
        except Cancelled:
            self.finished_ok.emit(False, tr("w_cancelled"))
        except PermissionDenied as e:
            self.log.emit(tr("w_error", e=e))
            self.permission_problem.emit()
            self.finished_ok.emit(False, str(e) + "\n\n" + tr("w_eperm_hint", app=system.host_app()))
        except Exception as e:  # noqa: BLE001
            self.log.emit(tr("w_error", e=e))
            self.finished_ok.emit(False, str(e))

    def _run_job(self) -> None:
        disk, info = self.disk, self.info

        # 1. 確認目標磁碟沒有被換掉 (插拔後 diskN 編號可能改變)
        self.stage.emit(tr("w_stage_check"))
        current = {d.identifier: d for d in system.list_external_disks()}
        if current.get(disk.identifier) != disk:
            raise RuntimeError(tr("w_disk_changed"))
        if info.need_size is not None and info.need_size > disk.size:
            raise RuntimeError(tr("w_no_space", need=image.human_size(info.need_size),
                                  have=image.human_size(disk.size)))
        self.log.emit(tr("w_summary", name=info.name, size=image.human_size(info.data_size or info.file_size),
                         disk=disk.label))

        # 在清除 USB 之前先確認 Persistence 可行，避免做到一半才失敗
        if self.persist:
            if info.persistence is None:
                raise RuntimeError(tr("p_unsupported"))
            if not system.find_mke2fs():
                raise RuntimeError(tr("p_need_mke2fs"))
            if disk.block_size != image.SECTOR:
                raise RuntimeError(tr("p_sector"))
            persistence.plan(info.table, info.data_size or 0, disk.size, self.persist_bytes)
        if info.write_mode == "files":
            self._run_files()
            self._finish()
            return

        if disk.block_size != image.SECTOR:
            self.warnings.append(tr("w_4kn", bs=disk.block_size))

        # 2. 卸載並取得裝置存取權 (authopen 會跳出一次管理員密碼視窗)
        self.stage.emit(tr("w_stage_open_win" if system.IS_WIN else "w_stage_open", disk=disk.identifier))
        system.unmount_disk(disk.identifier)
        self._check()
        target = Target.open_disk(disk.identifier, disk.size, disk.block_size, log=self.log.emit)
        try:
            written, digest = self._write(target)
            if self.verify:
                self._verify(target, written, digest)
            if self.reactos_ramdisk and info.reactos_ini and info.reactos_ramdisk:
                self._reactos_default(target)
            if self.persist:
                self._persistence(target, written)
        finally:
            target.close()
        self._finish()

    def _finish(self) -> None:
        disk = self.disk
        if not system.IS_WIN:  # Windows 沒有 sync 指令；檔案關閉時已寫入
            system.run(["sync"], check=False)
        if self.eject and system.IS_MAC:
            self.stage.emit(tr("w_stage_eject"))
            time.sleep(1.0)  # 讓 macOS 重新偵測分割區，再退出
            if system.eject_disk(disk.identifier):
                self.log.emit(tr("w_ejected"))
            else:
                self.warnings.append(tr("w_eject_fail"))
        self.progress.emit(PROGRESS_SCALE)
        self.stage.emit(tr("done"))

    # ------------------------------------------------------------ 步驟

    def _run_files(self) -> None:
        """WinPE：格式化 FAT32 → 寫入傳統 BIOS 開機碼 → 複製 ISO 內的檔案。"""
        disk, info = self.disk, self.info
        self.stage.emit(tr("w_stage_mount"))
        root, handle = system.mount_iso(info.path)
        try:
            tree = winpe.scan(root)
            self.log.emit(tr("w_tree", count=len(tree.files), size=image.human_size(tree.total_size)))
            bad = tree.oversized()
            if bad:
                raise RuntimeError(tr("w_fat32_too_big", files="\n".join(bad)))
            if tree.total_size > disk.size * 0.97:
                raise RuntimeError(tr("w_no_space", need=image.human_size(tree.total_size),
                                      have=image.human_size(disk.size)))
            self._check()

            # 1. 格式化成 MBR + FAT32
            self.stage.emit(tr("w_stage_format", disk=disk.identifier))
            target_root = system.format_fat32(disk, winpe.VOLUME_LABEL)
            self.log.emit(tr("w_usb_mounted", path=target_root))

            # 2. 傳統 BIOS 開機碼 (失敗時 USB 仍可用 UEFI 開機)
            if info.has_bootmgr:
                target_root = self._bios_boot(target_root)
            else:
                self.log.emit(tr("w_bios_skip"))
            self._check()

            # 3. 複製檔案
            self._copy_tree(tree, target_root)
            if info.has_bootmgr:
                open(os.path.join(target_root, winpe.TAG_FILE), "w").close()
            if system.IS_MAC:
                system.run(["dot_clean", "-m", target_root], check=False)
        finally:
            system.unmount_iso(handle)

    def _bios_boot(self, target_root: str) -> str:
        disk = self.disk
        self.stage.emit(tr("w_stage_bios"))
        if disk.block_size != image.SECTOR:
            self.warnings.append(tr("w_bios_warn", e=tr("p_sector")))
            return target_root
        if system.IS_MAC:
            system.unmount_disk(disk.identifier)
        try:
            with Target.open_disk(disk.identifier, disk.size, disk.block_size, log=self.log.emit,
                                  lock=False) as t:
                head = t.pread(4 << 20, 0)
                _idx, start, _n = winpe.first_partition(head)
                new = winpe.build_bios_head(head[:start * image.SECTOR])
                t.pwrite(new, 0)
                if t.pread(len(new), 0) != new:
                    raise winpe.WinPEError(tr("b_mismatch"))
            self.log.emit(tr("b_done", kib=len(new) // 1024))
        except PermissionDenied:
            raise
        except Exception as e:  # noqa: BLE001
            w = tr("w_bios_warn", e=e)
            self.warnings.append(w)
            self.log.emit("⚠️ " + w)
        if system.IS_MAC:
            mp = system.mount_fat_partition(disk.identifier)
            if not mp:
                raise RuntimeError(tr("s_no_mountpoint"))
            target_root = mp
        return target_root

    def _copy_tree(self, tree: winpe.Tree, target_root: str) -> None:
        self.stage.emit(tr("w_stage_copy"))
        self._reset_progress(tree.total_size)
        if system.IS_MAC:  # 避免 Spotlight 在 USB 上建立索引檔
            open(os.path.join(target_root, ".metadata_never_index"), "w").close()
        for d in tree.dirs:
            os.makedirs(os.path.join(target_root, d), exist_ok=True)
        done = 0
        for rel, _size in tree.files:
            self._check()
            with open(os.path.join(tree.root, rel), "rb") as fin, \
                    open(os.path.join(target_root, rel), "wb") as fout:
                while True:
                    self._check()
                    buf = fin.read(CHUNK)
                    if not buf:
                        break
                    fout.write(buf)
                    done += len(buf)
                    self._emit(done, done / max(tree.total_size, 1))
        self._emit(done, 1.0, force=True)
        self.log.emit(tr("w_copied", count=len(tree.files), size=image.human_size(done)))

    def _write(self, target: Target) -> tuple[int, str]:
        info = self.info
        bs = target.block_size
        wipe_at = (target.size - TAIL_WIPE) // bs * bs
        if wipe_at > (info.data_size or 0):
            target.zero(wipe_at, target.size - wipe_at)

        self.stage.emit(tr("w_stage_write", disk=self.disk.identifier))
        self._reset_progress(info.data_size)
        h = hashlib.sha256()
        off = 0
        with image.Source(info.path) as src:
            while True:
                self._check()
                buf = _read_full(src, CHUNK)
                if not buf:
                    break
                if len(buf) % bs:
                    buf += bytes(bs - len(buf) % bs)
                if off + len(buf) > target.size:
                    raise RuntimeError(tr("w_no_space", need=tr("w_more_than", size=image.human_size(off)),
                                          have=image.human_size(target.size)))
                target.pwrite(buf, off)
                h.update(buf)
                off += len(buf)
                frac = off / info.data_size if info.data_size else src.progress_fraction()
                self._emit(off, frac)
        try:
            os.fsync(target.fd)
        except OSError:
            pass
        self._emit(off, 1.0, force=True)
        self.log.emit(tr("w_written", size=image.human_size(off)))
        return off, h.hexdigest()

    def _verify(self, target: Target, length: int, digest: str) -> None:
        self.stage.emit(tr("w_stage_verify"))
        self._reset_progress(length)
        h = hashlib.sha256()
        pos = 0
        while pos < length:
            self._check()
            n = min(CHUNK, length - pos)
            data = target.pread(n, pos)
            if len(data) != n:
                raise RuntimeError(tr("w_verify_short", pos=pos))
            h.update(data)
            pos += n
            self._emit(pos, pos / length)
        self._emit(pos, 1.0, force=True)
        if h.hexdigest() != digest:
            raise RuntimeError(tr("w_verify_fail"))
        self.log.emit(tr("w_verified", sha=digest[:16]))

    def _reactos_default(self, target: Target) -> None:
        """把 USB 上 /freeldr.ini 的 DefaultOS 改成 RAM 磁碟項目 (同長度原地修改)。

        ReactOS 沒有 xHCI 驅動，USB 3.0 電腦從 USB 開機會藍屏 0x7B；RAM 磁碟模式
        由 FreeLoader 用 BIOS 讀進整個磁碟，就不再需要 USB 驅動。失敗只當警告。
        """
        entry = self.info.reactos_ramdisk
        self.stage.emit(tr("w_stage_reactos"))
        try:
            lba, size = self.info.reactos_ini
            start = lba * image.ISO_BLOCK
            bs = target.block_size
            a = start // bs * bs
            b = -(-(start + size) // bs) * bs
            window = target.pread(b - a, a)
            with image.Source(self.info.path) as src:
                _read_full(src, a)  # 跳到該位置 (壓縮檔無法 seek)
                original = _read_full(src, b - a)
            if window != original:
                raise RuntimeError(tr("ro_mismatch"))
            ini = window[start - a:start - a + size]
            patched = reactos.set_default(ini, entry)
            new = window[:start - a] + patched + window[start - a + size:]
            target.pwrite(new, a)
            try:
                os.fsync(target.fd)
            except OSError:
                pass
            if target.pread(b - a, a) != new:
                raise RuntimeError(tr("ro_verify_fail"))
            self.log.emit(tr("w_reactos_patched", entry=entry))
        except Exception as e:  # noqa: BLE001
            self.warnings.append(tr("w_reactos_patch_fail", e=e))
            self.log.emit("⚠️ " + tr("w_reactos_patch_fail", e=e))

    def _persistence(self, target: Target, image_size: int) -> None:
        self.stage.emit(tr("w_stage_persist"))
        self._reset_progress(None)
        persistence.create(
            target, self.info, image_size, self.persist_bytes, log=self.log.emit,
            cancelled=lambda: self._cancel,
            progress=lambda f: self.progress.emit(int(f * PROGRESS_SCALE)))
        self._check()
        cfg = self.info.persistence or {}
        self.warnings.append(tr("w_persist_hint", label=cfg.get("label", ""), param=cfg.get("param", "")))


def _read_full(src: image.Source, n: int) -> bytes:
    parts, got = [], 0
    while got < n:
        b = src.read(n - got)
        if not b:
            break
        parts.append(b)
        got += len(b)
    return b"".join(parts)


class RestoreWorker(QThread):
    """把 Live USB 還原成一般隨身碟 (exFAT，Mac / Windows / Linux 都能讀寫)。"""

    log = pyqtSignal(str)
    finished_ok = pyqtSignal(bool, str)

    def __init__(self, disk: system.Disk, label: str = "USB"):
        super().__init__()
        self.disk = disk
        self.label = label

    def run(self) -> None:
        try:
            out = system.restore_usb(self.disk.identifier, self.label)
            if out:
                self.log.emit(out)
            self.finished_ok.emit(True, tr("r_done", label=self.label))
        except Exception as e:  # noqa: BLE001
            self.log.emit(tr("w_error", e=e))
            self.finished_ok.emit(False, str(e))
