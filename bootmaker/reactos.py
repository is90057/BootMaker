"""ReactOS Live USB。

官方 ReactOS ISO 是 isohybrid (MBR 開機碼 + 0x96 分割區)，逐位元組寫入 USB 即可用
傳統 BIOS 開機 (ReactOS 目前沒有 UEFI 開機程式)。

問題在於 USB 3.0 (xHCI)：FreeLoader 用 BIOS 讀取 USB 沒問題，但核心接手後 ReactOS 沒有
xHCI 驅動程式，找不到開機磁碟而出現 STOP 0x0000007B (INACCESSIBLE_BOOT_DEVICE)。
0.4.16 起的 freeldr.ini 有「RamDisk」開機項目 (SystemPath=ramdisk(0)...)，FreeLoader 會先把
整個映像讀進記憶體，核心不再需要存取 USB，因此在只有 xHCI 的新電腦也能開機。
(已在 QEMU 以 EHCI / xHCI 實測 0.4.15 與 0.4.16)

BootMaker 寫入並驗證完成後，可以直接修改 USB 上的 freeldr.ini，把 RamDisk 項目設為預設。
ISO9660 目錄記錄固定了檔案大小，所以修改後長度必須不變：多出的字元從註解行扣除。
"""

from __future__ import annotations

import re

from .i18n import tr

INI_PATH = "/freeldr.ini"


class ReactOSError(RuntimeError):
    pass


def is_reactos(exists) -> bool:
    """exists(path) → bool；ISO 根目錄有 freeldr.ini、/loader 與 /reactos 系統資料夾。"""
    return exists(INI_PATH) and exists("/loader") and exists("/reactos")


def sections(text: str) -> dict[str, str]:
    """回傳 {區段名稱: 內容}。"""
    out: dict[str, str] = {}
    for m in re.finditer(r"^\[([^\]\r\n]+)\][^\S\r\n]*\r?\n(.*?)(?=^\[|\Z)", text, re.M | re.S):
        out[m.group(1).strip()] = m.group(2)
    return out


def ramdisk_entry(text: str) -> str:
    """找出從 RAM 磁碟開機的 Live 項目名稱 (例如 LiveImg_RamDisk)，沒有則回傳空字串。"""
    secs = sections(text)
    listed = secs.get("Operating Systems", "")
    names = [m.group(1) for m in re.finditer(r"^\s*([A-Za-z0-9_]+)\s*=", listed, re.M)]
    cands = []
    for name in names:
        body = secs.get(name, "")
        if re.search(r"^\s*SystemPath\s*=\s*ramdisk\(", body, re.M | re.I):
            cands.append(name)
    # 偏好 Live 環境，而不是安裝程式或除錯項目
    cands.sort(key=lambda n: ("live" not in n.lower(), "debug" in n.lower(), len(n)))
    return cands[0] if cands else ""


def default_entry(text: str) -> str:
    body = sections(text).get("FREELOADER", "")
    m = re.search(r"^\s*DefaultOS\s*=\s*([^\r\n;]*)", body, re.M | re.I)
    return m.group(1).strip() if m else ""


def set_default(data: bytes, entry: str) -> bytes:
    """把 [FREELOADER] 的 DefaultOS 改成 entry，並保持檔案長度不變。"""
    text = data.decode("latin-1")
    fl = re.search(r"^\[FREELOADER\][^\r\n]*\r?\n", text, re.M | re.I)
    if not fl:
        raise ReactOSError(tr("ro_no_default"))
    end = re.search(r"^\[", text[fl.end():], re.M)
    body_end = fl.end() + (end.start() if end else len(text) - fl.end())
    m = re.compile(r"^([^\S\r\n]*DefaultOS[^\S\r\n]*=[^\S\r\n]*)([^\r\n;]*?)([^\S\r\n]*)(?=;|\r?\n|$)",
                   re.M | re.I).search(text, fl.end(), body_end)
    if not m:
        raise ReactOSError(tr("ro_no_default"))
    new = text[:m.start(2)] + entry + text[m.end(2):]
    delta = len(new) - len(text)
    if delta > 0:
        new = _trim_comments(new, delta, protect_end=m.start(2) + len(entry))
    elif delta < 0:
        new = _pad_comment(new, -delta, after=m.start(2) + len(entry))
    out = new.encode("latin-1")
    if len(out) != len(data):
        raise ReactOSError(tr("ro_no_room"))
    return out


def _trim_comments(text: str, n: int, protect_end: int) -> str:
    """從檔案後段的註解行 (以 ; 開頭) 刪掉 n 個字元，每行至少保留「;」。"""
    lines = text.splitlines(keepends=True)
    pos = len(text)
    for i in range(len(lines) - 1, -1, -1):
        pos -= len(lines[i])
        if n <= 0 or pos < protect_end:
            break
        line = lines[i]
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        stripped = body.lstrip()
        if not stripped.startswith(";"):
            continue
        keep = len(body) - len(stripped) + 1  # 前導空白 + 「;」
        take = min(len(body) - keep, n)
        if take <= 0:
            continue
        lines[i] = body[:len(body) - take] + eol
        n -= take
    if n > 0:
        raise ReactOSError(tr("ro_no_room"))
    return "".join(lines)


def _pad_comment(text: str, n: int, after: int) -> str:
    """在 DefaultOS 之後的第一個註解行或空白行補上 n 個空白。"""
    lines = text.splitlines(keepends=True)
    pos = 0
    for i, line in enumerate(lines):
        start = pos
        pos += len(line)
        if start < after:
            continue
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        if body.lstrip().startswith(";"):
            lines[i] = body + " " * n + eol
            return "".join(lines)
        if body.strip() == "" and n >= 1:
            lines[i] = ";" + " " * (n - 1) + eol
            return "".join(lines)
    raise ReactOSError(tr("ro_no_room"))
