#!/bin/bash
# 打包 dist/BootMaker.app 與 dist/BootMaker-<版本>-macOS-arm64.dmg
#   環境變數 (選用):
#     APP_VERSION        版本號 (預設讀 bootmaker/__init__.py)
#     CODESIGN_IDENTITY  Developer ID 簽章身分 (未設定則 ad-hoc 簽章)
#     BUILD_E2FSPROGS=1  先編譯並內附 mke2fs (Persistence 用)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
VERSION="${APP_VERSION:-$($PY -c 'import re;print(re.search(r"__version__ = \"([^\"]+)\"", open("bootmaker/__init__.py").read()).group(1))')}"
export APP_VERSION="$VERSION"

[ "${BUILD_E2FSPROGS:-0}" = "1" ] && tools/build_e2fsprogs.sh

rm -rf build/BootMaker dist
$PY -m PyInstaller --noconfirm --clean BootMaker.spec

APP="dist/BootMaker.app"
[ -z "${CODESIGN_IDENTITY:-}" ] && codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

DMG="dist/BootMaker-${VERSION}-macOS-arm64.dmg"
STAGE="build/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "BootMaker ${VERSION}" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$DMG"
[ -n "${CODESIGN_IDENTITY:-}" ] && codesign --force --sign "$CODESIGN_IDENTITY" --timestamp "$DMG"
echo "DMG: $DMG"
