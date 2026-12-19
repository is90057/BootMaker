"""Batocera (復古電玩模擬器 OS) 的辨識。

官方映像 (batocera-<板子>-<版本>-<日期>.img.gz) 是完整的磁碟映像，逐位元組寫入即可：
  - 第 1 分割區：FAT32，標籤 BATOCERA，含 batocera-boot.conf、boot/batocera.board
  - 第 2 分割區：ext4 userdata (SHARE)，存放遊戲、BIOS、存檔與設定；
    batocera-boot.conf 的 autoresize=true 會在第一次開機時自動擴大到整支 USB
PC 版 (x86_64) 是 GPT：MBR 有 syslinux 開機碼 (傳統 BIOS)，EFI/BOOT/BOOTX64.EFI 為 shim
(可用安全開機，首次開機需在 MokManager 登錄根目錄的 .cer 金鑰)。但 FAT 分割區類型是
Basic Data 而非 ESP，所以 UEFI 支援要看 FAT 內容判斷 (image._scan_fat)。
其他板子 (樹莓派、掌機等) 的映像只能在該裝置上開機。
"""

from __future__ import annotations

import os
import re

from .fat import Fat

CONF = "/batocera-boot.conf"
BOARD = "/boot/batocera.board"

_NAME_RE = re.compile(r"batocera-(.+?)-(\d+(?:\.\d+)?)-(\d{8})", re.I)

# 常見板子代號 → 好懂的名稱
BOARD_NAMES = {
    "bcm2835": "Raspberry Pi 1 / Zero",
    "bcm2836": "Raspberry Pi 2",
    "bcm2837": "Raspberry Pi 3 / Zero 2",
    "bcm2711": "Raspberry Pi 4 / 400 / CM4",
    "bcm2712": "Raspberry Pi 5 / 500 / CM5",
}


def is_pc(board: str) -> bool:
    b = board.lower()
    return "x86" in b or b in ("zen3",)


def board_name(board: str) -> str:
    return BOARD_NAMES.get(board.lower(), board)


def classify(info, fats: list[Fat]) -> bool:
    """FAT 標籤 BATOCERA 且有 batocera-boot.conf → 設定 info 並回傳 True。"""
    fs = next((f for f in fats if f.label.upper() == "BATOCERA" and f.lookup(CONF)), None)
    if fs is None:
        return False
    info.family = "batocera"
    m = _NAME_RE.search(os.path.basename(info.path))
    raw = fs.read_file(BOARD, 256)
    board = raw.decode("ascii", "replace").strip() if raw else ""
    if not board and m:
        board = m.group(1)
    info.batocera_board = board
    version = m.group(2) if m else ""
    info.distro = "Batocera" + (f" {version}" if version else "") + (f" ({board_name(board)})" if board else "")
    info.builtin_storage = "SHARE"
    info.notes.append(("n_batocera", {}))
    if board and not is_pc(board):
        info.notes.append(("n_batocera_board", {"board": board_name(board)}))
    elif any(e.name.lower().endswith(".cer") and "mok" in e.name.lower() for e in (fs.listdir() or [])):
        info.notes.append(("n_batocera_secureboot", {}))
    return True
