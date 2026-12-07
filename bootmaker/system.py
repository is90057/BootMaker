"""系統指令封裝：磁碟列表 / 卸載 / 退出、外部工具搜尋、權限 (macOS 用 diskutil，Windows 見 winplat.py)。"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
from dataclasses import dataclass

from . import winplat
from .i18n import tr
from .image import human_size  # noqa: F401  (re-export)

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

# 從 Finder 啟動的 App 沒有 Homebrew 的 PATH，這裡手動補上
_EXTRA_PATHS = ["/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin"]


class CommandError(RuntimeError):
    pass


def run(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True, creationflags=winplat.CREATE_NO_WINDOW)
    if check and proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).decode(errors="replace").strip()
        raise CommandError(tr("s_cmd_failed", cmd=' '.join(args), msg=msg))
    return proc


def run_plist(args: list[str]) -> dict:
    return plistlib.loads(run(args).stdout)


def _bundled_tool(name: str) -> str | None:
    """打包成 .app 時 (PyInstaller)，優先使用 App 內附的工具 (例如 mke2fs)。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        for n in (name, name + ".exe"):
            p = os.path.join(base, "bin", n)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return None


def find_tool(name: str) -> str | None:
    bundled = _bundled_tool(name)
    if bundled:
        return bundled
    path = shutil.which(name)
    if path:
        return path
    for d in _EXTRA_PATHS:
        p = os.path.join(d, name)
        if os.access(p, os.X_OK):
            return p
    return None


# Homebrew 的 e2fsprogs 是 keg-only，不在 PATH 上；從原始碼執行時也接受 tools/build_e2fsprogs.sh 的產物
_E2FS_DIRS = [
    "/opt/homebrew/opt/e2fsprogs/sbin",
    "/usr/local/opt/e2fsprogs/sbin",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "vendor"),
]


def find_mke2fs() -> str | None:
    """建立 Persistence 用的 ext4 檔案系統需要 mke2fs (brew install e2fsprogs)。"""
    tool = find_tool("mke2fs")
    if tool:
        return tool
    for d in _E2FS_DIRS:
        p = os.path.join(d, "mke2fs")
        if os.access(p, os.X_OK):
            return p
    return None


def find_brew() -> str | None:
    return find_tool("brew") if IS_MAC else None


# ---------------------------------------------------------------- 磁碟


@dataclass(frozen=True)
class Disk:
    identifier: str  # e.g. disk4
    name: str
    size: int
    protocol: str
    block_size: int = 512

    @property
    def label(self) -> str:
        return f"{self.identifier}  —  {self.name}  ({human_size(self.size)}, {self.protocol})"


def disk_info(ident: str) -> dict:
    return run_plist(["diskutil", "info", "-plist", ident])


def _boot_whole_disks() -> set[str]:
    """回傳承載系統開機磁碟的實體磁碟識別碼，絕對不可列出。"""
    result: set[str] = set()
    try:
        info = disk_info("/")
        for key in ("ParentWholeDisk", "APFSPhysicalStores"):
            val = info.get(key)
            if isinstance(val, str):
                result.add(val)
            elif isinstance(val, list):
                for item in val:
                    ident = item.get("APFSPhysicalStore", "") if isinstance(item, dict) else str(item)
                    if ident:
                        result.add(disk_info(ident).get("ParentWholeDisk", ident))
    except Exception:
        pass
    return result


def list_external_disks() -> list[Disk]:
    if IS_WIN:
        return [Disk(d["identifier"], d["name"] or tr("s_unknown_device"), d["size"], d["protocol"],
                     d["block_size"]) for d in winplat.list_disks()]
    if not IS_MAC:
        return []
    try:
        data = run_plist(["diskutil", "list", "-plist", "external", "physical"])
    except Exception:
        return []
    blocked = _boot_whole_disks()
    disks: list[Disk] = []
    for ident in data.get("WholeDisks", []):
        if ident in blocked:
            continue
        try:
            info = disk_info(ident)
        except Exception:
            continue
        if info.get("Internal", True) or info.get("VirtualOrPhysical") == "Virtual":
            continue
        size = int(info.get("Size") or info.get("TotalSize") or 0)
        if size <= 0:
            continue
        disks.append(
            Disk(
                identifier=ident,
                name=info.get("MediaName") or info.get("IORegistryEntryName") or tr("s_unknown_device"),
                size=size,
                protocol=info.get("BusProtocol", "?"),
                block_size=int(info.get("DeviceBlockSize") or 512),
            )
        )
    return disks


def unmount_disk(ident: str) -> None:
    if IS_WIN:
        try:
            winplat.clean_disk(ident)
        except Exception as e:  # noqa: BLE001
            raise CommandError(tr("s_unmount_fail", disk=ident, msg=e)) from e
        return
    proc = run(["diskutil", "unmountDisk", "force", f"/dev/{ident}"], check=False)
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).decode(errors="replace").strip()
        raise CommandError(tr("s_unmount_fail", disk=ident, msg=msg))


