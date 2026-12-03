"""背景工作執行緒：分析映像、SHA-256 檢查、寫入 USB、建立 Persistence、還原 USB。"""

from __future__ import annotations

import hashlib
import os
import time

from PyQt6.QtCore import QThread, pyqtSignal

from . import checksum, image, persistence, system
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
                 persist: bool = False, persist_bytes: int = 0, eject: bool = True):
        super().__init__()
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
        if info.data_size is not None and info.data_size > disk.size:
            raise RuntimeError(tr("w_no_space", need=image.human_size(info.data_size),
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
            if self.persist:
                self._persistence(target, written)
        finally:
            target.close()

        # 3. 退出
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
