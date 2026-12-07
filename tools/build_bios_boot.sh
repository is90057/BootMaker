#!/bin/bash
# 產生 WinPE 傳統 BIOS 開機用的 GRUB2 映像 (搜尋 /winusb.tag，須與 bootmaker/winpe.py 的 TAG_FILE 一致) (開發者用；一般使用者不需要執行)
#   需要: brew install i686-elf-grub
#   輸出: bootmaker/assets/grub_boot.img  (MBR 開機碼, 512 bytes)
#         bootmaker/assets/grub_core.img  (寫在 MBR 之後的磁區)
set -euo pipefail
cd "$(dirname "$0")/.."
MKIMAGE=$(command -v i686-elf-grub-mkimage || true)
[ -n "$MKIMAGE" ] || { echo "請先 brew install i686-elf-grub"; exit 1; }
MODDIR="$(brew --prefix i686-elf-grub)/lib/i686-elf/grub/i386-pc"
TMP=$(mktemp -d)
cat > "$TMP/embed.cfg" <<'CFG'
echo "BootMaker: GRUB loaded, searching USB ..."
search --no-floppy --file --set=root /winusb.tag
echo "BootMaker: boot device = $root, loading BOOTMGR ..."
ntldr /bootmgr
boot
echo "BootMaker: Failed to load BOOTMGR"
sleep 600
CFG
"$MKIMAGE" -d "$MODDIR" -O i386-pc -C xz -p /boot/grub -c "$TMP/embed.cfg" \
  -o bootmaker/assets/grub_core.img \
  biosdisk part_msdos fat search search_fs_file ntldr boot echo sleep
install -m 644 "$MODDIR/boot.img" bootmaker/assets/grub_boot.img
rm -rf "$TMP"
ls -l bootmaker/assets
