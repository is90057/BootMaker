"""Persistence (保存分割區)：讓 Live OS 的設定、安裝的軟體與檔案在重新開機後保留。

做法：映像寫入 USB 後，在映像之後的空間新增一個分割區 (MBR 或 GPT 都支援)，
並放入 ext4 檔案系統：
  * Ubuntu / Mint 等 casper 系：標籤 writable，開機參數 persistent
  * Debian Live / Kali 等 live-boot 系：標籤 persistence，內含 persistence.conf ("/ union")

ext4 先用 mke2fs 在本機建立成稀疏檔 (sparse file)，再只把有資料的區段寫到 USB，
所以 32GB 的保存分割區也只需要寫入數百 MB。
"""

from __future__ import annotations

import os
import re
import struct
import subprocess
import tempfile
import uuid
import zlib

from . import image, system
from .i18n import tr
from .image import GUID_LINUX_FS, SECTOR
from .rawdisk import Target

ALIGN = 1 << 20  # 分割區以 1 MiB 對齊
MIN_SIZE = 256 << 20
MBR_LINUX = 0x83
MBR_MAX_SECTORS = 0xFFFFFFFF
HEAD_BYTES = 2 << 20  # 讀取磁碟開頭 2 MiB，足以涵蓋 MBR + GPT 標頭與分割項目


class PersistenceError(RuntimeError):
    pass


def _align_up(n: int, a: int = ALIGN) -> int:
    return (n + a - 1) // a * a


def _align_down(n: int, a: int = ALIGN) -> int:
    return n // a * a


def plan(table: image.PartitionTable, image_size: int, disk_size: int,
         want_bytes: int = 0) -> tuple[int, int]:
    """計算新分割區的位置，回傳 (起始位元組, 大小位元組)。want_bytes=0 表示用完剩餘空間。"""
    if table.scheme == "mbr" and len(table.partitions) >= 4:
        raise PersistenceError(tr("p_mbr_full"))
    used = max(image_size, table.used_end * SECTOR)
    start = _align_up(used)
    end = disk_size
    if table.scheme == "gpt":
        end -= 33 * SECTOR + SECTOR  # 備份 GPT (32 個項目磁區 + 標頭) 與保留
    elif table.scheme == "mbr":
        end = min(end, MBR_MAX_SECTORS * SECTOR)
    else:
        raise PersistenceError(tr("p_no_table"))
    end = _align_down(end)
    if want_bytes:
        end = min(end, start + _align_down(want_bytes))
    size = end - start
    if size < MIN_SIZE:
        raise PersistenceError(tr("p_no_space", free=image.human_size(max(size, 0)),
                                  need=image.human_size(MIN_SIZE)))
    return start, size


# ---------------------------------------------------------------- 分割表


