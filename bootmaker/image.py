"""開機映像分析：MBR / GPT 分割表、ISO9660 (含 Rock Ridge / Joliet)、El Torito。

完全以 Python 讀取檔案，不需要掛載，所以也能分析壓縮過的 .img.xz 等映像的開頭。
"""

from __future__ import annotations

import bz2
import gzip
import io
import lzma
import os
import shutil
import struct
import subprocess
import uuid
import zipfile
from dataclasses import dataclass, field

from .i18n import tr

SECTOR = 512
ISO_BLOCK = 2048

GUID_ESP = uuid.UUID("C12A7328-F81F-11D2-BA4B-00A0C93EC93B")
GUID_LINUX_FS = uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4")
MBR_TYPE_ESP = 0xEF
MBR_TYPE_GPT = 0xEE

IMAGE_EXTS = (".iso", ".img", ".raw", ".bin", ".hddimg", ".usb")
COMPRESSED_EXTS = {".gz": "gz", ".xz": "xz", ".bz2": "bz2", ".zst": "zst", ".zip": "zip"}
FILE_FILTER = " ".join(f"*{e}" for e in IMAGE_EXTS) + " " + " ".join(
    f"*{e}" for e in COMPRESSED_EXTS)


class ImageError(RuntimeError):
    pass


# ---------------------------------------------------------------- 讀取來源 (含解壓縮)


def compression_of(path: str) -> str | None:
    ext = os.path.splitext(path)[1].lower()
    return COMPRESSED_EXTS.get(ext)


class _ProcReader(io.RawIOBase):
    """以外部程式 (例如 zstd -dc) 解壓縮，同時回報讀取的壓縮檔位置。"""

    def __init__(self, args: list[str], src: io.BufferedReader):
        self.src = src
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        import threading

        def feed() -> None:
            try:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    self.proc.stdin.write(chunk)
            except (BrokenPipeError, ValueError, OSError):
                pass
            finally:
                try:
                    self.proc.stdin.close()
                except OSError:
                    pass

        self._t = threading.Thread(target=feed, daemon=True)
        self._t.start()

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        data = self.proc.stdout.read1(len(b))
        n = len(data)
        b[:n] = data
        if n == 0:
            rc = self.proc.wait()
            if rc != 0:
                raise ImageError(tr("i_decompress_fail", rc=rc))
        return n

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        super().close()


class Source:
    """依序讀取映像內容 (自動解壓縮)。position() 為已讀取的「原始檔」位元組數，用來算進度。"""

    def __init__(self, path: str):
        self.path = path
        self.compression = compression_of(path)
        self.file_size = os.path.getsize(path)
        self._raw = open(path, "rb")
        self._zip: zipfile.ZipFile | None = None
        self._zip_total = 0
        self._zip_read = 0
        c = self.compression
        if c is None:
            self.stream = self._raw
        elif c == "gz":
            self.stream = gzip.GzipFile(fileobj=self._raw)
        elif c == "xz":
            self.stream = lzma.LZMAFile(self._raw)
        elif c == "bz2":
            self.stream = bz2.BZ2File(self._raw)
        elif c == "zst":
            self.stream = _open_zstd(self._raw)
        elif c == "zip":
            self._zip = zipfile.ZipFile(self._raw)
            member = _zip_member(self._zip)
            self._zip_total = member.file_size
            self.stream = self._zip.open(member)
        else:  # pragma: no cover
            raise ImageError(tr("i_unknown_format"))

    def read(self, n: int) -> bytes:
        data = self.stream.read(n)
        if self._zip is not None:
            self._zip_read += len(data)
        return data

    def progress_fraction(self) -> float:
        if self._zip is not None:
            return self._zip_read / max(self._zip_total, 1)
        try:
            return self._raw.tell() / max(self.file_size, 1)
        except (OSError, ValueError):
            return 0.0

    def close(self) -> None:
        for obj in (self.stream, self._zip, self._raw):
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass

    def __enter__(self) -> "Source":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _open_zstd(raw):
    try:
        from compression import zstd  # Python 3.14+

        return zstd.ZstdFile(raw)
    except ImportError:
        pass
    from .system import find_tool

    tool = find_tool("zstd")
    if not tool:
        raise ImageError(tr("i_need_zstd"))
    return io.BufferedReader(_ProcReader([tool, "-dc"], raw), buffer_size=1 << 20)


