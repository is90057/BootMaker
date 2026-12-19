"""不需要 USB 的單元測試：分割表編輯、映像讀取 / 解壓縮、校驗檔解析、寫入目標。

執行：.venv/bin/python -m pytest -q
"""

from __future__ import annotations

import gzip
import hashlib
import lzma
import os
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile
import zlib

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bootmaker import checksum, image, persistence  # noqa: E402
from bootmaker.image import SECTOR  # noqa: E402
from bootmaker.rawdisk import Target  # noqa: E402

MiB = 1 << 20


# ---------------------------------------------------------------- 測試用映像產生器


def make_mbr_image(size_sectors: int = 2048 * 20) -> bytes:
    """仿 isohybrid：MBR 開機碼 + 一個 0x17 分割區 + 一個 ESP。"""
    mbr = bytearray(SECTOR)
    mbr[:16] = b"\xeb\x63\x90" + b"BOOTCODE" + bytes(5)
    for i, (ptype, start, count, boot) in enumerate(
            [(0x17, 0, size_sectors - 2048, 0x80), (0xEF, size_sectors - 2048, 2048, 0)]):
        off = 446 + 16 * i
        mbr[off] = boot
        mbr[off + 4] = ptype
        struct.pack_into("<II", mbr, off + 8, start, count)
    mbr[510:512] = b"\x55\xaa"
    return bytes(mbr) + bytes((size_sectors - 1) * SECTOR)


def make_gpt_image(size_sectors: int = 2048 * 20, num_entries: int = 128) -> bytes:
    """仿 xorriso 產生的 GPT 混合映像 (備份 GPT 在映像結尾)。"""
    img = bytearray(size_sectors * SECTOR)
    img[:3] = b"\xeb\x63\x90"
    off = 446
    img[off + 4] = 0xEE
    struct.pack_into("<II", img, off + 8, 1, size_sectors - 1)
    img[510:512] = b"\x55\xaa"

    esize = 128
    ent_sectors = num_entries * esize // SECTOR
    entries = bytearray(num_entries * esize)
    e = bytearray(esize)
    e[0:16] = image.GUID_ESP.bytes_le
    e[16:32] = uuid.uuid4().bytes_le
    struct.pack_into("<QQ", e, 32, 64, 64 + 2047)
    e[56:56 + 10] = "EFI".encode("utf-16-le").ljust(10, b"\x00")
    entries[0:esize] = e
    ecrc = zlib.crc32(entries) & 0xFFFFFFFF

    def header(my, alt, ent_lba):
        h = bytearray(92)
        h[0:8] = b"EFI PART"
        struct.pack_into("<IIII", h, 8, 0x10000, 92, 0, 0)
        struct.pack_into("<QQQQ", h, 24, my, alt, 2 + ent_sectors, size_sectors - 2 - ent_sectors)
        h[56:72] = uuid.uuid4().bytes_le
        struct.pack_into("<QIII", h, 72, ent_lba, num_entries, esize, ecrc)
        struct.pack_into("<I", h, 16, zlib.crc32(h) & 0xFFFFFFFF)
        return bytes(h)

    last = size_sectors - 1
    img[SECTOR:SECTOR + 92] = header(1, last, 2)
    img[2 * SECTOR:2 * SECTOR + len(entries)] = entries
    b_ent = last - ent_sectors
    img[b_ent * SECTOR:b_ent * SECTOR + len(entries)] = entries
    img[last * SECTOR:last * SECTOR + 92] = header(last, 1, b_ent)
    return bytes(img)


