# BootMaker

**繁體中文** | [English](README.en.md) | [日本語](README.ja.md)

**Live OS 開機 USB 製作平台** — 在 Mac (或 Windows) 上把 Linux 等 Live OS 映像寫入 USB 隨身碟，插到任何電腦就能直接開機執行，不必安裝到硬碟。

Python + PyQt6 圖形介面，支援 **UEFI** 與 **傳統 BIOS** 開機、寫入後讀回驗證，並可建立 **Persistence 保存分割區**，讓 Live OS 的設定、安裝的軟體與檔案在重新開機後保留。

介面語言：繁體中文、简体中文、English、日本語 (預設跟隨系統語言，可在視窗右上角切換並自動記住)。

官方網站：<https://siomue.com/#/>

也支援 **WinPE Live USB** (Windows ADK 產生的 WinPE、Hiren's BootCD PE 等)，可直接開機執行 Windows 維護與救援工具。

以及 **ReactOS** (開源的 Windows 相容作業系統) Live USB，還有可以玩復古電玩的 **Batocera**。

> 要製作 **Windows 安裝 USB** 請使用姊妹專案 winUSBCreator；BootMaker 偵測到 Windows 安裝 ISO 時會提示改用它。

## 下載

從 [Releases](../../releases) 下載：

| 平台 | 檔案 |
|---|---|
| macOS (Apple Silicon) | `BootMaker-<版本>-macOS-arm64.dmg`，把 BootMaker 拖曳到「應用程式」資料夾 |
| Windows 10 / 11 (x64) | `BootMaker-<版本>-Windows-x64.exe`，直接執行 (會要求系統管理員權限) |

> Windows 版目前不支援建立 Persistence (需要 mke2fs)，其他功能相同。

## 功能

| 功能 | 說明 |
|---|---|
| 支援格式 | WinPE ISO (自動改用複製檔案模式)、`.iso` (isohybrid)、`.img` / `.raw` 磁碟映像，以及壓縮檔 `.img.gz` / `.xz` / `.bz2` / `.zst` / `.zip` (邊解壓邊寫入) |
| 映像分析 | 以純 Python 讀取 MBR / GPT / ISO9660 / El Torito，顯示發行版名稱、BIOS / UEFI 開機能力、EFI 架構、是否支援 Persistence；不需要掛載 |
| 防呆 | 無法開機的純光碟 ISO (非 isohybrid、也不是 WinPE) 與 Windows 安裝 ISO 會直接擋下，避免做出無法開機的 USB；系統磁碟與內接磁碟不會出現在清單中 |
| SHA-256 檢查 | 自動讀取同資料夾的 `SHA256SUMS`、`*.sha256`、Fedora `CHECKSUM` 等校驗檔，或貼上官方公布的值比對 |
| 寫入 | 透過 macOS 內建 `authopen` 只要求**一次**管理員授權，直接寫入 `/dev/rdiskN`，顯示速度與剩餘時間，可隨時取消 |
| 讀回驗證 | 寫入後讀回整個映像並比對 SHA-256，可抓出故障或假容量的隨身碟 |
| Persistence | 在映像後方的空間新增 ext4 分割區 (MBR 與 GPT 映像皆可)：Ubuntu / Mint / Pop!_OS 等 casper 系用標籤 `writable`，Debian Live / Kali 等 live-boot 系用標籤 `persistence` 並寫入 `persistence.conf` |
| 取得 Live OS | 選單內整理常見 Live OS (桌面、遊戲、資安、救援、輕量) 的官方下載頁面，★ 表示可建立 Persistence |
| WinPE Live USB | 格式化成 MBR + FAT32 並複製 ISO 內的檔案；UEFI 直接載入 `EFI/BOOT/bootx64.efi` (支援安全開機)，傳統 BIOS 由 GRUB2 載入 `bootmgr`。支援只有 UDF 檔案系統的 ISO |
| 還原 USB | 用完後一鍵把 Live USB 清除並格式化回一般 exFAT 隨身碟 |

## 原理

| 步驟 | 做法 |
|---|---|
| 開機原理 | 現代 Linux Live ISO 幾乎都是 **isohybrid**：同一個檔案同時是光碟映像，也是含 MBR/GPT 分割表、BIOS 開機碼與 EFI 系統分割區的磁碟映像。把它逐位元組寫入 USB，就能同時以 UEFI 與傳統 BIOS 開機 |
| 取得裝置權限 | `diskutil unmountDisk` 卸載後，以 `/usr/libexec/authopen -stdoutpipe` 開啟 `/dev/rdiskN`，授權後 fd 透過 UNIX socket 傳回本程式，之後所有 I/O 都在本程式內完成 |
| 寫入 | 4 MiB 區塊依序寫入；先清除 USB 最後 1 MiB (舊的備份 GPT 會讓部分系統誤判) |
| Persistence 分割表 | MBR：在空白項目加入 0x83 分割區。GPT：ISO 的備份 GPT 位於映像結尾而不是磁碟結尾，因此會重建備份 GPT 到磁碟最後、延伸可用範圍、更新保護性 MBR 並重新計算 CRC32 |
| Persistence 檔案系統 | 用 `mke2fs` 在本機建立 ext4 **稀疏檔**，再只把有資料的區段寫到 USB (32 GB 的分割區也只需寫入數百 MB)；分割表最後才寫入 |

## WinPE Live USB

WinPE ISO 通常只能燒成光碟 (不是 isohybrid)，逐位元組寫入 USB 無法開機，所以 BootMaker 偵測到 WinPE (根目錄有 `bootmgr` + `boot/BCD` 或 `EFI/Microsoft/Boot/BCD`，且沒有 `sources/install.wim`) 時會自動改用「複製檔案」模式：

| 步驟 | 做法 |
|---|---|
| 偵測 | ISO9660 / Joliet 直接讀取；只有 UDF 檔案系統的 ISO (Windows `oscdimg -u2`) 會先唯讀掛載再檢查 |
| 格式化 | macOS：`diskutil eraseDisk FAT32 WINPE MBRFormat`；Windows：`diskpart` 建立作用中的 FAT32 分割區 (diskpart 的 FAT32 上限為 32 GB，較大的 USB 只會使用前 32 GB) |
| UEFI 開機 | 韌體直接從 FAT32 載入 `EFI/BOOT/bootx64.efi` (微軟簽章，支援安全開機) |
| 傳統 BIOS 開機 | MBR 寫入 GRUB2 開機碼、core.img 放在分割區前的 1 MiB 空隙 (保留原本的分割表，只設定作用中旗標)；開機後 GRUB 以 `/winusb.tag` 找到 USB，再用 `ntldr /bootmgr` 交給 Windows 開機管理員 |
| 複製 | 唯讀掛載 ISO 後逐檔複製到 USB (單一檔案不能超過 FAT32 的 4 GB 上限) |

開機方式與一般 Live USB 相同，開機選單選「UEFI: <USB 名稱>」或「USB HDD: <USB 名稱>」。WinPE 為複製檔案模式，不進行整碟讀回驗證，也不支援 Persistence。

## Batocera (復古電玩)

Batocera 是開機就能玩的復古電玩模擬器系統。官方映像 `batocera-<板子>-<版本>-<日期>.img.gz` (<https://batocera.org/download>) 是完整的磁碟映像，BootMaker 會邊解壓縮邊逐位元組寫入，不用先解壓縮。

| 項目 | 說明 |
|---|---|
| 辨識 | FAT32 分割區標籤為 `BATOCERA` 且有 `batocera-boot.conf`；從 `boot/batocera.board` 或檔名判斷是哪種板子的映像 |
| 開機 | PC 版 (x86_64) 支援傳統 BIOS (syslinux) 與 UEFI (`EFI/BOOT/BOOTX64.EFI`、`BOOTIA32.EFI`)。它的 FAT 分割區類型是 Basic Data 而不是 ESP，所以 BootMaker 會直接讀取 FAT 內容來判斷 UEFI 支援 |
| 安全開機 | 支援。第一次開機若出現 MokManager，選「Enroll key from disk」並登錄 USB 根目錄的 `ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer`，或在 BIOS 關閉安全開機 |
| 保存空間 | 本身就會保存遊戲、存檔與設定，不需要 Persistence：第二個分割區 `SHARE` (ext4) 會在第一次開機時自動擴大到整支 USB (`autoresize=true`) |
| 加入遊戲 | SHARE 是 ext4，Mac / Windows 無法直接寫入。開機後從網路芳鄰 `\\BATOCERA\share` 複製 ROM 與 BIOS，或在 Batocera 內用檔案管理員 (F1) 從另一支 USB 匯入 |
| USB 容量 | 壓縮檔不知道解壓縮後的大小，BootMaker 會依 GPT 分割表推算 (目前 x86_64 版約 11.3 GB)，所以至少需要 16 GB 的隨身碟，容量不足會先擋下 |
| 其他板子 | 樹莓派 (bcm2711 / bcm2712)、掌機等映像只能在該裝置上開機，BootMaker 會提示；寫入 SD 卡的方式相同 |

## ReactOS Live USB

官方 ReactOS ISO (<https://reactos.org/download/>) 是 isohybrid 映像，BootMaker 以一般的逐位元組模式寫入，並會自動辨識 (根目錄有 `freeldr.ini`、`loader/`、`reactos/`)。

| 項目 | 說明 |
|---|---|
| 開機模式 | **只支援傳統 BIOS**。ReactOS 目前沒有 UEFI 開機程式，UEFI 電腦請在 BIOS 設定開啟 CSM / Legacy 模式 |
| USB 3.0 問題 | ReactOS 沒有 USB 3.0 (xHCI) 驅動。FreeLoader 用 BIOS 讀取 USB 沒問題，但核心接手後找不到開機磁碟，出現藍屏 `STOP 0x0000007B` |
| RAM 磁碟模式 | 0.4.16 起的 ISO 有 `LiveImg_RamDisk` 開機項目，會先把整個系統讀進記憶體，核心不再需要存取 USB。選項「ReactOS：預設以 RAM 磁碟啟動」(預設勾選) 會在寫入並驗證後，把 USB 上 `freeldr.ini` 的 `DefaultOS` 改成該項目 (原地修改、檔案長度不變，多出的字元從註解行扣除)；開機選單仍可選其他項目。需要約 1 GB 以上記憶體 |
| 舊版本 | 0.4.15 以前沒有 RAM 磁碟項目，只能插在 USB 2.0 (EHCI) 埠開機，建議改用 0.4.16 以上 |

以 QEMU 實測：0.4.15 / 0.4.16 在 EHCI 都能開到桌面；在 xHCI 上，預設項目會藍屏 0x7B，改成 RAM 磁碟項目後可正常開到桌面。ReactOS 不支援 Persistence。

## 安裝 (從原始碼執行)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 選用：建立 Persistence 需要 mke2fs (程式內也有一鍵安裝按鈕)
brew install e2fsprogs
```

## 執行

```bash
./run.sh
# 或
.venv/bin/python main.py [映像檔路徑]
```

1. 選擇或拖曳 Live OS 映像檔 (不知道要用哪個？按「取得 Live OS…」)
2. (建議) 按「檢查 SHA-256」確認下載完整
3. 插入 USB 隨身碟並選擇它 (**內容會被全部清除**)
4. 視需要勾選「建立 Persistence 保存分割區」並設定大小 (0 = 全部剩餘空間)
5. 按「開始製作」，在 macOS 的授權視窗輸入一次管理員密碼

## 使用 Live USB 開機

把 USB 插到電腦，開機時按 **F12 / F11 / F8 / Esc / F2** (依廠牌而定) 開啟開機選單，選擇這支 USB：

- 新電腦 (UEFI)：選 **「UEFI: <USB 名稱>」**；若無法開機，到 BIOS 關閉「安全開機 (Secure Boot)」再試 (Ubuntu、Fedora、Debian 等主流發行版支援安全開機)
- 舊電腦 / CSM 模式：選 **「USB HDD: <USB 名稱>」**
- Intel Mac：開機時按住 **Option (⌥)** 鍵 (Apple Silicon Mac 無法開機 x86 Live OS)

### 啟用 Persistence

| 發行版 | 做法 |
|---|---|
| Kali Linux | 開機選單選 **Live USB Persistence** |
| Ubuntu / Mint / Pop!_OS 等 (casper) | 開機選單按 `e` (GRUB) 或 `Tab` (isolinux)，在 `linux` 那一行最後加上 `persistent`，按 F10 開機 |
| Debian Live 等 (live-boot) | 同上，在核心參數最後加上 `persistence` |

Fedora Live 不支援 Persistence；Tails 請用它內建的 Persistent Storage 功能。

## 重要：權限

- 寫入 USB 需要管理員授權，每次製作會跳出**一次** macOS 授權視窗。
- 若出現 `Operation not permitted`，表示 macOS 的隱私權限阻擋了原始裝置存取：到「系統設定 › 隱私權與安全性 › 完整磁碟取用權限」允許執行本程式的 App (打包版是 **BootMaker** 本身；從原始碼執行則是終端機、iTerm 或 Visual Studio Code 等)，用 ⌘Q 完全結束後重新開啟再試。
- 寫入完成後，macOS 可能會跳出「無法讀取此磁碟」的提示 (Linux 的 ISO9660 / ext4 分割區)，請直接按「退出」即可，USB 本身沒有問題。

## 限制

- 映像必須是 isohybrid ISO 或磁碟映像；只能燒錄光碟的 ISO 無法使用。
- Persistence 需要未壓縮、具分割表的映像，以及 512 bytes 磁區的 USB；開機參數需手動加入 (見上表)。
- 讀取 `.zst` 需要 Python 3.14 以上或安裝 `zstd` 指令。
- WinPE 的傳統 BIOS 開機需要根目錄有 `bootmgr` 與 `boot/BCD`，且 USB 為 512 bytes 磁區；否則只能用 UEFI 開機。WinPE 內單一檔案不能超過 4 GB。
- ReactOS 只能用傳統 BIOS 開機；USB 3.0 電腦需要 0.4.16 以上的 RAM 磁碟模式。

## Windows 版說明

- 以 PowerShell `Get-Disk` 列出 USB / SD 磁碟 (自動排除開機與系統磁碟)。
- 寫入前用 `diskpart clean` 清除分割表讓 Windows 卸載所有磁碟區，再以 `\\.\PhysicalDriveN` 直接寫入，並用 `FSCTL_LOCK_VOLUME` 鎖定；完成後通知 Windows 重新讀取分割表。
- 必須以系統管理員身分執行：打包的 `BootMaker.exe` 會自動跳出 UAC；從原始碼執行請使用「以系統管理員身分執行」的終端機 (`python main.py`)。
- 「還原 USB 隨身碟」使用 `diskpart` 格式化成 exFAT。

## 專案結構

```
main.py                  進入點
bootmaker/splash.py      啟動畫面 (至少 5 秒，進度條動畫、顯示實際版本號)
bootmaker/winpe.py       WinPE 複製檔案模式 (檔案清單、GRUB 傳統 BIOS 開機碼)
bootmaker/reactos.py     ReactOS freeldr.ini 解析與預設開機項目修改
bootmaker/batocera.py    Batocera 映像辨識 (板子、安全開機、內建保存空間)
bootmaker/fat.py         唯讀 FAT12/16/32 讀取器 (讀取磁碟映像內的開機分割區)
bootmaker/winplat.py     Windows 平台實作 (Get-Disk / diskpart / 鎖定實體磁碟)
bootmaker/assets/        splash.jpg 啟動畫面圖片、grub_boot.img / grub_core.img (WinPE 傳統 BIOS 開機用 GRUB2 映像)
bootmaker/gui.py         PyQt6 主視窗
bootmaker/worker.py      背景工作 (分析 / SHA-256 / 寫入 / 驗證 / Persistence / 還原)
bootmaker/image.py       映像分析：MBR / GPT / ISO9660 / El Torito / 解壓縮串流
bootmaker/rawdisk.py     原始裝置存取 (authopen 取得 fd、對齊的讀寫)
bootmaker/persistence.py Persistence 分割區 (MBR / GPT 編輯、ext4 稀疏映像寫入)
bootmaker/checksum.py    SHA-256 與校驗檔解析
bootmaker/catalog.py     「取得 Live OS」選單的官方下載頁面
bootmaker/system.py      磁碟列表 / 卸載 / 還原 (macOS diskutil、Windows 轉呼叫 winplat)、權限檢查
bootmaker/i18n.py        多國語系字串 (zh_TW / zh_CN / en / ja)
tests/test_core.py       不需要 USB 的單元測試
tools/build_e2fsprogs.sh 編譯 mke2fs (打包用)
tools/build_bios_boot.sh 重新建置 GRUB 映像 (需 brew install i686-elf-grub)
tools/build_app.sh       打包 .app 與 .dmg
BootMaker.spec           PyInstaller 設定 (macOS .app / Windows 單一 .exe)
.github/workflows/       GitHub Actions 編譯流程
```

## 測試

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

單元測試涵蓋 WinPE 偵測 (ISO9660 與只有 UDF 的 ISO) 與傳統 BIOS 開機碼、ReactOS 偵測與 freeldr.ini 原地修改、FAT 讀取與 Batocera 辨識 (含 .img.gz)、分割表解析與修改 (並以 macOS `hdiutil imageinfo` 確認修改後的 GPT 有效)、ISO9660 讀取、解壓縮串流、校驗檔解析；有 `mke2fs` 時會另外執行 Persistence 端對端測試 (含 `e2fsck` 檢查)。

## 編譯與發佈

### GitHub Actions：打上版號自動發佈

[.github/workflows/build.yml](.github/workflows/build.yml)：

```bash
# 1. 修改 bootmaker/__init__.py 的 __version__ (例如 1.0.1) 並 commit
# 2. 打上版號標籤並推送
git tag v1.0.1
git push origin v1.0.1
```

推送 `v*` 標籤後會自動：

1. **macOS** (Apple Silicon runner)：執行單元測試 → 從原始碼編譯 `mke2fs` 並跑 Persistence 端對端測試 → PyInstaller 產生 `BootMaker.app` 並包成 DMG → `BOOTMAKER_SELFTEST` 自我測試
2. **Windows** (x64 runner)：執行單元測試 → PyInstaller 產生單一 `BootMaker.exe` (要求系統管理員權限) → 自我測試
3. 兩者都成功後建立 **GitHub Release**，附上 `.dmg`、`.exe` 與各自的 `.sha256`

一般 push / PR 只會編譯並上傳 Artifact (保留 30 天)，不會建立 Release。標籤版本與 `__version__` 不一致時會出現警告，以標籤為準。

macOS 選用 Secrets (全部設定後才會以 Developer ID 簽章並公證，否則為 ad-hoc 簽章)：`MACOS_CERTIFICATE`、`MACOS_CERTIFICATE_PASSWORD`、`MACOS_SIGNING_IDENTITY`、`APPLE_ID`、`APPLE_TEAM_ID`、`APPLE_APP_PASSWORD`。

### 本機編譯

```bash
.venv/bin/pip install -r requirements-build.txt
# macOS
PYTHON=.venv/bin/python tools/build_app.sh                    # 不內附 mke2fs
PYTHON=.venv/bin/python BUILD_E2FSPROGS=1 tools/build_app.sh  # 內附 mke2fs (從原始碼編譯)
BOOTMAKER_SELFTEST=1 dist/BootMaker.app/Contents/MacOS/BootMaker   # 自我測試
# Windows
python -m PyInstaller --noconfirm --clean BootMaker.spec      # 產生 dist\BootMaker.exe
```

未簽章的 App 下載後若被 Gatekeeper 阻擋，請執行 `xattr -dr com.apple.quarantine /Applications/BootMaker.app`；Windows SmartScreen 請按「其他資訊 → 仍要執行」。

## 新增語言 / 修改翻譯

所有介面文字都在 [bootmaker/i18n.py](bootmaker/i18n.py) 的 `STRINGS`，每個項目依序為 繁體中文、简体中文、English、日本語。

## 授權說明

`bootmaker/assets/grub_*.img` 是由未修改的 GNU GRUB 2.12 (GPLv3) 建置而成，原始碼：<https://www.gnu.org/software/grub/>

打包的 App 內附由未修改的 e2fsprogs (`mke2fs`，GPLv2) 編譯的執行檔，原始碼：<https://e2fsprogs.sourceforge.net/>
