"""唯讀的 FAT12 / FAT16 / FAT32 讀取器 (只用來分析磁碟映像內的開機分割區)。

透過 read(offset, length) 讀取，offset 是相對於整個映像的位置；壓縮映像只解壓縮到
需要的位置，讀不到 (超過上限) 時回傳 None，查詢就當作找不到。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Callable

Reader = Callable[[int, int], "bytes | None"]

# 可能是 FAT 的分割區類型 (MBR 類型碼 / GPT 類型 GUID)
FAT_MBR_TYPES = {"0x01", "0x04", "0x06", "0x0b", "0x0c", "0x0e", "0xef"}
FAT_GPT_TYPES = {"C12A7328-F81F-11D2-BA4B-00A0C93EC93B",  # EFI System
                 "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"}  # Microsoft Basic Data

_EOC = 0x0FFFFFF8
_MAX_CHAIN = 1 << 16  # 目錄 / 小檔案用不到這麼多叢集；防止損毀的 FAT 造成無窮迴圈


@dataclass
class Entry:
    name: str
    is_dir: bool
    cluster: int
    size: int


class Fat:
    def __init__(self, read: Reader, offset: int):
        self._read, self.offset = read, offset
        bs = read(offset, 512)
        if not bs or len(bs) < 512 or bs[510:512] != b"\x55\xaa":
            raise ValueError("no boot sector")
        bps, self.spc, rsv, nfats, root_ents, tot16, _, fsz16 = struct.unpack_from("<HBHBHHBH", bs, 11)
        if bps not in (512, 1024, 2048, 4096) or self.spc == 0 or self.spc & (self.spc - 1) or nfats == 0:
            raise ValueError("not FAT")
        tot = tot16 or struct.unpack_from("<I", bs, 32)[0]
        fsz = fsz16 or struct.unpack_from("<I", bs, 36)[0]
        if not fsz or not tot:
            raise ValueError("not FAT")
        self.bps = bps
        self.fat_off = offset + rsv * bps
        root_sectors = (root_ents * 32 + bps - 1) // bps
        self.root_off = offset + (rsv + nfats * fsz) * bps
        self.data_off = self.root_off + root_sectors * bps
        clusters = (tot - (rsv + nfats * fsz + root_sectors)) // self.spc
        self.bits = 12 if clusters < 4085 else 16 if clusters < 65525 else 32
        if self.bits == 32:
            self.root_cluster = struct.unpack_from("<I", bs, 44)[0]
            label_at = 0x47
        else:
            self.root_cluster = 0
            self.root_size = root_ents * 32
            label_at = 0x2B
        self.label = bs[label_at:label_at + 11].decode("ascii", "replace").strip()
        self._fat_cache: dict[int, bytes | None] = {}

    @property
    def cluster_size(self) -> int:
        return self.spc * self.bps

    # ------------------------------------------------------------ 叢集鏈

    def _next(self, c: int) -> int:
        pos = c * self.bits // 8
        sec = pos // self.bps
        if sec not in self._fat_cache:
            self._fat_cache[sec] = self._read(self.fat_off + sec * self.bps, self.bps * 2)
        buf = self._fat_cache[sec]
        if not buf:
            return _EOC
        i = pos - sec * self.bps
        if self.bits == 32:
            return struct.unpack_from("<I", buf, i)[0] & 0x0FFFFFFF
        if self.bits == 16:
            v = struct.unpack_from("<H", buf, i)[0]
            return v | 0x0FFF0000 if v >= 0xFFF8 else v
        v = struct.unpack_from("<H", buf, i)[0]
        v = v >> 4 if c & 1 else v & 0xFFF
        return v | 0x0FFFF000 if v >= 0xFF8 else v

    def _data(self, cluster: int, limit: int | None) -> bytes | None:
        parts, got, n = [], 0, 0
        while 2 <= cluster < _EOC and n < _MAX_CHAIN:
            b = self._read(self.data_off + (cluster - 2) * self.cluster_size, self.cluster_size)
            if b is None:
                return None
            parts.append(b)
            got += len(b)
            n += 1
            if limit is not None and got >= limit:
                break
            cluster = self._next(cluster)
        return b"".join(parts)

    # ------------------------------------------------------------ 目錄

    def _dir_bytes(self, cluster: int) -> bytes | None:
        if cluster == 0 and self.bits != 32:
            return self._read(self.root_off, self.root_size)
        return self._data(cluster or self.root_cluster, None)

    def listdir(self, cluster: int = 0) -> list[Entry] | None:
        raw = self._dir_bytes(cluster)
        if raw is None:
            return None
        out, lfn = [], []
        for i in range(0, len(raw) - 31, 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5:
                lfn = []
                continue
            attr = e[11]
            if attr == 0x0F:
                lfn.insert(0, (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le", "replace").split("\x00")[0])
                continue
            if attr & 0x08:  # 磁碟區標籤
                lfn = []
                continue
            base, ext = e[0:8].decode("latin-1").rstrip(), e[8:11].decode("latin-1").rstrip()
            name = "".join(lfn) or (base + ("." + ext if ext else ""))
            lfn = []
            if name in (".", ".."):
                continue
            cl = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
            out.append(Entry(name, bool(attr & 0x10), cl, struct.unpack_from("<I", e, 28)[0]))
        return out

    def lookup(self, path: str) -> Entry | None:
        """不分大小寫，path 例如 /EFI/BOOT/BOOTX64.EFI。"""
        cur = Entry("/", True, 0, 0)
        for part in [p for p in path.split("/") if p]:
            if not cur.is_dir:
                return None
            items = self.listdir(cur.cluster)
            if items is None:
                return None
            cur = next((e for e in items if e.name.lower() == part.lower()), None)
            if cur is None:
                return None
        return cur

    def read_file(self, path: str, limit: int = 1 << 20) -> bytes | None:
        e = self.lookup(path)
        if e is None or e.is_dir:
            return None
        if e.size == 0:
            return b""
        data = self._data(e.cluster, min(e.size, limit))
        return None if data is None else data[:min(e.size, limit)]