def check_gpt(dev: bytes, disk_sectors: int) -> list[image.Partition]:
    """驗證主要與備份 GPT 的 CRC 與交叉參照。"""
    def hdr_ok(h: bytes) -> dict:
        hsize = struct.unpack_from("<I", h, 12)[0]
        crc = struct.unpack_from("<I", h, 16)[0]
        hh = bytearray(h[:hsize])
        struct.pack_into("<I", hh, 16, 0)
        assert zlib.crc32(hh) & 0xFFFFFFFF == crc, "header CRC"
        my, alt, first, last = struct.unpack_from("<QQQQ", h, 24)
        ent_lba, num, esize, ecrc = struct.unpack_from("<QIII", h, 72)
        ents = dev[ent_lba * SECTOR:ent_lba * SECTOR + num * esize]
        assert zlib.crc32(ents) & 0xFFFFFFFF == ecrc, "entries CRC"
        return dict(my=my, alt=alt, last=last, ent_lba=ent_lba)

    p = hdr_ok(dev[SECTOR:2 * SECTOR])
    assert p["my"] == 1 and p["alt"] == disk_sectors - 1
    b = hdr_ok(dev[(disk_sectors - 1) * SECTOR:disk_sectors * SECTOR])
    assert b["my"] == disk_sectors - 1 and b["alt"] == 1 and b["last"] == p["last"]
    parts = image.parse_gpt(dev)
    for x in parts:
        assert x.end - 1 <= p["last"]
    return parts


# ---------------------------------------------------------------- 分割表


def test_parse_mbr():
    t = image.parse_partitions(make_mbr_image())
    assert t.scheme == "mbr" and t.mbr_boot_code
    assert [p.type for p in t.partitions] == ["0x17", "0xef"]
    assert t.partitions[1].is_esp


def test_parse_gpt():
    t = image.parse_partitions(make_gpt_image())
    assert t.scheme == "gpt"
    assert len(t.partitions) == 1 and t.partitions[0].is_esp and t.partitions[0].name == "EFI"


def test_plan_alignment_and_limits():
    t = image.parse_partitions(make_mbr_image())
    img_size = 20 * MiB
    start, size = persistence.plan(t, img_size, 8 * 1000**3)
    assert start % MiB == 0 and start >= img_size and size % MiB == 0
    start2, size2 = persistence.plan(t, img_size, 8 * 1000**3, want_bytes=1000**3)
    assert start2 == start and size2 <= 1000**3
    with pytest.raises(persistence.PersistenceError):
        persistence.plan(t, img_size, img_size + 100 * MiB)


def test_add_mbr_partition():
    img = make_mbr_image()
    out = persistence.add_mbr_partition(img[:SECTOR], 2048 * 64, 2048 * 100)
    t = image.parse_partitions(out + img[SECTOR:])
    assert [p.type for p in t.partitions] == ["0x17", "0xef", "0x83"]
    assert t.partitions[2].start == 2048 * 64 and t.partitions[2].sectors == 2048 * 100
    assert out[:440] == img[:440]  # 開機碼不能動到