def _zip_member(zf: zipfile.ZipFile) -> zipfile.ZipInfo:
    cands = [i for i in zf.infolist()
             if not i.is_dir() and os.path.splitext(i.filename)[1].lower() in IMAGE_EXTS]
    if not cands:
        raise ImageError(tr("i_zip_no_image"))
    return max(cands, key=lambda i: i.file_size)


def uncompressed_size(path: str) -> int | None:
    """回傳解壓縮後大小；不知道時回傳 None。"""
    c = compression_of(path)
    if c is None:
        return os.path.getsize(path)
    try:
        if c == "zip":
            with zipfile.ZipFile(path) as zf:
                return _zip_member(zf).file_size
        if c == "xz":
            return _xz_size(path)
    except Exception:
        return None
    return None  # gzip 的 ISIZE 只有 32 位元，大映像不可靠


def _xz_size(path: str) -> int | None:
    """從 xz 檔尾的索引讀出解壓縮大小 (單一 stream)。"""
    with open(path, "rb") as fh:
        fh.seek(-12, os.SEEK_END)
        footer = fh.read(12)
        if footer[10:12] != b"YZ":
            return None
        backward = (struct.unpack("<I", footer[4:8])[0] + 1) * 4
        fh.seek(-12 - backward, os.SEEK_END)
        index = fh.read(backward)
    if not index or index[0] != 0:
        return None

    pos = 1

    def vli() -> int:
        nonlocal pos
        val, shift = 0, 0
        while True:
            b = index[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if not b & 0x80:
                return val
            shift += 7

    total = 0
    for _ in range(vli()):
        vli()  # unpadded size
        total += vli()
    return total


# ---------------------------------------------------------------- 分割表


@dataclass
class Partition:
    index: int  # 1-based
    start: int  # LBA (512)
    sectors: int
    type: str  # MBR: "0x83"；GPT: GUID 字串
    name: str = ""

    @property
    def end(self) -> int:
        return self.start + self.sectors

    @property
    def is_esp(self) -> bool:
        return self.type in (f"0x{MBR_TYPE_ESP:02x}", str(GUID_ESP).upper())


@dataclass
class PartitionTable:
    scheme: str  # "mbr" | "gpt" | ""
    partitions: list[Partition] = field(default_factory=list)
    mbr_boot_code: bool = False

    @property
    def used_end(self) -> int:
        return max((p.end for p in self.partitions), default=0)


def parse_partitions(head: bytes) -> PartitionTable:
    """head 至少要有前 34 個磁區 (MBR + GPT 標頭 + 分割項目)。"""
    if len(head) < SECTOR or head[510:512] != b"\x55\xaa":
        return PartitionTable("")
    boot_code = any(head[:440])
    mbr_parts = []
    has_pmbr = False
    for i in range(4):
        e = head[446 + 16 * i: 446 + 16 * (i + 1)]
        ptype = e[4]
        start, count = struct.unpack("<II", e[8:16])
        if ptype == 0 or count == 0:
            continue
        if ptype == MBR_TYPE_GPT:
            has_pmbr = True
            continue
        mbr_parts.append(Partition(i + 1, start, count, f"0x{ptype:02x}"))

    if has_pmbr and head[SECTOR:SECTOR + 8] == b"EFI PART":
        gpt = parse_gpt(head)
        if gpt is not None:
            return PartitionTable("gpt", gpt, boot_code)
    return PartitionTable("mbr", mbr_parts, boot_code)


@dataclass
class GptHeader:
    raw: bytearray
    entries_lba: int
    num_entries: int
    entry_size: int

    @property
    def entries_bytes(self) -> int:
        return self.num_entries * self.entry_size


def gpt_header(head: bytes) -> GptHeader | None:
    h = head[SECTOR:2 * SECTOR]
    if h[:8] != b"EFI PART":
        return None
    hsize = struct.unpack_from("<I", h, 12)[0]
    if not 92 <= hsize <= SECTOR:
        return None
    entries_lba, num, esize = struct.unpack_from("<QII", h, 72)
    if esize < 128 or num == 0 or num * esize > 1 << 20:
        return None
    return GptHeader(bytearray(h[:hsize]), entries_lba, num, esize)


def parse_gpt(head: bytes) -> list[Partition] | None:
    hdr = gpt_header(head)
    if hdr is None:
        return None
    off = hdr.entries_lba * SECTOR
    entries = head[off:off + hdr.entries_bytes]
    if len(entries) < hdr.entries_bytes:
        return None
    parts = []
    for i in range(hdr.num_entries):
        e = entries[i * hdr.entry_size:(i + 1) * hdr.entry_size]
        if not any(e[:16]):
            continue
        first, last = struct.unpack_from("<QQ", e, 32)
        name = e[56:128].decode("utf-16-le", errors="ignore").rstrip("\x00")
        parts.append(Partition(i + 1, first, last - first + 1,
                               str(uuid.UUID(bytes_le=bytes(e[:16]))).upper(), name))
    return parts


# ---------------------------------------------------------------- ISO9660


@dataclass
class IsoEntry:
    name: str
    lba: int
    size: int
    is_dir: bool


class Iso9660:
    """最小化的 ISO9660 唯讀實作 (Rock Ridge 名稱優先，其次 Joliet)。"""

    def __init__(self, fh):
        self.fh = fh
        self.volume_id = ""
        self.eltorito_catalog: int | None = None
        self._root: IsoEntry | None = None
        self._joliet_root: IsoEntry | None = None
        self.size = 0
        self._read_descriptors()

    def _block(self, lba: int, count: int = 1) -> bytes:
        self.fh.seek(lba * ISO_BLOCK)
        return self.fh.read(count * ISO_BLOCK)

    def _read_descriptors(self) -> None:
        for lba in range(16, 64):
            d = self._block(lba)
            if len(d) < ISO_BLOCK or d[1:6] != b"CD001":
                break
            t = d[0]
            if t == 255:
                break
            if t == 0 and d[7:30] == b"EL TORITO SPECIFICATION":
                self.eltorito_catalog = struct.unpack_from("<I", d, 0x47)[0]
            elif t == 1 and self._root is None:
                self.volume_id = d[40:72].decode("ascii", errors="replace").strip(" \x00")
                self.size = struct.unpack_from("<I", d, 80)[0] * ISO_BLOCK
                self._root = self._record(d[156:190], joliet=False)
            elif t == 2 and d[88:91] in (b"%/@", b"%/C", b"%/E"):
                self._joliet_root = self._record(d[156:190], joliet=True)
        if self._root is None:
            raise ValueError("no primary volume descriptor")

    @staticmethod
    def _record(rec: bytes, joliet: bool) -> IsoEntry | None:
        rlen = rec[0]
        if rlen < 34:
            return None
        lba = struct.unpack_from("<I", rec, 2)[0]
        size = struct.unpack_from("<I", rec, 10)[0]
        is_dir = bool(rec[25] & 2)
        nlen = rec[32]
        raw = rec[33:33 + nlen]
        if raw in (b"\x00", b"\x01"):
            name = "." if raw == b"\x00" else ".."
        elif joliet:
            name = raw.decode("utf-16-be", errors="replace")
        else:
            name = raw.decode("ascii", errors="replace")
            su = rec[33 + nlen + (0 if nlen % 2 else 1):rlen]
            rr = _rock_ridge_name(su)
            if rr is not None:
                name = rr
        if not is_dir and not joliet and ";" in name:
            name = name.split(";", 1)[0].rstrip(".")
        elif joliet and ";" in name:
            name = name.split(";", 1)[0]
        return IsoEntry(name, lba, size, is_dir)

    def listdir(self, entry: IsoEntry, joliet: bool = False) -> list[IsoEntry]:
        data = self._block(entry.lba, (entry.size + ISO_BLOCK - 1) // ISO_BLOCK)[:entry.size]
        out, pos = [], 0
        while pos < len(data):
            rlen = data[pos]
            if rlen == 0:
                pos = (pos // ISO_BLOCK + 1) * ISO_BLOCK
                continue
            rec = self._record(data[pos:pos + rlen], joliet)
            pos += rlen
            if rec and rec.name not in (".", ".."):
                out.append(rec)
        return out

    def lookup(self, path: str) -> IsoEntry | None:
        """路徑大小寫不敏感，例如 lookup("/EFI/BOOT/bootx64.efi")。"""
        for root, joliet in ((self._root, False), (self._joliet_root, True)):
            node = root
            for part in [p for p in path.strip("/").split("/") if p]:
                if node is None or not node.is_dir:
                    node = None
                    break
                want = part.lower()
                node = next((e for e in self.listdir(node, joliet) if e.name.lower() == want), None)
            if node is not None:
                return node
        return None

    def read_file(self, path: str, limit: int = 1 << 20) -> bytes | None:
        e = self.lookup(path)
        if e is None or e.is_dir:
            return None
        self.fh.seek(e.lba * ISO_BLOCK)
        return self.fh.read(min(e.size, limit))

    def eltorito_platforms(self) -> set[int]:
        """回傳開機目錄中可開機項目的平台代碼 (0x00 = BIOS, 0xEF = UEFI)。"""
        if self.eltorito_catalog is None:
            return set()
        cat = self._block(self.eltorito_catalog)
        if len(cat) < 64 or cat[0] != 1 or cat[30:32] != b"\x55\xaa":
            return set()
        plats: set[int] = set()
        platform = cat[1]
        if cat[32] == 0x88:
            plats.add(platform)
        pos = 64
        while pos + 32 <= len(cat):
            hdr = cat[pos]
            if hdr not in (0x90, 0x91):
                break
            platform = cat[pos + 1]
            n = struct.unpack_from("<H", cat, pos + 2)[0]
            pos += 32
            for _ in range(n):
                if pos + 32 > len(cat):
                    break
                if cat[pos] == 0x88:
                    plats.add(platform)
                pos += 32
            if hdr == 0x91:
                break
        return plats


def _rock_ridge_name(su: bytes) -> str | None:
    pos, parts = 0, []
    while pos + 4 <= len(su):
        sig, ln = su[pos:pos + 2], su[pos + 2]
        if ln < 4:
            break
        if sig == b"NM":
            flags = su[pos + 4]
            if flags & 0x06:  # . / ..
                return None
            parts.append(su[pos + 5:pos + ln].decode("utf-8", errors="replace"))
            if not flags & 0x01:
                break
        elif sig == b"ST":
            break
        pos += ln
    return "".join(parts) if parts else None


# ---------------------------------------------------------------- 分析結果

# 不同發行版家族的 Persistence 設定
PERSISTENCE = {
    "casper": {"label": "writable", "param": "persistent", "conf": None},
    "debian-live": {"label": "persistence", "param": "persistence", "conf": "/ union\n"},
}


@dataclass
class ImageInfo:
    path: str
    file_size: int
    data_size: int | None  # 解壓縮後 (寫入 USB 的) 大小，None = 未知
    compression: str | None
    table: PartitionTable
    is_iso: bool = False
    volume_id: str = ""
    distro: str = ""
    family: str = ""  # casper / debian-live / fedora / arch / windows / winpe / ""
    write_mode: str = "raw"  # raw = 逐位元組寫入；files = 格式化 FAT32 後複製檔案 (WinPE)
    has_bootmgr: bool = False  # 根目錄有 bootmgr + BCD (WinPE 傳統 BIOS 開機需要)
    bios_boot: bool = False
    uefi_boot: bool = False
    uefi_eltorito_only: bool = False  # 只有光碟 El Torito 有 UEFI，USB 分割表沒有 ESP
    efi_arch: list[str] = field(default_factory=list)
    notes: list[tuple[str, dict]] = field(default_factory=list)  # 翻譯 key + 參數

    @property
    def name(self) -> str:
        return self.distro or self.volume_id or os.path.basename(self.path)

    @property
    def persistence(self) -> dict | None:
        """支援 Persistence 時回傳設定 (只支援未壓縮、512 位元組磁區的 MBR/GPT 映像)。"""
        if self.compression or self.data_size is None:
            return None
        if self.table.scheme not in ("mbr", "gpt"):
            return None
        return PERSISTENCE.get(self.family)


def analyze(path: str) -> ImageInfo:
    if not os.path.isfile(path):
        raise ImageError(tr("i_not_found"))
    comp = compression_of(path)
    try:
        with Source(path) as src:
            head = src.read(1 << 20)
    except ImageError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ImageError(tr("i_read_fail", e=e)) from e
    if len(head) < 34 * SECTOR:
        raise ImageError(tr("i_too_small"))

    info = ImageInfo(path=path, file_size=os.path.getsize(path), data_size=uncompressed_size(path),
                     compression=comp, table=parse_partitions(head))

    if comp is None:
        try:
            with open(path, "rb") as fh:
                iso = Iso9660(fh)
                _analyze_iso(info, iso)
        except ValueError:
            # 不是 ISO9660：可能是只有 UDF 的光碟映像 (Windows oscdimg -u2)，或 .img 磁碟映像
            info.is_iso = _is_udf(head)
    elif len(head) >= 17 * ISO_BLOCK and head[16 * ISO_BLOCK + 1:16 * ISO_BLOCK + 6] == b"CD001":
        info.is_iso = True
        info.volume_id = head[16 * ISO_BLOCK + 40:16 * ISO_BLOCK + 72].decode(
            "ascii", errors="replace").strip(" \x00")

    if info.is_iso and not info.table.scheme and info.family not in ("windows", "winpe"):
        # 非 isohybrid：可能是只有 UDF 檔案系統的 Windows / WinPE ISO，掛載後再檢查一次
        _probe_mounted(info)

    if info.family == "windows":
        raise ImageError(tr("i_windows"))
    if info.family == "winpe":
        _finish_winpe(info)
        return info

    t = info.table
    if any(p.is_esp for p in t.partitions):
        info.uefi_boot = True
        info.uefi_eltorito_only = False
    if t.scheme and t.mbr_boot_code:
        info.bios_boot = True

    if info.is_iso and not t.scheme:
        # 純光碟映像 (沒有 isohybrid MBR/GPT)，直接寫入 USB 無法開機
        raise ImageError(tr("i_not_hybrid"))
    if not info.is_iso and not t.scheme:
        info.notes.append(("n_no_table", {}))
    if info.uefi_eltorito_only:
        info.notes.append(("n_uefi_cd_only", {}))
    if info.persistence is None and info.family in PERSISTENCE:
        info.notes.append(("n_persist_unsupported_img", {}))
    return info


def _analyze_iso(info: ImageInfo, iso: Iso9660) -> None:
    info.is_iso = True
    info.volume_id = iso.volume_id
    plats = iso.eltorito_platforms()
    exists = lambda p: iso.lookup(p) is not None  # noqa: E731

    for arch, fname in (("x64", "bootx64.efi"), ("arm64", "bootaa64.efi"), ("ia32", "bootia32.efi")):
        if exists(f"/EFI/BOOT/{fname}"):
            info.efi_arch.append(arch)
    if 0xEF in plats or info.efi_arch:
        info.uefi_eltorito_only = True  # 若分割表有 ESP，analyze() 會改回 False

    if _classify_windows(info, exists, lambda p: iso.read_file(p, 1) is not None):
        return

    disk_info = iso.read_file("/.disk/info", 4096)
    if disk_info:
        info.distro = disk_info.decode("utf-8", errors="replace").strip().splitlines()[0].strip()

    if exists("/casper"):
        info.family = "casper"
    elif exists("/live/filesystem.squashfs") or exists("/live"):
        info.family = "debian-live"
    elif exists("/LiveOS"):
        info.family = "fedora"
    elif exists("/arch"):
        info.family = "arch"

    if not info.distro:
        info.distro = _guess_from_label(iso.volume_id) or ""
    if "tails" in (info.distro + iso.volume_id).lower():
        info.family = "tails"  # Tails 有自己的保存空間機制
        info.notes.append(("n_tails", {}))
    if info.family == "fedora":
        info.notes.append(("n_fedora", {}))


def _is_udf(head: bytes) -> bool:
    """UDF 的 Volume Recognition Sequence 從第 16 個 2048 位元組磁區開始 (BEA01 / NSR02 / NSR03)。"""
    for lba in range(16, 32):
        ident = head[lba * ISO_BLOCK + 1:lba * ISO_BLOCK + 6]
        if ident in (b"NSR02", b"NSR03"):
            return True
        if ident not in (b"BEA01", b"CD001", b"CDW02", b"TEA01", b"BOOT2"):
            break
    return False


# ---------------------------------------------------------------- Windows / WinPE

_WIN_INSTALL = ("/sources/install.wim", "/sources/install.esd", "/sources/install.swm")


def _classify_windows(info: ImageInfo, exists, is_file) -> bool:
    """Windows 安裝 ISO → family=windows；WinPE (有 bootmgr / BCD 但沒有安裝映像) → family=winpe。"""
    if any(exists(p) for p in _WIN_INSTALL):
        info.family = "windows"
        return True
    bios = is_file("/bootmgr") and exists("/boot/bcd")
    uefi = exists("/efi/microsoft/boot/bcd") and any(
        exists(f"/efi/boot/{n}") for n in ("bootx64.efi", "bootaa64.efi", "bootia32.efi"))
    if not (bios or uefi):
        return False
    info.family = "winpe"
    info.write_mode = "files"
    info.has_bootmgr = bios
    if exists("/hbcd_pe.ini"):
        info.distro = "Hiren's BootCD PE"
    elif exists("/sources/boot.wim") and not info.distro:
        info.distro = "Windows PE"
    for arch, fname in (("x64", "bootx64.efi"), ("arm64", "bootaa64.efi"), ("ia32", "bootia32.efi")):
        if exists(f"/efi/boot/{fname}") and arch not in info.efi_arch:
            info.efi_arch.append(arch)
    return True


def _ci_path(root: str, rel: str) -> str | None:
    """在實際檔案系統中以不分大小寫的方式找出路徑。"""
    cur = root
    for part in [p for p in rel.strip("/").split("/") if p]:
        try:
            names = os.listdir(cur)
        except OSError:
            return None
        hit = next((n for n in names if n.lower() == part.lower()), None)
        if hit is None:
            return None
        cur = os.path.join(cur, hit)
    return cur


def _probe_mounted(info: ImageInfo) -> None:
    from . import system

    try:
        root, handle = system.mount_iso(info.path)
    except Exception:  # noqa: BLE001
        return
    try:
        if not info.volume_id:
            info.volume_id = os.path.basename(root.rstrip("/\\"))
        _classify_windows(info, lambda p: _ci_path(root, p) is not None,
                          lambda p: (q := _ci_path(root, p)) is not None and os.path.isfile(q))
    finally:
        system.unmount_iso(handle)


def _finish_winpe(info: ImageInfo) -> None:
    from . import winpe

    info.uefi_boot = bool(info.efi_arch)
    info.uefi_eltorito_only = False
    info.bios_boot = info.has_bootmgr and winpe.assets_available()
    info.notes = [n for n in info.notes if n[0] != "n_uefi_cd_only"]
    info.notes.append(("n_winpe", {}))
    if not info.has_bootmgr:
        info.notes.append(("n_winpe_no_bios", {}))
    if not info.distro:
        info.distro = info.volume_id or "Windows PE"


_LABELS = {
    "ubuntu": "Ubuntu", "kubuntu": "Kubuntu", "xubuntu": "Xubuntu", "lubuntu": "Lubuntu",
    "linux mint": "Linux Mint", "linuxmint": "Linux Mint", "fedora": "Fedora", "debian": "Debian",
    "kali": "Kali Linux", "pop_os": "Pop!_OS", "pop-os": "Pop!_OS", "zorin": "Zorin OS",
    "elementary": "elementary OS", "manjaro": "Manjaro", "arch": "Arch Linux",
    "opensuse": "openSUSE", "systemrescue": "SystemRescue", "rescue": "SystemRescue",
    "gparted": "GParted Live", "clonezilla": "Clonezilla Live", "rescuezilla": "Rescuezilla",
    "tails": "Tails", "endeavour": "EndeavourOS", "mx": "MX Linux", "core": "Tiny Core Linux",
    "proxmox": "Proxmox VE", "truenas": "TrueNAS", "nixos": "NixOS", "rocky": "Rocky Linux",
    "alma": "AlmaLinux", "centos": "CentOS", "memtest": "Memtest86+",
}


def _guess_from_label(label: str) -> str:
    low = label.lower().replace("_", " ")
    best = ""
    for key, name in _LABELS.items():
        if key.replace("_", " ") in low and len(key) > len(best):
            best = key
    return _LABELS[best] if best else ""


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1000
    return f"{n:.1f} TB"


def zstd_available() -> bool:
    try:
        from compression import zstd  # noqa: F401

        return True
    except ImportError:
        return shutil.which("zstd") is not None
