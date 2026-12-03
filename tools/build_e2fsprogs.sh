#!/bin/bash
# 從原始碼編譯 mke2fs (e2fsprogs 內部函式庫靜態連結，只依賴 macOS 系統函式庫)
# 打包進 App 後，使用者建立 Persistence 不需要安裝 Homebrew。
#   用法: tools/build_e2fsprogs.sh [版本]      輸出: build/vendor/mke2fs
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="${1:-1.47.1}"
ROOT="$PWD"
WORK="$ROOT/build/e2fsprogs"
mkdir -p "$WORK" "$ROOT/build/vendor"
cd "$WORK"
TARBALL="e2fsprogs-${VERSION}.tar.gz"
if [ ! -f "$TARBALL" ]; then
  curl -fL --retry 3 -o "$TARBALL" \
    "https://mirrors.edge.kernel.org/pub/linux/kernel/people/tytso/e2fsprogs/v${VERSION}/${TARBALL}"
fi
rm -rf "e2fsprogs-${VERSION}"
tar xzf "$TARBALL"
cd "e2fsprogs-${VERSION}"
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-12.0}"
./configure --disable-nls --disable-fuse2fs --disable-e2initrd-helper --disable-defrag \
  --enable-libuuid --enable-libblkid --without-libarchive >/dev/null
make -j"$(sysctl -n hw.ncpu)" libs >/dev/null
make -C misc mke2fs >/dev/null
install -m 755 misc/mke2fs "$ROOT/build/vendor/mke2fs"
otool -L "$ROOT/build/vendor/mke2fs"
"$ROOT/build/vendor/mke2fs" -V 2>&1 | head -1
