"""映像檔 SHA-256 檢查：自動在同一資料夾尋找發行版提供的校驗檔。"""

from __future__ import annotations

import hashlib
import os
import re

_HEX64 = re.compile(r"\b([0-9a-fA-F]{64})\b")
# 常見格式：
#   <hash>  file.iso            (sha256sum / SHA256SUMS)
#   <hash> *file.iso
#   SHA256 (file.iso) = <hash>   (BSD / Fedora CHECKSUM)
_BSD = re.compile(r"^SHA256\s*\((.+?)\)\s*=\s*([0-9a-fA-F]{64})\s*$")
_GNU = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$")

_CANDIDATE_NAMES = ("sha256sums", "sha256sums.txt", "sha256sum.txt", "sha256sum", "checksum",
                    "checksums", "sha256", "checksums.txt")


def normalize(text: str) -> str | None:
    m = _HEX64.search(text or "")
    return m.group(1).lower() if m else None


def _parse(text: str, filename: str) -> str | None:
    want = filename.lower()
    lone: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        m = _BSD.match(line)
        if m and os.path.basename(m.group(1)).lower() == want:
            return m.group(2).lower()
        m = _GNU.match(line)
        if m:
            if os.path.basename(m.group(2).lstrip("./")).lower() == want:
                return m.group(1).lower()
            continue
        if _HEX64.fullmatch(line):
            lone.append(line.lower())
    return lone[0] if len(lone) == 1 else None


def find_expected(image_path: str) -> tuple[str, str] | None:
    """回傳 (預期的 SHA-256, 校驗檔路徑)；找不到時回傳 None。"""
    folder = os.path.dirname(os.path.abspath(image_path))
    base = os.path.basename(image_path)
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    cands = []
    for n in names:
        low = n.lower()
        if low in (base.lower() + ".sha256", base.lower() + ".sha256sum", base.lower() + ".sha256.txt"):
            cands.insert(0, n)
        elif low in _CANDIDATE_NAMES or (low.endswith(("-checksum", ".checksum", "sha256sums"))
                                         or "sha256" in low and low.endswith((".txt", ".sha256"))):
            cands.append(n)
    for n in cands:
        p = os.path.join(folder, n)
        try:
            if os.path.getsize(p) > 1 << 20:
                continue
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        own_file = n.lower().startswith(base.lower())
        h = _parse(text, base)
        if h and (own_file or base.lower() in text.lower()):
            return h, p
    return None


def sha256_file(path: str, progress=None, cancelled=lambda: False, chunk: int = 8 << 20) -> str | None:
    total = max(os.path.getsize(path), 1)
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as fh:
        while True:
            if cancelled():
                return None
            buf = fh.read(chunk)
            if not buf:
                break
            h.update(buf)
            done += len(buf)
            if progress:
                progress(done / total)
    return h.hexdigest()
