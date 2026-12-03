#!/usr/bin/env python3
"""BootMaker：Live OS 開機 USB 製作工具 (macOS / Windows)。"""

import sys

if sys.platform not in ("darwin", "win32"):
    sys.exit("BootMaker supports macOS and Windows only.")

from bootmaker.gui import main

if __name__ == "__main__":
    sys.exit(main())
