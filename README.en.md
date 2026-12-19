# BootMaker

[繁體中文](ReadMe.md) | **English** | [日本語](README.ja.md)

**Live OS USB Creator**: write Linux and other Live OS images to a USB drive from your Mac (or Windows PC), then boot any computer straight from it. Nothing needs to be installed on the computer's internal disk.

BootMaker is a Python + PyQt6 app. It supports **UEFI** and **legacy BIOS** boot and verifies each write by reading it back. It can also create a **persistence partition**, so the Live OS keeps its settings, installed apps and files across reboots.

UI languages: 繁體中文, 简体中文, English, 日本語. BootMaker follows your system language by default. You can switch languages from the top-right corner of the window, and BootMaker remembers your choice.

Website: <https://siomue.com/#/>

It also makes **WinPE Live USBs** (WinPE built with the Windows ADK, Hiren's BootCD PE, etc.), so you can boot straight into Windows maintenance and rescue tools.

It also makes **ReactOS** (the open-source Windows-compatible OS) Live USBs and **Batocera** retro gaming USBs.

> To make a **Windows installation USB**, use the sister project winUSBCreator. BootMaker tells you to switch to it when it detects a Windows installer ISO.

## Download

Download from [Releases](../../releases):

| Platform | File |
|---|---|
| macOS (Apple Silicon) | `BootMaker-<version>-macOS-arm64.dmg`: drag BootMaker into the Applications folder |
| Windows 10 / 11 (x64) | `BootMaker-<version>-Windows-x64.exe`: run it directly (it asks for administrator rights) |

> The Windows version can't create persistence partitions yet, because it needs mke2fs. Everything else works the same.

## Features

| Feature | Details |
|---|---|
| Supported formats | WinPE ISOs (switches to file-copy mode automatically), `.iso` (isohybrid), `.img` / `.raw` disk images, and the compressed formats `.img.gz` / `.xz` / `.bz2` / `.zst` / `.zip`. Compressed images are decompressed while they're being written |
| Image analysis | Pure-Python parsing of MBR / GPT / ISO9660 / El Torito, with no mounting needed. BootMaker shows the distribution name, BIOS / UEFI bootability, EFI architecture and whether persistence is supported |
| Safety checks | BootMaker refuses CD-only ISOs (neither isohybrid nor WinPE) and Windows installer ISOs, which wouldn't boot from USB. System and internal disks are never listed |
| SHA-256 check | Reads checksum files in the image's folder automatically (`SHA256SUMS`, `*.sha256`, Fedora `CHECKSUM`, …). You can also paste the official value |
| Writing | Asks for administrator authorization **only once**, through the built-in macOS `authopen` tool. Writes directly to `/dev/rdiskN`, shows speed and time remaining, and can be cancelled at any time |
| Read-back verification | Reads the whole image back after writing and compares SHA-256 hashes. This catches faulty or fake-capacity drives |
| Persistence | Adds an ext4 partition in the space after the image, on both MBR and GPT images. Ubuntu / Mint / Pop!_OS and other casper-based systems get the label `writable`. Debian Live / Kali and other live-boot systems get the label `persistence` plus a `persistence.conf` file |
| Get a Live OS | A menu with official download pages for popular Live OSes (desktop, gaming, security, rescue, lightweight). ★ marks those that support persistence |
| WinPE Live USB | Formats the drive as MBR + FAT32 and copies the ISO's files. UEFI loads `EFI/BOOT/bootx64.efi` directly (Secure Boot supported); legacy BIOS loads `bootmgr` through GRUB2. UDF-only ISOs are supported |
| Restore USB | Erases a Live USB and reformats it as a normal exFAT drive in one click |

## How it works

| Step | Approach |
|---|---|
| Why it boots | Nearly all modern Linux Live ISOs are **isohybrid**. The same file is both a CD image and a disk image, complete with an MBR/GPT partition table, BIOS boot code and an EFI system partition. Written to a USB drive byte for byte, it boots in both UEFI and legacy BIOS mode |
| Device access | After `diskutil unmountDisk`, BootMaker opens `/dev/rdiskN` with `/usr/libexec/authopen -stdoutpipe`. Once you authorize, authopen passes the file descriptor back over a UNIX socket. All further I/O happens inside BootMaker |
| Writing | Writes the image in 4 MiB blocks. First it clears the last 1 MiB of the drive, because a stale backup GPT there can confuse some systems |
| Persistence partition table | MBR: adds a type 0x83 partition in an empty slot. GPT: an ISO's backup GPT sits at the end of the image, not the end of the disk. BootMaker rebuilds the backup GPT at the end of the disk, extends the usable range, updates the protective MBR and recomputes the CRC32 checksums |
| Persistence file system | `mke2fs` builds the ext4 file system as a local **sparse file**, and only the regions that contain data are written to the USB drive. Even a 32 GB partition needs only a few hundred MB of writes. The partition table is written last |

## WinPE Live USB

WinPE ISOs are usually CD-only (not isohybrid), so writing them to USB byte for byte won't boot. When BootMaker detects WinPE (`bootmgr` + `boot/BCD` or `EFI/Microsoft/Boot/BCD` in the root, and no `sources/install.wim`), it switches to file-copy mode automatically:

| Step | Approach |
|---|---|
| Detection | Reads ISO9660 / Joliet directly. UDF-only ISOs (Windows `oscdimg -u2`) are mounted read-only and checked |
| Formatting | macOS: `diskutil eraseDisk FAT32 WINPE MBRFormat`. Windows: `diskpart` creates an active FAT32 partition. diskpart can't format FAT32 volumes over 32 GB, so on larger drives only the first 32 GB is used |
| UEFI boot | The firmware loads `EFI/BOOT/bootx64.efi` straight from FAT32 (Microsoft-signed, so Secure Boot works) |
| Legacy BIOS boot | GRUB2 boot code goes into the MBR and core.img into the 1 MiB gap before the partition. The existing partition table is kept; only the active flag is set. At boot, GRUB finds the USB partition by `/winusb.tag` and hands over to the Windows Boot Manager with `ntldr /bootmgr` |
| Copying | Mounts the ISO read-only and copies every file to the USB drive. No single file can exceed FAT32's 4 GB limit |

Boot it like any other Live USB: choose "UEFI: <drive name>" or "USB HDD: <drive name>" in the boot menu. Because WinPE uses file-copy mode, there's no whole-drive read-back verification and no persistence.

## Batocera (retro gaming)

Batocera is a retro game emulation OS that boots straight into its game menu. Official images, `batocera-<board>-<version>-<date>.img.gz` (<https://batocera.org/download>), are complete disk images. BootMaker writes them byte for byte while decompressing, so you don't need to unpack them first.

| Item | Details |
|---|---|
| Detection | A FAT32 partition labeled `BATOCERA` that contains `batocera-boot.conf`. The board comes from `boot/batocera.board`, or from the file name |
| Booting | The PC (x86_64) image boots on legacy BIOS (syslinux) and UEFI (`EFI/BOOT/BOOTX64.EFI`, `BOOTIA32.EFI`). Its FAT partition is typed Basic Data rather than ESP, so BootMaker reads the FAT contents to detect UEFI support |
| Secure Boot | Supported. If MokManager appears on first boot, choose "Enroll key from disk" and pick `ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer` in the drive's root, or turn off Secure Boot in the firmware settings |
| Storage | Games, saves and settings are kept without persistence: the second partition, `SHARE` (ext4), grows to fill the drive on first boot (`autoresize=true`) |
| Adding games | SHARE is ext4, which Mac and Windows can't write to. After booting, copy ROMs and BIOS files over the network to `\\BATOCERA\share`, or import them from another USB drive with Batocera's file manager (F1) |
| Drive size | The uncompressed size of a .gz isn't known, so BootMaker works it out from the GPT (about 11.3 GB for the current x86_64 image). You need a drive of at least 16 GB; a smaller one is rejected before writing |
| Other boards | Images for Raspberry Pi (bcm2711 / bcm2712), handhelds and so on boot only on that device, and BootMaker tells you so. Writing them to an SD card works the same way |

## ReactOS Live USB

Official ReactOS ISOs (<https://reactos.org/download/>) are isohybrid images, so BootMaker writes them in normal byte-for-byte mode. It recognizes them by `freeldr.ini`, `loader/` and `reactos/` in the root.

| Item | Details |
|---|---|
| Boot mode | **Legacy BIOS only.** ReactOS has no UEFI boot loader yet; on UEFI PCs, turn on CSM / Legacy mode in the firmware settings |
| USB 3.0 problem | ReactOS has no USB 3.0 (xHCI) driver. FreeLoader reads the drive fine through the BIOS, but once the kernel takes over it can't find the boot disk and stops with `STOP 0x0000007B` |
| RAM disk mode | ISOs from 0.4.16 on have a `LiveImg_RamDisk` entry that loads the whole system into memory first, so the kernel never needs to touch the USB drive. The option "ReactOS: boot from a RAM disk by default" (on by default) changes `DefaultOS` in `freeldr.ini` on the USB drive to that entry after writing and verifying. The file is patched in place at the same length; any extra characters come out of comment lines. The other entries stay in the boot menu. Needs about 1 GB of RAM or more |
| Older versions | 0.4.15 and earlier have no RAM disk entry and boot only from a USB 2.0 (EHCI) port. Use 0.4.16 or later |

Tested in QEMU: 0.4.15 and 0.4.16 both reach the desktop on EHCI. On xHCI the default entry stops with 0x7B, and the RAM disk entry reaches the desktop. ReactOS doesn't support persistence.

## Install (run from source)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Optional: persistence needs mke2fs (the app also has a one-click install button)
brew install e2fsprogs
```

## Run

```bash
./run.sh
# or
.venv/bin/python main.py [image path]
```

1. Choose or drag in a Live OS image. Not sure which one to use? Click "Get a Live OS…".
2. (Recommended) Click "Check SHA-256" to confirm the download is intact.
3. Insert a USB drive and select it. (**All data on it will be erased.**)
4. Optionally tick "Create a persistence partition" and set its size (0 = all free space).
5. Click "Start" and enter your administrator password once when macOS asks.

## Booting the Live USB

Plug the USB drive into a computer. At power-on, press **F12 / F11 / F8 / Esc / F2** (depending on the maker) to open the boot menu, then pick the drive:

- Newer PCs (UEFI): choose **"UEFI: <drive name>"**. If it won't boot, disable Secure Boot in the BIOS setup and try again. (Mainstream distributions such as Ubuntu, Fedora and Debian support Secure Boot.)
- Older PCs / CSM mode: choose **"USB HDD: <drive name>"**.
- Intel Macs: hold **Option (⌥)** while starting up. Apple Silicon Macs can't boot x86 Live OSes.

### Enabling persistence

| Distribution | How |
|---|---|
| Kali Linux | Choose **Live USB Persistence** in the boot menu |
| Ubuntu / Mint / Pop!_OS, etc. (casper) | In the boot menu, press `e` (GRUB) or `Tab` (isolinux), add `persistent` to the end of the `linux` line, then press F10 to boot |
| Debian Live, etc. (live-boot) | Same as above, but add `persistence` to the end of the kernel parameters |

Fedora Live doesn't support persistence. For Tails, use its built-in Persistent Storage feature.

## Important: permissions

- Writing to a USB drive needs administrator authorization. macOS asks **once** each time you create a drive.
- `Operation not permitted` means macOS privacy protection blocked raw device access. Open System Settings › Privacy & Security › Full Disk Access and allow the app that runs BootMaker: **BootMaker** itself for the packaged app, or Terminal, iTerm, Visual Studio Code, etc. when running from source. Quit that app completely with ⌘Q, reopen it and try again.
- After writing, macOS may say "The disk you inserted was not readable by this computer", because it can't read Linux ISO9660 / ext4 partitions. Click "Eject"; the USB drive is fine.

## Limitations

- The image must be an isohybrid ISO or a disk image. CD/DVD-only ISOs can't be used.
- Persistence needs an uncompressed image with a partition table, on a USB drive with 512-byte sectors. You have to add the boot parameter yourself (see the table above).
- Reading `.zst` images needs Python 3.14+ or the `zstd` command.
- Legacy BIOS boot for WinPE needs `bootmgr` and `boot/BCD` in the ISO's root and a USB drive with 512-byte sectors; otherwise the drive boots in UEFI mode only. No single WinPE file can exceed 4 GB.
- ReactOS boots on legacy BIOS only; USB 3.0 PCs need the RAM disk mode of 0.4.16 or later.

## Windows version

- Lists USB / SD disks with PowerShell `Get-Disk`, automatically leaving out boot and system disks.
- Before writing, `diskpart clean` clears the partition table so Windows dismounts every volume on the drive. BootMaker then writes directly to `\\.\PhysicalDriveN` and locks the drive with `FSCTL_LOCK_VOLUME`. When it's done, it tells Windows to re-read the partition table.
- Must run as administrator. The packaged `BootMaker.exe` shows a UAC prompt automatically. When running from source, use a terminal opened with "Run as administrator" (`python main.py`).
- "Restore USB drive" formats the drive as exFAT with `diskpart`.

## Project layout

```
main.py                  Entry point
bootmaker/splash.py      Splash screen (shown at least 5 s, animated progress bar, real version number)
bootmaker/winpe.py       WinPE file-copy mode (file list, GRUB legacy BIOS boot code)
bootmaker/reactos.py     ReactOS freeldr.ini parsing and default boot entry patch
bootmaker/batocera.py    Batocera image detection (board, Secure Boot, built-in storage)
bootmaker/fat.py         Read-only FAT12/16/32 reader (boot partitions inside disk images)
bootmaker/winplat.py     Windows backend (Get-Disk / diskpart / physical drive locking)
bootmaker/assets/        splash.jpg splash image, grub_boot.img / grub_core.img (GRUB2 images for WinPE legacy BIOS boot)
bootmaker/gui.py         PyQt6 main window
bootmaker/worker.py      Background jobs (analysis / SHA-256 / write / verify / persistence / restore)
bootmaker/image.py       Image analysis: MBR / GPT / ISO9660 / El Torito / decompression streams
bootmaker/rawdisk.py     Raw device access (authopen file descriptor, aligned reads and writes)
bootmaker/persistence.py Persistence partition (MBR / GPT editing, sparse ext4 image writing)
bootmaker/checksum.py    SHA-256 and checksum file parsing
bootmaker/catalog.py     Official download pages for the "Get a Live OS" menu
bootmaker/system.py      Disk listing / unmount / restore (macOS diskutil; Windows calls winplat), permission checks
bootmaker/i18n.py        UI strings (zh_TW / zh_CN / en / ja)
tests/test_core.py       Unit tests that don't need a USB drive
tools/build_e2fsprogs.sh Builds mke2fs (for packaging)
tools/build_bios_boot.sh Rebuilds the GRUB images (needs brew install i686-elf-grub)
tools/build_app.sh       Builds the .app and .dmg
BootMaker.spec           PyInstaller config (macOS .app / Windows single .exe)
.github/workflows/       GitHub Actions build pipeline
```

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The unit tests cover:

- WinPE detection (ISO9660 and UDF-only ISOs) and the legacy BIOS boot code
- ReactOS detection and the in-place freeldr.ini patch
- FAT reading and Batocera detection (including .img.gz)
- Partition table parsing and editing (macOS `hdiutil imageinfo` confirms the edited GPT is valid)
- ISO9660 reading
- Decompression streams
- Checksum file parsing

When `mke2fs` is available, an end-to-end persistence test also runs, including an `e2fsck` check.

## Building and releasing

### GitHub Actions: automatic release on a version tag

[.github/workflows/build.yml](.github/workflows/build.yml):

```bash
# 1. Update __version__ in bootmaker/__init__.py (e.g. 1.0.1) and commit
# 2. Create the version tag and push it
git tag v1.0.1
git push origin v1.0.1
```

Pushing a `v*` tag automatically runs these jobs:

1. **macOS** (Apple Silicon runner): unit tests → builds `mke2fs` from source and runs the persistence end-to-end test → PyInstaller builds `BootMaker.app` and packs it into a DMG → `BOOTMAKER_SELFTEST` self-test
2. **Windows** (x64 runner): unit tests → PyInstaller builds a single `BootMaker.exe` that requests administrator rights → self-test
3. When both succeed, a **GitHub Release** is created with the `.dmg`, the `.exe` and a `.sha256` file for each

Ordinary pushes and PRs only build and upload artifacts (kept for 30 days); they don't create a release. If the tag version differs from `__version__`, the workflow shows a warning and uses the tag.

Optional macOS secrets: `MACOS_CERTIFICATE`, `MACOS_CERTIFICATE_PASSWORD`, `MACOS_SIGNING_IDENTITY`, `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD`. When all of them are set, the app is signed with a Developer ID and notarized. Otherwise it gets an ad-hoc signature.

### Building locally

```bash
.venv/bin/pip install -r requirements-build.txt
# macOS
PYTHON=.venv/bin/python tools/build_app.sh                    # without bundled mke2fs
PYTHON=.venv/bin/python BUILD_E2FSPROGS=1 tools/build_app.sh  # bundles mke2fs (built from source)
BOOTMAKER_SELFTEST=1 dist/BootMaker.app/Contents/MacOS/BootMaker   # self-test
# Windows
python -m PyInstaller --noconfirm --clean BootMaker.spec      # produces dist\BootMaker.exe
```

If Gatekeeper blocks a downloaded unsigned app, run `xattr -dr com.apple.quarantine /Applications/BootMaker.app`. If Windows SmartScreen blocks the .exe, click "More info → Run anyway".

## Adding a language / editing translations

All UI text lives in `STRINGS` in [bootmaker/i18n.py](bootmaker/i18n.py). Each entry lists Traditional Chinese, Simplified Chinese, English and Japanese, in that order.

## License notes

`bootmaker/assets/grub_*.img` are built from unmodified GNU GRUB 2.12 (GPLv3). Source code: <https://www.gnu.org/software/grub/>

The packaged app bundles an executable built from unmodified e2fsprogs (`mke2fs`, GPLv2). Source code: <https://e2fsprogs.sourceforge.net/>
