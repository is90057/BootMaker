"""原始裝置 (/dev/rdiskN) 存取。

macOS 一般使用者不能直接開啟 /dev/rdiskN。這裡用系統內建的 /usr/libexec/authopen：
它會跳出一次管理員授權視窗，再把已開啟的檔案描述元 (fd) 透過 UNIX socket 傳回本程式，
之後的寫入、讀回驗證、分割表修改全部在本程式內完成，不需要再輸入密碼。

測試時也可以把一般檔案當成目標 (Target.open_file)。
"""

from __future__ import annotations

import errno
import os
import socket
import subprocess
import sys
import threading

from . import winplat
from .i18n import tr

AUTHOPEN = "/usr/libexec/authopen"
IS_WIN = sys.platform == "win32"
O_BINARY = getattr(os, "O_BINARY", 0)
_HAS_PIO = hasattr(os, "pwrite")  # Windows 沒有 pwrite / pread


class DeviceError(RuntimeError):
    pass


class PermissionDenied(DeviceError):
    """macOS 隱私權限 (完整磁碟取用權限 / 卸除式磁碟區) 阻擋了存取。"""


class Target:
    """已開啟、可讀寫的寫入目標。所有 I/O 都以 block_size 對齊。"""

    def __init__(self, fd: int, size: int, block_size: int = 512, name: str = ""):
        self.fd = fd
        self.size = size
        self.block_size = block_size
        self.name = name
        self.locked = False
        self._io_lock = threading.Lock()

    # ------------------------------------------------------------ 開啟

    @classmethod
    def open_disk(cls, ident: str, size: int, block_size: int, log=print, lock: bool = True) -> "Target":
        """lock=False (Windows)：不鎖定 / 卸載磁碟區，只寫入磁碟區以外的磁區 (例如 MBR)。"""
        if IS_WIN:
            raw = winplat.raw_path(ident)
            try:
                fd = os.open(raw, os.O_RDWR | O_BINARY)
            except PermissionError as e:
                raise PermissionDenied(tr("d_need_admin_win")) from e
            except OSError as e:
                raise _translate(e, raw) from e
            t = cls(fd, size, block_size, raw)
            if lock:
                winplat.lock_drive(fd)
                t.locked = True
            return t
        raw = f"/dev/r{ident}"
        try:
            fd = os.open(raw, os.O_RDWR)
        except PermissionError:
            log(tr("d_need_admin"))
            fd = authopen(raw)
        except OSError as e:
            raise _translate(e, raw) from e
        return cls(fd, size, block_size, raw)

    @classmethod
    def open_file(cls, path: str, size: int | None = None) -> "Target":
        fd = os.open(path, os.O_RDWR | os.O_CREAT | O_BINARY, 0o644)
        if size is not None:
            os.ftruncate(fd, size)
        return cls(fd, os.fstat(fd).st_size, 512, path)

    def close(self) -> None:
        if self.fd >= 0:
            try:
                os.fsync(self.fd)
            except OSError:
                pass
            if self.locked:
                winplat.release_drive(self.fd)
            os.close(self.fd)
            self.fd = -1

    def __enter__(self) -> "Target":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------ I/O

    def align(self, n: int) -> int:
        b = self.block_size
        return (n + b - 1) // b * b

    def pwrite(self, data: bytes | memoryview, offset: int) -> None:
        if offset % self.block_size or len(data) % self.block_size:
            raise DeviceError(f"unaligned write: offset={offset} len={len(data)}")
        view = memoryview(data)
        while view:
            try:
                n = self._pwrite(view, offset)
            except OSError as e:
                raise _translate(e, self.name) from e
            if n <= 0:
                raise DeviceError(tr("d_short_write"))
            view = view[n:]
            offset += n

    def pread(self, length: int, offset: int) -> bytes:
        out = bytearray()
        while len(out) < length:
            try:
                chunk = self._pread(length - len(out), offset + len(out))
            except OSError as e:
                raise _translate(e, self.name) from e
            if not chunk:
                break
            out += chunk
        return bytes(out)

    def _pwrite(self, data, offset: int) -> int:
        if _HAS_PIO:
            return os.pwrite(self.fd, data, offset)
        with self._io_lock:
            os.lseek(self.fd, offset, os.SEEK_SET)
            return os.write(self.fd, data)

    def _pread(self, length: int, offset: int) -> bytes:
        if _HAS_PIO:
            return os.pread(self.fd, length, offset)
        with self._io_lock:
            os.lseek(self.fd, offset, os.SEEK_SET)
            return os.read(self.fd, length)

    def zero(self, offset: int, length: int, chunk: int = 1 << 20) -> None:
        buf = bytes(min(chunk, length))
        end = offset + length
        while offset < end:
            n = min(len(buf), end - offset)
            self.pwrite(buf[:n], offset)
            offset += n


def authopen(path: str, flags: int = os.O_RDWR) -> int:
    """以 authopen 取得管理員權限開啟的 fd (會跳出 macOS 密碼視窗)。"""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        proc = subprocess.Popen(
            [AUTHOPEN, "-stdoutpipe", "-o", str(flags), path],
            stdin=subprocess.DEVNULL, stdout=child, stderr=subprocess.PIPE)
        child.close()
        fds: list[int] = []
        try:
            _msg, fds, _flags, _addr = socket.recv_fds(parent, 1024, 1)
        except OSError:
            pass
        _out, err = proc.communicate(timeout=600)
    finally:
        parent.close()
        try:
            child.close()
        except OSError:
            pass
    if fds:
        return fds[0]
    msg = (err or b"").decode(errors="replace").strip()
    if proc.returncode in (1,) and not msg:
        raise DeviceError(tr("d_cancelled"))
    if "not permitted" in msg.lower():
        raise PermissionDenied(tr("d_eperm", dev=path))
    if "cancel" in msg.lower() or "authoriz" in msg.lower():
        raise DeviceError(tr("d_cancelled"))
    raise DeviceError(tr("d_open_fail", dev=path, err=msg or f"exit {proc.returncode}"))


def _translate(e: OSError, dev: str) -> DeviceError:
    if e.errno == errno.EPERM:
        return PermissionDenied(tr("d_eperm", dev=dev))
    if e.errno == errno.EBUSY:
        return DeviceError(tr("d_busy", dev=dev))
    if e.errno in (errno.ENXIO, errno.ENODEV, errno.ENOENT):
        return DeviceError(tr("d_gone", dev=dev))
    return DeviceError(tr("d_io_error", dev=dev, err=e))