def _chs(lba: int) -> bytes:
    heads, spt = 255, 63
    c = lba // (heads * spt)
    if c > 1023:
        return b"\xfe\xff\xff"
    h = (lba // spt) % heads
    s = lba % spt + 1
    return bytes([h, s | ((c >> 2) & 0xC0), c & 0xFF])


def add_mbr_partition(mbr: bytes, start_lba: int, sectors: int) -> bytes:
    """在 MBR 的空白項目加入 Linux (0x83) 分割區。"""
    out = bytearray(mbr[:SECTOR])
    if out[510:512] != b"\x55\xaa":
        raise PersistenceError(tr("p_no_table"))
    for i in range(4):
        off = 446 + 16 * i
        if out[off + 4] == 0 and not any(out[off + 8:off + 16]):
            out[off:off + 16] = (
                b"\x00" + _chs(start_lba) + bytes([MBR_LINUX]) + _chs(start_lba + sectors - 1)
                + struct.pack("<II", start_lba, min(sectors, MBR_MAX_SECTORS)))
            return bytes(out)
    raise PersistenceError(tr("p_mbr_full"))


def _extend_protective(mbr: bytearray, disk_sectors: int) -> None:
    """GPT 的保護性 MBR (0xEE) 改成涵蓋整顆磁碟。"""
    for i in range(4):
        off = 446 + 16 * i
        if mbr[off + 4] == image.MBR_TYPE_GPT:
            start = struct.unpack_from("<I", mbr, off + 8)[0]
            count = min(disk_sectors - start, MBR_MAX_SECTORS)
            struct.pack_into("<I", mbr, off + 12, count)
            mbr[off + 5:off + 8] = _chs(start + count - 1)


def _crc(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def _header_with_crc(hdr: bytearray) -> bytes:
    struct.pack_into("<I", hdr, 16, 0)
    struct.pack_into("<I", hdr, 16, _crc(bytes(hdr)))
    return bytes(hdr)


def add_gpt_partition(head: bytes, disk_sectors: int, start_lba: int, sectors: int,
                      name: str) -> dict[int, bytes]:
    """產生要寫入的磁區內容 {LBA: data}：更新主要 GPT、在磁碟尾端重建備份 GPT。

    ISO 映像的備份 GPT 在映像結尾 (不是磁碟結尾)，這裡一併搬到磁碟最後面並延伸可用範圍。
    """
    hdr = image.gpt_header(head)
    if hdr is None:
        raise PersistenceError(tr("p_no_table"))
    ent_off = hdr.entries_lba * SECTOR
    entries = bytearray(head[ent_off:ent_off + hdr.entries_bytes])
    if len(entries) < hdr.entries_bytes:
        raise PersistenceError(tr("p_no_table"))
    if _crc(bytes(entries)) != struct.unpack_from("<I", hdr.raw, 88)[0]:
        raise PersistenceError(tr("p_gpt_crc"))

    ent_sectors = (hdr.entries_bytes + SECTOR - 1) // SECTOR
    last_usable = disk_sectors - 1 - ent_sectors - 1
    if start_lba + sectors - 1 > last_usable:
        raise PersistenceError(tr("p_no_space", free="?", need=image.human_size(MIN_SIZE)))

    slot = None
    for i in range(hdr.num_entries):
        if not any(entries[i * hdr.entry_size:i * hdr.entry_size + 16]):
            slot = i
            break
    if slot is None:
        raise PersistenceError(tr("p_mbr_full"))
    e = bytearray(hdr.entry_size)
    e[0:16] = GUID_LINUX_FS.bytes_le
    e[16:32] = uuid.uuid4().bytes_le
    struct.pack_into("<QQQ", e, 32, start_lba, start_lba + sectors - 1, 0)
    e[56:128] = name.encode("utf-16-le")[:72].ljust(72, b"\x00")
    entries[slot * hdr.entry_size:(slot + 1) * hdr.entry_size] = e
    entries_crc = _crc(bytes(entries))
    padded = bytes(entries).ljust(ent_sectors * SECTOR, b"\x00")

    backup_hdr_lba = disk_sectors - 1
    backup_ent_lba = backup_hdr_lba - ent_sectors

    primary = bytearray(hdr.raw)
    struct.pack_into("<QQ", primary, 24, 1, backup_hdr_lba)  # MyLBA, AlternateLBA
    struct.pack_into("<Q", primary, 48, last_usable)
    struct.pack_into("<I", primary, 88, entries_crc)

    backup = bytearray(primary)
    struct.pack_into("<QQ", backup, 24, backup_hdr_lba, 1)
    struct.pack_into("<Q", backup, 72, backup_ent_lba)

    mbr = bytearray(head[:SECTOR])
    _extend_protective(mbr, disk_sectors)

    writes = {
        0: bytes(mbr),
        1: _header_with_crc(primary).ljust(SECTOR, b"\x00"),
        hdr.entries_lba: padded,
        backup_ent_lba: padded,
        backup_hdr_lba: _header_with_crc(backup).ljust(SECTOR, b"\x00"),
    }
    return writes


# ---------------------------------------------------------------- ext4


def mke2fs_version(tool: str) -> tuple[int, int]:
    proc = subprocess.run([tool, "-V"], capture_output=True, text=True)
    m = re.search(r"mke2fs (\d+)\.(\d+)", proc.stdout + proc.stderr)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def build_ext4(tool: str, path: str, size: int, label: str, conf: str | None) -> None:
    """在 path 建立 size 位元組的 ext4 稀疏映像。"""
    with open(path, "wb") as fh:
        fh.truncate(size)
    args = [tool, "-F", "-q", "-t", "ext4", "-L", label, "-m", "0",
            "-E", "lazy_itable_init=1,lazy_journal_init=0,nodiscard"]
    if mke2fs_version(tool) >= (1, 47):
        # 讓舊版 Live 系統 (e2fsprogs < 1.47 / 舊核心) 也能掛載
        args += ["-O", "^orphan_file,^metadata_csum_seed"]
    with tempfile.TemporaryDirectory(prefix="bootmaker-root-") as root:
        if conf:
            with open(os.path.join(root, "persistence.conf"), "w") as fh:
                fh.write(conf)
            args += ["-d", root]
        args.append(path)
        proc = subprocess.run(args, capture_output=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).decode(errors="replace").strip()
        raise PersistenceError(tr("p_mkfs_fail", err=err))


def data_extents(path: str, size: int) -> list[tuple[int, int]]:
    """回傳稀疏檔中有資料的區段 [(offset, length)]；系統不支援時視為整個檔案。"""
    out: list[tuple[int, int]] = []
    fd = os.open(path, os.O_RDONLY)
    try:
        pos = 0
        while pos < size:
            try:
                start = os.lseek(fd, pos, os.SEEK_DATA)
            except OSError:  # ENXIO：之後沒有資料
                break
            end = os.lseek(fd, start, os.SEEK_HOLE)
            out.append((start, min(end, size) - start))
            pos = end
    except (AttributeError, OSError):
        return [(0, size)]
    finally:
        os.close(fd)
    return out


def copy_extents(src: str, target: Target, base: int, size: int, cancelled=lambda: False,
                 progress=None, chunk: int = 4 << 20) -> int:
    """把 ext4 稀疏映像寫到 target 的 base 位置，回傳實際寫入的位元組數。"""
    ext = data_extents(src, size)
    total = sum(n for _, n in ext) or 1
    done = 0
    bs = target.block_size
    with open(src, "rb") as fh:
        for off, n in ext:
            a = off // bs * bs
            b = min(_align_up(off + n, bs), size)
            pos = a
            while pos < b:
                if cancelled():
                    return done
                m = min(chunk, b - pos)
                fh.seek(pos)
                data = fh.read(m).ljust(m, b"\x00")
                target.pwrite(data, base + pos)
                pos += m
                done += m
                if progress:
                    progress(min(done / total, 1.0))
    return done


# ---------------------------------------------------------------- 主流程


def create(target: Target, info: image.ImageInfo, image_size: int, want_bytes: int = 0,
           log=print, cancelled=lambda: False, progress=None) -> tuple[int, int]:
    """在已寫入映像的 target 上建立 Persistence 分割區，回傳 (起始, 大小)。"""
    cfg = info.persistence
    if cfg is None:
        raise PersistenceError(tr("p_unsupported"))
    if target.block_size != SECTOR:
        raise PersistenceError(tr("p_sector"))
    tool = system.find_mke2fs()
    if not tool:
        raise PersistenceError(tr("p_need_mke2fs"))

    head = target.pread(HEAD_BYTES, 0)
    table = image.parse_partitions(head)
    start, size = plan(table, image_size, target.size, want_bytes)
    log(tr("p_plan", start=image.human_size(start), size=image.human_size(size), label=cfg["label"]))

    with tempfile.TemporaryDirectory(prefix="bootmaker-") as tmp:
        fs = os.path.join(tmp, "persistence.ext4")
        log(tr("p_mkfs", label=cfg["label"]))
        build_ext4(tool, fs, size, cfg["label"], cfg["conf"])

        # 先清掉分割區頭尾殘留的舊檔案系統簽章，避免 Linux 誤判
        target.zero(start, ALIGN)
        target.zero(start + size - ALIGN, ALIGN)
        written = copy_extents(fs, target, start, size, cancelled, progress)
        log(tr("p_copied", size=image.human_size(written)))
    if cancelled():
        return start, size

    # 最後才寫分割表，確保分割區內容已就緒
    disk_sectors = target.size // SECTOR
    if table.scheme == "gpt":
        writes = add_gpt_partition(head, disk_sectors, start // SECTOR, size // SECTOR, cfg["label"])
    else:
        writes = {0: add_mbr_partition(head, start // SECTOR, size // SECTOR)}
    for lba, data in sorted(writes.items()):
        target.pwrite(data, lba * SECTOR)
    try:
        os.fsync(target.fd)
    except OSError:
        pass

    check = image.parse_partitions(target.pread(HEAD_BYTES, 0))
    if not any(p.start == start // SECTOR for p in check.partitions):
        raise PersistenceError(tr("p_verify_fail"))
    log(tr("p_done", label=cfg["label"]))
    return start, size
