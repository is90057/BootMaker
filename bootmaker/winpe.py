"""WinPE Live USB：格式化成 MBR + FAT32，再把 ISO 內的檔案複製進去。

WinPE ISO (例如 Windows ADK 產生的 WinPE、Hiren's BootCD PE) 通常不是 isohybrid，
逐位元組寫入 USB 無法開機，所以改用「複製檔案」模式：

  * UEFI：韌體直接從 FAT32 載入 EFI/BOOT/bootx64.efi (微軟簽章，支援安全開機)
  * 傳統 BIOS：MBR 寫入 GRUB2 開機碼、core.img 放在 MBR 與分割區之間的 1 MiB 空隙，
    GRUB 以 /winusb.tag 找到 USB 分割區後用 `ntldr /bootmgr` 交給 Windows 開機管理員
    (與 winUSBCreator 相同、已在 QEMU 驗證過的做法)
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import tr

ASSETS = Path(__file__).with_name("assets")
SECTOR = 512
FAT32_MAX_FILE = 4 * 1024**3 - 1
VOLUME_LABEL = "WINPE"
TAG_FILE = "winusb.tag"  # GRUB core.img 內建的設定以此檔案辨識 USB 分割區 (避免誤用內建硬碟的 bootmgr)

# boot.img 內 grub-bios-setup 會修改的位置 (grub-core/boot/i386/pc/boot.S)
_KERNEL_SECTOR_OFF = 0x5C  # 8 bytes, core.img 起始 LBA
_DRIVE_CHECK_OFF = 0x66  # 2 bytes, "jmp 3f" → NOP NOP (USB 回報錯誤磁碟代號時強制 0x80)
_MBR_CODE_LEN = 440  # 0x1B8 之後是磁碟簽章與分割表


class WinPEError(RuntimeError):
    pass


def assets_available() -> bool:
    return (ASSETS / "grub_boot.img").is_file() and (ASSETS / "grub_core.img").is_file()


# ---------------------------------------------------------------- 檔案清單


@dataclass
class Tree:
    root: str
    files: list[tuple[str, int]] = field(default_factory=list)  # (相對路徑, 大小)
    dirs: list[str] = field(default_factory=list)

    @property
    def total_size(self) -> int:
        return sum(n for _, n in self.files)

    def oversized(self) -> list[str]:
        return [rel for rel, n in self.files if n > FAT32_MAX_FILE]


def scan(root: str) -> Tree:
    tree = Tree(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir != ".":
            tree.dirs.append(rel_dir)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            try:
                tree.files.append((os.path.relpath(full, root), os.path.getsize(full)))
            except OSError:
                continue
    return tree


# ---------------------------------------------------------------- 傳統 BIOS 開機碼


def first_partition(head: bytes) -> tuple[int, int, int]:
    """回傳 MBR 第一個分割區 (項目索引, 起始 LBA, 磁區數)。"""
    if len(head) < SECTOR or head[510:512] != b"\x55\xaa":
        raise WinPEError(tr("b_not_mbr"))
    for i in range(4):
        e = head[446 + 16 * i: 446 + 16 * (i + 1)]
        start, count = struct.unpack("<II", e[8:16])
        if e[4] not in (0, 0xEE) and count:
            return i, start, count
        if e[4] == 0xEE:
            raise WinPEError(tr("b_not_mbr"))
    raise WinPEError(tr("b_not_mbr"))


def build_bios_head(head: bytes) -> bytes:
    """以磁碟目前的 LBA 0 ~ 分割區起點前的內容為基礎，寫入 GRUB 開機碼。

    分割表與磁碟簽章保持不變 (只把 FAT32 分割區設為作用中)，所以 macOS / Windows
    不會因為分割表改變而重新掛載磁碟區。回傳長度與傳入相同 (到分割區起點為止)。
    """
    if not assets_available():
        raise WinPEError(tr("b_no_assets"))
    boot = (ASSETS / "grub_boot.img").read_bytes()
    core = (ASSETS / "grub_core.img").read_bytes()
    if len(boot) != SECTOR:
        raise WinPEError(tr("b_bad_bootimg"))

    idx, start, _count = first_partition(head)
    core_sectors = (len(core) + SECTOR - 1) // SECTOR
    if 1 + core_sectors > start:
        raise WinPEError(tr("b_no_gap", need=1 + core_sectors, have=start))
    if len(head) < start * SECTOR:
        raise WinPEError(tr("b_no_gap", need=start, have=len(head) // SECTOR))

    out = bytearray(head[:start * SECTOR])
    out[:_MBR_CODE_LEN] = boot[:_MBR_CODE_LEN]
    struct.pack_into("<Q", out, _KERNEL_SECTOR_OFF, 1)
    out[_DRIVE_CHECK_OFF:_DRIVE_CHECK_OFF + 2] = b"\x90\x90"
    if not any(out[0x1B8:0x1BC]):
        out[0x1B8:0x1BC] = os.urandom(4)  # 磁碟簽章
    for i in range(4):  # 部分 BIOS 必須有作用中分割區才會從 USB 開機
        out[446 + 16 * i] = 0x80 if i == idx else 0x00
    out[SECTOR:SECTOR + len(core)] = core
    out[SECTOR + len(core):start * SECTOR] = bytes(start * SECTOR - SECTOR - len(core))
    return bytes(out)