def eject_disk(ident: str) -> bool:
    if not IS_MAC:
        return False
    return run(["diskutil", "eject", f"/dev/{ident}"], check=False).returncode == 0


# ---------------------------------------------------------------- 權限

_TCC_DB = os.path.expanduser("~/Library/Application Support/com.apple.TCC/TCC.db")
FDA_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"


def has_full_disk_access() -> bool:
    """macOS 10.14+ 寫入 USB 的原始裝置 (/dev/rdiskN) 需要「完整磁碟取用權限」，
    即使是 root 也一樣。只有具備此權限的程序才讀得到使用者的 TCC.db。"""
    if not IS_MAC:
        return True
    try:
        with open(_TCC_DB, "rb") as fh:
            fh.read(1)
        return True
    except PermissionError:
        return False
    except OSError:
        return True  # 檔案不存在等其他情況：無法判斷，不阻擋


def host_app() -> str:
    """找出啟動本程式的 .app (TCC 權限是授予給它的)，例如 Visual Studio Code.app。"""
    if not IS_MAC:
        return tr("s_host_app")
    pid = os.getpid()
    best = ""
    for _ in range(30):
        try:
            out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)],
                                 capture_output=True, text=True).stdout.strip()
        except Exception:
            break
        if not out:
            break
        ppid, _, comm = out.partition(" ")
        if ".app/" in comm:
            best = comm[: comm.index(".app/") + 4]  # 取最外層 .app
        pid = int(ppid)
        if pid <= 1:
            break
    if best:
        return os.path.basename(best)
    return tr("s_host_app")


def open_fda_settings() -> None:
    if IS_MAC:
        subprocess.run(["open", FDA_SETTINGS_URL], check=False)


def is_admin() -> bool:
    """Windows 寫入實體磁碟需要系統管理員身分；macOS 由 authopen 在寫入時另外授權。"""
    return winplat.is_admin()


def restore_usb(ident: str, label: str) -> str:
    """清除並格式化成 exFAT 一般隨身碟，回傳指令輸出。"""
    if IS_WIN:
        return winplat.format_exfat(ident, label)
    dev = f"/dev/{ident}"
    run(["diskutil", "unmountDisk", "force", dev], check=False)
    return run(["diskutil", "eraseDisk", "ExFAT", label, "MBRFormat", dev]).stdout.decode(
        errors="replace").strip()


# ---------------------------------------------------------------- ISO 掛載 / FAT32 (WinPE 複製檔案模式)


def mount_iso(path: str):
    """唯讀掛載 ISO，回傳 (根目錄, handle)；handle 交給 unmount_iso()。"""
    if IS_WIN:
        return winplat.mount_iso(path)
    data = run_plist(["hdiutil", "attach", "-readonly", "-nobrowse", "-noverify", "-noautofsck",
                      "-plist", path])
    mount, devs = None, []
    for ent in data.get("system-entities", []):
        if ent.get("dev-entry"):
            devs.append(ent["dev-entry"])
        if ent.get("mount-point") and mount is None:
            mount = ent["mount-point"]
    if not mount:
        unmount_iso(devs)
        raise CommandError(tr("s_no_mountpoint"))
    return mount, devs


def unmount_iso(handle) -> None:
    if IS_WIN:
        winplat.unmount_iso(handle)
        return
    for d in handle[:1]:  # 只需要卸載最上層的 dev entry
        if run(["hdiutil", "detach", d], check=False).returncode != 0:
            run(["hdiutil", "detach", "-force", d], check=False)


def format_fat32(disk: Disk, label: str) -> str:
    """清除 USB 並建立 MBR + FAT32 分割區，回傳掛載點。"""
    if IS_WIN:
        return winplat.format_fat32(disk.identifier, disk.size, label)
    dev = f"/dev/{disk.identifier}"
    run(["diskutil", "unmountDisk", "force", dev], check=False)
    run(["diskutil", "eraseDisk", "FAT32", label, "MBRFormat", dev])
    mp = mount_fat_partition(disk.identifier)
    if not mp:
        raise CommandError(tr("s_no_mountpoint"))
    return mp


def mount_fat_partition(ident: str, tries: int = 20) -> str | None:
    """(macOS) 掛載磁碟的第一個分割區並回傳掛載點；寫入 MBR 後系統會重新偵測，稍等一下。"""
    import time

    for _ in range(tries):
        try:
            data = run_plist(["diskutil", "list", "-plist", ident])
            part = next(p["DeviceIdentifier"] for e in data.get("AllDisksAndPartitions", [])
                        if e.get("DeviceIdentifier") == ident for p in e.get("Partitions", [])[:1])
            mp = disk_info(part).get("MountPoint")
            if mp:
                return mp
            run(["diskutil", "mount", part], check=False)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    return None
