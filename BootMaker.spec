# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 設定
#   macOS:   dist/BootMaker.app (Apple Silicon arm64)  — tools/build_app.sh
#   Windows: dist/BootMaker.exe (x64，單一執行檔，啟動時要求系統管理員權限)
#            python -m PyInstaller --noconfirm --clean BootMaker.spec
#   CI:      .github/workflows/build.yml
import os
import re
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"

ROOT = Path(SPECPATH)
VERSION = os.environ.get("APP_VERSION") or re.search(
    r'__version__ = "([^"]+)"', (ROOT / "bootmaker" / "__init__.py").read_text()).group(1)

datas = [(str(ROOT / "bootmaker" / "assets"), "bootmaker/assets")]

# CI 會先編譯 mke2fs 放到 build/vendor/，打包進 App 後建立 Persistence 不需要 Homebrew
binaries = []
mke2fs = ROOT / "build" / "vendor" / ("mke2fs.exe" if IS_WIN else "mke2fs")
if mke2fs.is_file():
    binaries.append((str(mke2fs), "bin"))

icon = ROOT / "bootmaker" / "assets" / ("icon.ico" if IS_WIN else "icon.icns")
codesign_identity = os.environ.get("CODESIGN_IDENTITY") or None
entitlements = ROOT / "tools" / "entitlements.plist"

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    excludes=["tkinter", "unittest", "pydoc", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtWebEngineCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)

if IS_WIN:
    # 單一 .exe；寫入實體磁碟需要系統管理員權限，所以在 manifest 要求 UAC 提權
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="BootMaker",
        console=False,
        uac_admin=True,
        icon=str(icon) if icon.is_file() else None,
        upx=False,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="BootMaker",
        console=False,
        target_arch="arm64",
        codesign_identity=codesign_identity,
        entitlements_file=str(entitlements) if codesign_identity else None,
    )

    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="BootMaker")

    app = BUNDLE(
        coll,
        name="BootMaker.app",
        icon=str(icon) if icon.is_file() else None,
        bundle_identifier="com.siomue.bootmaker",
        version=VERSION,
        info_plist={
            "CFBundleName": "BootMaker",
            "CFBundleDisplayName": "BootMaker",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "CFBundleDevelopmentRegion": "en",
            "CFBundleLocalizations": ["zh_TW", "zh_CN", "en", "ja"],
            "LSMinimumSystemVersion": "12.0",
            "LSArchitecturePriority": ["arm64"],
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "© BootMaker — https://siomue.com/#/",
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Disk Image",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "CFBundleTypeExtensions": ["iso", "img"],
            }],
        },
    )