def test_add_gpt_partition_moves_backup_to_disk_end(monkeypatch):
    monkeypatch.setattr(persistence, "MIN_SIZE", 16 * MiB)
    img = make_gpt_image()
    disk_sectors = 2048 * 200  # 100 MiB 的「USB」
    dev = bytearray(disk_sectors * SECTOR)
    dev[:len(img)] = img
    start, size = persistence.plan(image.parse_partitions(bytes(dev)), len(img), len(dev))
    writes = persistence.add_gpt_partition(bytes(dev), disk_sectors, start // SECTOR, size // SECTOR, "writable")
    for lba, data in writes.items():
        dev[lba * SECTOR:lba * SECTOR + len(data)] = data
    parts = check_gpt(bytes(dev), disk_sectors)
    new = parts[-1]
    assert new.name == "writable" and new.type == str(image.GUID_LINUX_FS).upper()
    assert new.start * SECTOR == start and new.sectors * SECTOR == size
    # 保護性 MBR 延伸到整顆磁碟
    assert struct.unpack_from("<I", dev, 446 + 12)[0] == disk_sectors - 1


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_gpt_recognised_by_macos(tmp_path, monkeypatch):
    """讓 macOS 自己的 GPT 解析器確認修改後的分割表 (含備份 GPT) 有效。"""
    monkeypatch.setattr(persistence, "MIN_SIZE", 16 * MiB)
    img = make_gpt_image()
    disk_sectors = 2048 * 200
    path = tmp_path / "disk.img"
    with Target.open_file(str(path), disk_sectors * SECTOR) as t:
        t.pwrite(img, 0)
        start, size = persistence.plan(image.parse_partitions(img), len(img), t.size)
        for lba, data in persistence.add_gpt_partition(
                t.pread(persistence.HEAD_BYTES, 0), disk_sectors, start // SECTOR, size // SECTOR,
                "writable").items():
            t.pwrite(data, lba * SECTOR)
    out = subprocess.run(["hdiutil", "imageinfo", "-plist", str(path)], capture_output=True)
    assert out.returncode == 0
    import plistlib

    info = plistlib.loads(out.stdout)
    names = [p.get("partition-name") for p in info["partitions"]["partitions"]]
    assert "writable" in names, names


# ---------------------------------------------------------------- 映像讀取


@pytest.mark.parametrize("ext", ["", ".gz", ".xz", ".zip"])
def test_source_decompression(tmp_path, ext):
    raw = make_mbr_image(2048 * 2) + os.urandom(3 * MiB + 123)
    p = tmp_path / ("disk.img" + ext)
    if ext == "":
        p.write_bytes(raw)
    elif ext == ".gz":
        p.write_bytes(gzip.compress(raw))
    elif ext == ".xz":
        p.write_bytes(lzma.compress(raw))
    elif ext == ".zip":
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("readme.txt", "hi")
            zf.writestr("os.img", raw)
    with image.Source(str(p)) as src:
        got = b""
        while chunk := src.read(MiB):
            got += chunk
        assert src.progress_fraction() > 0.99
    assert got == raw
    if ext in ("", ".xz", ".zip"):
        assert image.uncompressed_size(str(p)) == len(raw)
    info = image.analyze(str(p))
    assert info.table.scheme == "mbr" and info.bios_boot and info.uefi_boot
    assert (info.persistence is None)  # 不是 casper / live-boot


@pytest.mark.skipif(shutil.which("hdiutil") is None, reason="需要 macOS hdiutil")
def test_iso9660_reader_and_non_hybrid(tmp_path):
    root = tmp_path / "root"
    (root / "casper").mkdir(parents=True)
    (root / "casper" / "filesystem.squashfs").write_bytes(b"x" * 5000)
    (root / "EFI" / "BOOT").mkdir(parents=True)
    (root / "EFI" / "BOOT" / "BOOTX64.EFI").write_bytes(b"MZ")
    iso = tmp_path / "test.iso"
    subprocess.run(["hdiutil", "makehybrid", "-iso", "-joliet", "-default-volume-name", "UBUNTU_TEST",
                    "-o", str(iso), str(root)], check=True, capture_output=True)
    with open(iso, "rb") as fh:
        r = image.Iso9660(fh)
        assert r.volume_id == "UBUNTU_TEST"
        assert r.lookup("/casper/filesystem.squashfs").size == 5000
        assert r.lookup("/efi/boot/bootx64.efi") is not None
    # 純 ISO (沒有 MBR) 寫進 USB 無法開機 → 要拒絕
    with pytest.raises(image.ImageError):
        image.analyze(str(iso))


def test_xz_size(tmp_path):
    data = os.urandom(MiB) * 3
    p = tmp_path / "a.img.xz"
    p.write_bytes(lzma.compress(data, format=lzma.FORMAT_XZ))
    assert image.uncompressed_size(str(p)) == len(data)


# ---------------------------------------------------------------- 校驗檔


def test_checksum_files(tmp_path):
    iso = tmp_path / "ubuntu-24.04-desktop-amd64.iso"
    iso.write_bytes(b"hello")
    h = hashlib.sha256(b"hello").hexdigest()
    (tmp_path / "SHA256SUMS").write_text(f"{'0' * 64} *other.iso\n{h} *ubuntu-24.04-desktop-amd64.iso\n")
    assert checksum.find_expected(str(iso))[0] == h
    assert checksum.sha256_file(str(iso)) == h

    (tmp_path / "SHA256SUMS").unlink()
    (tmp_path / "Fedora-CHECKSUM").write_text(f"SHA256 (ubuntu-24.04-desktop-amd64.iso) = {h.upper()}\n")
    assert checksum.find_expected(str(iso))[0] == h

    (tmp_path / "Fedora-CHECKSUM").unlink()
    (tmp_path / "ubuntu-24.04-desktop-amd64.iso.sha256").write_text(h + "\n")
    assert checksum.find_expected(str(iso))[0] == h
    assert checksum.normalize(f"sha256: {h.upper()}  ") == h


# ---------------------------------------------------------------- 寫入目標


def test_target_alignment(tmp_path):
    with Target.open_file(str(tmp_path / "t.img"), 4 * MiB) as t:
        t.pwrite(b"\x01" * 1024, 512)
        assert t.pread(1024, 512) == b"\x01" * 1024
        with pytest.raises(Exception):
            t.pwrite(b"x" * 100, 0)
        t.zero(0, 2 * MiB)
        assert t.pread(1024, 512) == bytes(1024)


@pytest.mark.skipif(not __import__("bootmaker.system", fromlist=["x"]).find_mke2fs(), reason="需要 mke2fs")
def test_persistence_end_to_end(tmp_path):
    from bootmaker import system

    img = make_gpt_image()
    disk = tmp_path / "usb.img"
    with Target.open_file(str(disk), 2 * 1000**3) as t:
        t.pwrite(img, 0)
        info = image.ImageInfo(path="x.iso", file_size=len(img), data_size=len(img), compression=None,
                               table=image.parse_partitions(img), family="debian-live")
        start, size = persistence.create(t, info, len(img), log=lambda *_: None)
        check_gpt(t.pread(t.size, 0), t.size // SECTOR)
    e2 = os.path.join(os.path.dirname(system.find_mke2fs()), "e2fsck")
    if os.path.exists(e2):
        part = tmp_path / "part.img"
        with open(disk, "rb") as fi, open(part, "wb") as fo:
            fi.seek(start)
            fo.write(fi.read(size))
        r = subprocess.run([e2, "-fn", str(part)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        dbg = os.path.join(os.path.dirname(e2), "debugfs")
        out = subprocess.run([dbg, "-R", "cat /persistence.conf", str(part)], capture_output=True, text=True)
        assert "/ union" in out.stdout


# ---------------------------------------------------------------- WinPE


def make_winpe_tree(root, install=False, bootmgr=True):
    files = {
        "EFI/BOOT/BOOTX64.EFI": b"MZ" + bytes(100),
        "EFI/Microsoft/Boot/BCD": b"regf",
        "sources/boot.wim": b"MSWIM\0\0\0" + os.urandom(3000),
        "Boot/BCD": b"regf",
    }
    if bootmgr:
        files["bootmgr"] = os.urandom(4000)
    if install:
        files["sources/install.wim"] = b"MSWIM"
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def _mkiso(tmp_path, name, fs_args, **kw):
    root = tmp_path / (name + "_root")
    make_winpe_tree(root, **kw)
    iso = tmp_path / (name + ".iso")
    subprocess.run(["hdiutil", "makehybrid", *fs_args, "-default-volume-name", "WINPE_TEST",
                    "-o", str(iso), str(root)], check=True, capture_output=True)
    return iso


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
@pytest.mark.parametrize("fs_args", [["-iso", "-joliet"], ["-udf"]], ids=["iso9660", "udf-only"])
def test_winpe_detection(tmp_path, fs_args):
    info = image.analyze(str(_mkiso(tmp_path, "pe", fs_args)))
    assert info.family == "winpe" and info.write_mode == "files"
    assert info.has_bootmgr and info.bios_boot and info.uefi_boot and info.efi_arch == ["x64"]
    assert info.persistence is None


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_windows_installer_still_rejected(tmp_path):
    with pytest.raises(image.ImageError, match="winUSBCreator"):
        from bootmaker import i18n
        i18n.set_language("en")
        image.analyze(str(_mkiso(tmp_path, "win", ["-udf"], install=True)))


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_winpe_uefi_only(tmp_path):
    info = image.analyze(str(_mkiso(tmp_path, "uefi", ["-iso", "-joliet"], bootmgr=False)))
    assert info.family == "winpe" and not info.has_bootmgr and not info.bios_boot and info.uefi_boot


def test_build_bios_head_keeps_partition_table():
    from bootmaker import winpe

    head = bytearray(2048 * SECTOR)
    head[0x1B8:0x1BC] = b"SIGN"
    entry = bytearray(16)
    entry[4] = 0x0C
    struct.pack_into("<II", entry, 8, 2048, 2048 * 100)
    head[446:462] = entry
    head[510:512] = b"\x55\xaa"
    out = winpe.build_bios_head(bytes(head))
    assert len(out) == len(head)
    boot = (winpe.ASSETS / "grub_boot.img").read_bytes()
    core = (winpe.ASSETS / "grub_core.img").read_bytes()
    assert out[0x1BE] == 0x80 and out[0x1BF:0x1FE] == head[0x1BF:0x1FE]  # 分割表只改作用中旗標
    assert out[0x1B8:0x1BC] == b"SIGN" and out[510:512] == b"\x55\xaa"
    assert struct.unpack_from("<Q", out, 0x5C)[0] == 1 and out[0x66:0x68] == b"\x90\x90"
    assert out[2:0x5C] == boot[2:0x5C]
    assert out[SECTOR:SECTOR + len(core)] == core
    with pytest.raises(winpe.WinPEError):  # 空隙不足
        small = bytearray(head[:SECTOR * 64])
        struct.pack_into("<I", small, 446 + 8, 64)
        winpe.build_bios_head(bytes(small))


# ---------------------------------------------------------------- ReactOS

REACTOS_INI = """[FREELOADER]
DefaultOS=LiveImg
TimeOut=5

[Display]
TitleText=ReactOS LiveImg

[Operating Systems]
LiveImg="ReactOS LiveImg"
LiveImg_Debug="ReactOS LiveImg (Debug)"
LiveImg_RamDisk="ReactOS LiveImg in RAM"
Setup_RamDisk="ReactOS Setup in RAM"

[LiveImg]
BootType=Windows2003
SystemPath=multi(0)disk(0)cdrom(0)\\reactos
Options=/MININT

[LiveImg_Debug]
BootType=Windows2003
SystemPath=multi(0)disk(0)cdrom(0)\\reactos
;Options=/DEBUG /DEBUGPORT=COM1 /BAUDRATE=115200 /SOS /MININT
Options=/DEBUG /MININT

[Setup_RamDisk]
BootType=Windows2003
SystemPath=ramdisk(0)\\reactos
Options=/MININT /RDPATH=reactos.img

[LiveImg_RamDisk]
BootType=Windows2003
SystemPath=ramdisk(0)\\reactos
Options=/MININT /RDPATH=
""".replace("\n", "\r\n")


def test_reactos_ini_helpers():
    from bootmaker import reactos

    assert reactos.default_entry(REACTOS_INI) == "LiveImg"
    assert reactos.ramdisk_entry(REACTOS_INI) == "LiveImg_RamDisk"  # 偏好 Live 而非 Setup
    assert reactos.ramdisk_entry(REACTOS_INI.replace("ramdisk(0)", "multi(0)")) == ""


def test_reactos_set_default_keeps_length():
    from bootmaker import reactos

    data = REACTOS_INI.encode()
    out = reactos.set_default(data, "LiveImg_RamDisk")
    assert len(out) == len(data)
    text = out.decode()
    assert reactos.default_entry(text) == "LiveImg_RamDisk"
    assert reactos.sections(text).keys() == reactos.sections(REACTOS_INI).keys()
    for name in ("LiveImg", "LiveImg_RamDisk", "Setup_RamDisk"):  # 非註解內容完全不變
        assert reactos.sections(text)[name] == reactos.sections(REACTOS_INI)[name]
    # 改回較短的名稱：以註解補足長度
    back = reactos.set_default(out, "LiveImg")
    assert len(back) == len(data) and reactos.default_entry(back.decode()) == "LiveImg"
    # 沒有註解可以縮減時拒絕修改
    bare = "\r\n".join(l for l in REACTOS_INI.split("\r\n") if not l.startswith(";")).encode()
    with pytest.raises(reactos.ReactOSError):
        reactos.set_default(bare, "LiveImg_RamDisk")
    with pytest.raises(reactos.ReactOSError):
        reactos.set_default(b"[Display]\r\nTitleText=x\r\n", "LiveImg_RamDisk")


def _reactos_iso(tmp_path, ini: str = REACTOS_INI):
    root = tmp_path / "ros_root"
    (root / "loader").mkdir(parents=True)
    (root / "loader" / "isombr.bin").write_bytes(os.urandom(512))
    (root / "reactos").mkdir()
    (root / "reactos" / "ntoskrnl.exe").write_bytes(b"MZ" + os.urandom(5000))
    (root / "freeldr.ini").write_bytes(ini.encode())
    iso = tmp_path / "ReactOS-0.4.16-i386.iso"
    subprocess.run(["hdiutil", "makehybrid", "-iso", "-joliet", "-default-volume-name", "ReactOS",
                    "-o", str(iso), str(root)], check=True, capture_output=True)
    # 模擬 isohybrid：系統區放 MBR (開機碼 + 0x96 分割區)
    data = bytearray(iso.read_bytes())
    data[0:440] = b"\xfa" + os.urandom(439)
    entry = bytearray(16)
    entry[0], entry[4] = 0x80, 0x96
    struct.pack_into("<II", entry, 8, 0, len(data) // SECTOR)
    data[446:462] = entry
    data[510:512] = b"\x55\xaa"
    iso.write_bytes(bytes(data))
    return iso


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_reactos_detection_and_patch(tmp_path):
    from bootmaker import reactos, system
    from bootmaker.worker import WriteWorker

    iso = _reactos_iso(tmp_path)
    info = image.analyze(str(iso))
    assert info.family == "reactos" and info.write_mode == "raw"
    assert info.distro == "ReactOS 0.4.16" and info.reactos_ramdisk == "LiveImg_RamDisk"
    assert info.reactos_ini and info.reactos_ini[1] == len(REACTOS_INI)
    assert [k for k, _ in info.notes] == ["n_reactos_bios"]

    # 模擬已寫入的 USB，執行寫入後修改步驟
    dev = tmp_path / "usb.bin"
    raw = iso.read_bytes()
    dev.write_bytes(raw + bytes(1024 * 1024))
    disk = system.Disk("disk9", "test", dev.stat().st_size, "USB")
    w = WriteWorker(info, disk, reactos_ramdisk=True)
    target = Target.open_file(str(dev))
    try:
        w._reactos_default(target)
    finally:
        target.close()
    assert w.warnings == []
    out = dev.read_bytes()
    lba, size = info.reactos_ini
    ini = out[lba * 2048:lba * 2048 + size].decode()
    assert reactos.default_entry(ini) == "LiveImg_RamDisk"
    changed = [i for i in range(len(raw)) if out[i] != raw[i]]
    assert changed and lba * 2048 <= changed[0] and changed[-1] < lba * 2048 + size  # 只動到 freeldr.ini
    info2 = image.analyze(str(dev))
    assert info2.family == "reactos" and info2.reactos_ramdisk == ""  # 已是預設

    # USB 內容與映像不符時只產生警告，不修改
    w2 = WriteWorker(info, disk, reactos_ramdisk=True)
    target = Target.open_file(str(dev))
    try:
        w2._reactos_default(target)
    finally:
        target.close()
    assert len(w2.warnings) == 1 and dev.read_bytes() == out


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_reactos_without_ramdisk_entry(tmp_path):
    ini = REACTOS_INI.replace("ramdisk(0)", "multi(0)disk(0)cdrom(0)")
    info = image.analyze(str(_reactos_iso(tmp_path, ini)))
    assert info.family == "reactos" and info.reactos_ramdisk == ""
    assert [k for k, _ in info.notes] == ["n_reactos_bios", "n_reactos_xhci"]


# ---------------------------------------------------------------- Batocera / FAT


def _fat_image(tmp_path, name, files, fs="MS-DOS FAT32", label="BATOCERA", size="40m"):
    """用 hdiutil 建立 GPT + FAT 的原始磁碟映像 (.img)。"""
    src = tmp_path / (name + "_src")
    for rel, data in files.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    out = tmp_path / name
    subprocess.run(["hdiutil", "create", "-size", size, "-fs", fs, "-volname", label, "-layout", "GPTSPUD",
                    "-format", "UDTO", "-srcfolder", str(src), str(out)], check=True, capture_output=True)
    img = tmp_path / (name + ".img")
    (tmp_path / (name + ".cdr")).rename(img)
    return img


BATOCERA_FILES = {
    "batocera-boot.conf": b"sharedevice=INTERNAL\nautoresize=true\n",
    "boot/batocera.board": b"x86_64\n",
    "boot/linux": os.urandom(70000),
    "EFI/BOOT/BOOTX64.EFI": b"MZ" + bytes(5000),
    "EFI/BOOT/BOOTIA32.EFI": b"MZ" + bytes(5000),
    "ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer": b"0\x82",
}


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
@pytest.mark.parametrize("fs", ["MS-DOS FAT32", "MS-DOS FAT16"])
def test_fat_reader(tmp_path, fs):
    from bootmaker import fat

    big = os.urandom(300000)
    img = _fat_image(tmp_path, "fat", {"Dir/Sub/Long File Name.bin": big, "a.txt": b"hello"}, fs=fs, label="TESTFAT")
    data = img.read_bytes()
    t = image.parse_partitions(data)
    f = fat.Fat(lambda o, n: data[o:o + n] if o + n <= len(data) else None, t.partitions[0].start * SECTOR)
    assert f.label == "TESTFAT" and f.bits == (32 if "32" in fs else 16)
    assert f.read_file("/A.TXT") == b"hello"
    assert f.read_file("/dir/sub/long file name.bin") == big  # 長檔名、跨多個叢集
    assert f.read_file("/dir/sub/long file name.bin", 100) == big[:100]
    assert f.lookup("/nope") is None and f.read_file("/Dir") is None
    # 讀不到的範圍 (壓縮映像超過上限) 當作找不到
    e = f.lookup("/dir/sub/long file name.bin")
    cutoff = f.data_off + (e.cluster - 2) * f.cluster_size + 1
    g = fat.Fat(lambda o, n: data[o:o + n] if o + n <= cutoff else None, t.partitions[0].start * SECTOR)
    assert g.read_file("/dir/sub/long file name.bin") is None


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_batocera_detection(tmp_path):
    img = _fat_image(tmp_path, "batocera-x86_64-44-20261116", BATOCERA_FILES)
    info = image.analyze(str(img))
    assert info.family == "batocera" and info.batocera_board == "x86_64"
    assert info.distro == "Batocera 44 (x86_64)"
    assert info.uefi_boot and sorted(info.efi_arch) == ["ia32", "x64"]  # Basic Data 分割區也看得到 EFI/BOOT
    assert info.builtin_storage == "SHARE" and info.persistence is None
    assert [k for k, _ in info.notes] == ["n_batocera", "n_batocera_secureboot"]

    # 壓縮後：不知道解壓縮大小，改用 GPT 推算 USB 需要的容量
    gz = tmp_path / "batocera-x86_64-44-20261116.img.gz"
    with gzip.open(gz, "wb", compresslevel=1) as fh:
        fh.write(img.read_bytes())
    zinfo = image.analyze(str(gz))
    assert zinfo.data_size is None and zinfo.need_size == img.stat().st_size
    assert zinfo.family == "batocera" and zinfo.uefi_boot and zinfo.distro == info.distro


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_batocera_other_board(tmp_path):
    files = {k: v for k, v in BATOCERA_FILES.items() if not k.startswith(("EFI", "ENROLL", "boot/batocera"))}
    info = image.analyze(str(_fat_image(tmp_path, "batocera-bcm2712-44-20261115", files)))
    assert info.family == "batocera" and info.batocera_board == "bcm2712"  # 沒有 board 檔時從檔名判斷
    assert "Raspberry Pi 5" in info.distro and not info.uefi_boot
    assert ("n_batocera_board", {"board": "Raspberry Pi 5 / 500 / CM5"}) in info.notes


@pytest.mark.skipif(sys.platform != "darwin", reason="需要 macOS hdiutil")
def test_plain_fat_image_not_batocera(tmp_path):
    info = image.analyze(str(_fat_image(tmp_path, "plain", {"EFI/BOOT/BOOTAA64.EFI": b"MZ"}, label="BOOT")))
    assert info.family == "" and info.uefi_boot and info.efi_arch == ["aa64"] and not info.builtin_storage
