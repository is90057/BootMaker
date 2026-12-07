"""Windows 平台實作：PowerShell 列出磁碟、diskpart 清除 / 格式化、Win32 API 鎖定實體磁碟。

Windows 版必須以系統管理員身分執行 (打包的 BootMaker.exe 會自動要求 UAC 提權)。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# Get-Disk 的 BusType：7 = USB、12 = SD、13 = MMC
_REMOVABLE_BUS = {7, 12, 13, "USB", "SD", "MMC"}

FSCTL_LOCK_VOLUME = 0x00090018
FSCTL_UNLOCK_VOLUME = 0x0009001C
FSCTL_DISMOUNT_VOLUME = 0x00090020
FSCTL_ALLOW_EXTENDED_DASD_IO = 0x00090083
IOCTL_DISK_UPDATE_PROPERTIES = 0x00070140


def run(args: list[str], timeout: int | None = 300) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)


def powershell(script: str) -> str:
    proc = run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-Command", script])
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).decode(errors="replace").strip())
    return proc.stdout.decode("utf-8", errors="replace")


def disk_number(ident: str) -> int:
    """'PhysicalDrive3' → 3"""
    return int(ident.removeprefix("PhysicalDrive"))


def raw_path(ident: str) -> str:
    return rf"\\.\{ident}"


def list_disks() -> list[dict]:
    """回傳卸除式 (USB / SD) 且不是開機 / 系統磁碟的磁碟資訊。"""
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "Get-Disk | Select-Object Number,FriendlyName,Size,BusType,IsBoot,IsSystem,"
        "LogicalSectorSize | ConvertTo-Json -Compress")
    try:
        out = powershell(script).strip()
    except Exception:
        return []
    if not out:
        return []
    data = json.loads(out)
    if isinstance(data, dict):
        data = [data]
    disks = []
    for d in data:
        if d.get("IsBoot") or d.get("IsSystem"):
            continue
        if d.get("BusType") not in _REMOVABLE_BUS:
            continue
        size = int(d.get("Size") or 0)
        if size <= 0:
            continue
        bus = d.get("BusType")
        disks.append({
            "identifier": f"PhysicalDrive{d['Number']}",
            "name": (d.get("FriendlyName") or "").strip(),
            "size": size,
            "protocol": {7: "USB", 12: "SD", 13: "MMC"}.get(bus, str(bus)),
            "block_size": int(d.get("LogicalSectorSize") or 512),
        })
    return disks


def diskpart(lines: list[str]) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="ascii") as fh:
        fh.write("\n".join(lines) + "\nexit\n")
        script = fh.name
    try:
        proc = run(["diskpart", "/s", script], timeout=600)
    finally:
        os.unlink(script)
    out = proc.stdout.decode("mbcs" if sys.platform == "win32" else "utf-8", errors="replace").strip()
    if proc.returncode != 0:
        raise RuntimeError(out or f"diskpart exit {proc.returncode}")
    return out


def clean_disk(ident: str) -> None:
    """清除分割表，讓 Windows 卸載磁碟上的所有磁碟區 (之後才能寫入原始磁區)。"""
    diskpart([f"select disk {disk_number(ident)}", "clean", "rescan"])


def format_exfat(ident: str, label: str) -> str:
    return diskpart([f"select disk {disk_number(ident)}", "clean", "convert mbr",
                     "create partition primary", f"format fs=exfat quick label={label}", "assign"])


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def mount_iso(path: str) -> tuple[str, str]:
    """掛載 ISO，回傳 (根目錄如 'E:\\', 卸載用的路徑)。"""
    letter = powershell(
        f"$img = Mount-DiskImage -ImagePath {_ps_quote(path)} -PassThru; "
        "Start-Sleep -Milliseconds 500; ($img | Get-Volume).DriveLetter").strip()
    if not letter:
        unmount_iso(path)
        raise RuntimeError("Mount-DiskImage: no drive letter")
    return f"{letter[0]}:\\", path


def unmount_iso(path: str) -> None:
    try:
        powershell(f"Dismount-DiskImage -ImagePath {_ps_quote(path)} | Out-Null")
    except Exception:
        pass


FAT32_MAX_MB = 32000  # diskpart 的 format fs=fat32 只能用在 32 GB 以下的磁碟區


def format_fat32(ident: str, size: int, label: str) -> str:
    """清除並建立 MBR + 單一 FAT32 作用中分割區，回傳磁碟機根目錄 (例如 'F:\\')。"""
    create = "create partition primary"
    if size > FAT32_MAX_MB * 1000**2:
        create += f" size={FAT32_MAX_MB}"
    n = disk_number(ident)
    diskpart([f"select disk {n}", "clean", "convert mbr", create,
              f"format fs=fat32 quick label={label}", "active", "assign"])
    letter = powershell(
        f"(Get-Partition -DiskNumber {n} | Where-Object DriveLetter | Select-Object -First 1).DriveLetter"
    ).strip()
    if not letter:
        raise RuntimeError("no drive letter assigned")
    return f"{letter[0]}:\\"


def is_admin() -> bool:
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------------------------------------------------------------- 實體磁碟 handle


def _ioctl(fd: int, code: int) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    import msvcrt
    from ctypes import wintypes

    handle = msvcrt.get_osfhandle(fd)
    returned = wintypes.DWORD(0)
    ok = ctypes.windll.kernel32.DeviceIoControl(
        wintypes.HANDLE(handle), wintypes.DWORD(code), None, 0, None, 0, ctypes.byref(returned), None)
    return bool(ok)


def lock_drive(fd: int) -> None:
    """盡量鎖定並卸載 (失敗不視為錯誤；diskpart clean 後通常已沒有磁碟區)。"""
    _ioctl(fd, FSCTL_ALLOW_EXTENDED_DASD_IO)
    _ioctl(fd, FSCTL_LOCK_VOLUME)
    _ioctl(fd, FSCTL_DISMOUNT_VOLUME)


def release_drive(fd: int) -> None:
    """通知 Windows 重新讀取分割表並解除鎖定。"""
    _ioctl(fd, IOCTL_DISK_UPDATE_PROPERTIES)
    _ioctl(fd, FSCTL_UNLOCK_VOLUME)
