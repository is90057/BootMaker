"""常見 Live OS 與官方下載頁面 (只開啟官方網站，不在程式內下載)。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LiveOS:
    name: str
    url: str
    category: str  # desktop / security / rescue / lightweight
    persistence: bool = False  # BootMaker 可為它建立 Persistence 分割區


CATALOG: list[LiveOS] = [
    LiveOS("Ubuntu Desktop", "https://ubuntu.com/download/desktop", "desktop", True),
    LiveOS("Kubuntu", "https://kubuntu.org/getkubuntu/", "desktop", True),
    LiveOS("Xubuntu", "https://xubuntu.org/download/", "desktop", True),
    LiveOS("Linux Mint", "https://linuxmint.com/download.php", "desktop", True),
    LiveOS("Pop!_OS", "https://system76.com/pop/download/", "desktop", True),
    LiveOS("Zorin OS", "https://zorin.com/os/download/", "desktop", True),
    LiveOS("elementary OS", "https://elementary.io/", "desktop", True),
    LiveOS("Debian Live", "https://www.debian.org/CD/live/", "desktop", True),
    LiveOS("Fedora Workstation", "https://fedoraproject.org/workstation/download", "desktop"),
    LiveOS("openSUSE Tumbleweed", "https://get.opensuse.org/tumbleweed/", "desktop"),
    LiveOS("Manjaro", "https://manjaro.org/products/download/x86", "desktop"),
    LiveOS("ReactOS (Windows 相容)", "https://reactos.org/download/", "desktop"),
    LiveOS("Batocera (復古電玩)", "https://batocera.org/download", "gaming"),
    LiveOS("Kali Linux Live", "https://www.kali.org/get-kali/#kali-live", "security", True),
    LiveOS("Tails", "https://tails.net/install/", "security"),
    LiveOS("SystemRescue", "https://www.system-rescue.org/Download/", "rescue"),
    LiveOS("GParted Live", "https://gparted.org/download.php", "rescue", True),
    LiveOS("Clonezilla Live", "https://clonezilla.org/downloads.php", "rescue", True),
    LiveOS("Rescuezilla", "https://rescuezilla.com/download", "rescue", True),
    LiveOS("Tiny Core Linux", "http://tinycorelinux.net/downloads.html", "lightweight"),
    LiveOS("Puppy Linux", "https://puppylinux-woof-ce.github.io/", "lightweight"),
    LiveOS("Arch Linux", "https://archlinux.org/download/", "lightweight"),
    LiveOS("Hiren's BootCD PE", "https://www.hirensbootcd.org/download/", "winpe"),
    LiveOS("Windows PE (Windows ADK)",
           "https://learn.microsoft.com/windows-hardware/manufacture/desktop/winpe-intro", "winpe"),
]

CATEGORIES = ("desktop", "gaming", "security", "rescue", "lightweight", "winpe")
