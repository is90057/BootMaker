"""多國語系：繁體中文 / 简体中文 / English / 日本語。

用法：tr("key", name=value)。語言預設跟隨系統，可在介面切換並記住。
"""

from __future__ import annotations

import locale

# 顯示順序
LANGUAGES: dict[str, str] = {
    "zh_TW": "繁體中文",
    "zh_CN": "简体中文",
    "en": "English",
    "ja": "日本語",
}
_ORDER = ("zh_TW", "zh_CN", "en", "ja")
_current = "en"

WEBSITE = "https://siomue.com/#/"


def _t(zh_tw: str, zh_cn: str, en: str, ja: str) -> dict[str, str]:
    return dict(zip(_ORDER, (zh_tw, zh_cn, en, ja)))


STRINGS: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------ 一般
    "app_title": _t("BootMaker — Live OS 開機 USB 製作平台", "BootMaker — Live OS 启动 U 盘制作平台",
                    "BootMaker — Live OS USB Creator", "BootMaker — Live OS USB 作成ツール"),
    "language": _t("語言", "语言", "Language", "言語"),
    "website": _t("官方網站", "官方网站", "Website", "公式サイト"),
    "menu_help": _t("說明", "帮助", "Help", "ヘルプ"),
    "menu_about": _t("關於 BootMaker", "关于 BootMaker", "About BootMaker", "BootMaker について"),
    "menu_website": _t("前往官方網站", "访问官方网站", "Visit Website", "公式サイトを開く"),
    "menu_live": _t("取得 Live OS", "获取 Live OS", "Get a Live OS", "Live OS を入手"),
    "about_body": _t(
        "<h3>BootMaker {version}</h3><p>在 Mac 上把 Linux 等 Live OS 映像寫入 USB 隨身碟，"
        "插到任何電腦即可直接開機執行，支援 UEFI / 傳統 BIOS、寫入驗證與 Persistence 保存分割區。</p>"
        "<p>官方網站：<a href='{url}'>{url}</a></p>",
        "<h3>BootMaker {version}</h3><p>在 Mac 上把 Linux 等 Live OS 镜像写入 U 盘，"
        "插到任何电脑即可直接启动运行，支持 UEFI / 传统 BIOS、写入校验与 Persistence 持久化分区。</p>"
        "<p>官方网站：<a href='{url}'>{url}</a></p>",
        "<h3>BootMaker {version}</h3><p>Write Linux and other Live OS images to USB drives on your Mac "
        "and boot them on any PC. Supports UEFI / legacy BIOS, write verification and persistence "
        "partitions.</p><p>Website: <a href='{url}'>{url}</a></p>",
        "<h3>BootMaker {version}</h3><p>Mac で Linux などの Live OS イメージを USB メモリに書き込み、"
        "どの PC でも直接起動できます。UEFI / レガシー BIOS、書き込み検証、Persistence 領域に対応。</p>"
        "<p>公式サイト：<a href='{url}'>{url}</a></p>"),
    "ready": _t("就緒", "就绪", "Ready", "準備完了"),
    "cancel": _t("取消", "取消", "Cancel", "キャンセル"),
    "cancelled": _t("已取消", "已取消", "Cancelled", "キャンセルしました"),
    "done": _t("完成", "完成", "Done", "完了"),
    "done_ok": _t("完成 ✅", "完成 ✅", "Done ✅", "完了 ✅"),
    "failed": _t("失敗", "失败", "Failed", "失敗"),
    "failed_or_cancelled": _t("失敗 / 已取消", "失败 / 已取消", "Failed / cancelled", "失敗 / キャンセル"),
    "not_completed": _t("未完成", "未完成", "Not completed", "未完了"),
    "cancelling": _t("正在取消…", "正在取消…", "Cancelling…", "キャンセル中…"),
    "unknown": _t("未知", "未知", "unknown", "不明"),

    # ------------------------------------------------------------ Live OS 目錄
    "get_live": _t("取得 Live OS…", "获取 Live OS…", "Get a Live OS…", "Live OS を入手…"),
    "get_live_tip": _t("開啟常見 Live OS 的官方下載頁面", "打开常见 Live OS 的官方下载页面",
                       "Open the official download page of a popular Live OS",
                       "主要な Live OS の公式ダウンロードページを開きます"),
    "cat_desktop": _t("桌面系統", "桌面系统", "Desktop", "デスクトップ"),
    "cat_security": _t("隱私 / 資安", "隐私 / 安全", "Privacy / Security", "プライバシー / セキュリティ"),
    "cat_rescue": _t("救援 / 備份 / 分割", "救援 / 备份 / 分区", "Rescue / Backup / Partitioning",
                     "レスキュー / バックアップ / パーティション"),
    "cat_lightweight": _t("輕量 / 進階", "轻量 / 进阶", "Lightweight / Advanced", "軽量 / 上級者向け"),
    "cat_note": _t("★ = 可建立 Persistence 保存分割區", "★ = 可创建 Persistence 持久化分区",
                   "★ = supports a persistence partition", "★ = Persistence 領域を作成可能"),

    # ------------------------------------------------------------ 映像檔
    "grp_img": _t("1. 選擇 Live OS 映像檔 (ISO / IMG，可直接拖曳進視窗)",
                  "1. 选择 Live OS 镜像文件 (ISO / IMG，可直接拖入窗口)",
                  "1. Select a Live OS image (ISO / IMG, or drag it into the window)",
                  "1. Live OS イメージを選択（ISO / IMG、ウィンドウへのドラッグ＆ドロップも可）"),
    "img_placeholder": _t("尚未選擇映像檔…", "尚未选择镜像文件…", "No image selected…",
                          "イメージが選択されていません…"),
    "browse": _t("瀏覽…", "浏览…", "Browse…", "参照…"),
    "choose_img_title": _t("選擇 Live OS 映像檔", "选择 Live OS 镜像文件", "Choose a Live OS image",
                           "Live OS イメージを選択"),
    "img_filter": _t("開機映像檔", "启动镜像文件", "Bootable images", "起動イメージ"),
    "all_files": _t("所有檔案", "所有文件", "All files", "すべてのファイル"),
    "analyzing": _t("分析映像檔中…", "正在分析镜像文件…", "Analyzing image…", "イメージを解析中…"),
    "img_invalid": _t("映像檔無法使用: {err}", "镜像文件无法使用：{err}", "Unusable image: {err}",
                      "使用できないイメージ: {err}"),
    "img_loaded": _t("已載入: {path}", "已加载：{path}", "Loaded: {path}", "読み込みました: {path}"),
    "disk_image": _t("磁碟映像", "磁盘镜像", "Disk image", "ディスクイメージ"),
    "info_summary": _t("✅ <b>{name}</b>　類型: {kind}　大小: {size}",
                       "✅ <b>{name}</b>　类型：{kind}　大小：{size}",
                       "✅ <b>{name}</b>　Type: {kind}　Size: {size}",
                       "✅ <b>{name}</b>　種類: {kind}　サイズ: {size}"),
    "info_label": _t("磁碟區標籤: {label}", "卷标：{label}", "Volume label: {label}",
                     "ボリュームラベル: {label}"),
    "info_boot": _t("USB 開機: {boot}　分割表: {table}", "U 盘启动：{boot}　分区表：{table}",
                    "USB boot: {boot}　Partition table: {table}",
                    "USB 起動: {boot}　パーティションテーブル: {table}"),
    "info_persist_yes": _t("💾 可建立 Persistence 保存分割區 (標籤 {label})",
                           "💾 可创建 Persistence 持久化分区 (卷标 {label})",
                           "💾 Persistence partition supported (label {label})",
                           "💾 Persistence 領域を作成できます (ラベル {label})"),
    "info_persist_no": _t("Persistence: 此映像不支援 (每次開機都是全新狀態)",
                          "Persistence：此镜像不支持 (每次启动都是全新状态)",
                          "Persistence: not supported for this image (fresh state on every boot)",
                          "Persistence: このイメージは非対応（起動のたびに初期状態）"),
    "n_no_table": _t("沒有偵測到分割表，可能不是可開機的磁碟映像。",
                     "没有检测到分区表，可能不是可启动的磁盘镜像。",
                     "No partition table found; this may not be a bootable disk image.",
                     "パーティションテーブルが見つかりません。起動可能なディスクイメージではない可能性があります。"),
    "n_uefi_cd_only": _t("UEFI 開機項目只存在於光碟格式中，從 USB 可能只能用傳統 BIOS 開機。",
                         "UEFI 启动项只存在于光盘格式中，从 U 盘可能只能用传统 BIOS 启动。",
                         "UEFI boot is only available in the CD format; from USB it may boot in legacy BIOS mode only.",
                         "UEFI 起動は CD 形式にのみ存在するため、USB からはレガシー BIOS でのみ起動できる可能性があります。"),
    "n_persist_unsupported_img": _t(
        "壓縮或沒有分割表的映像無法建立 Persistence，請先解壓縮成 .iso。",
        "压缩或没有分区表的镜像无法创建 Persistence，请先解压缩为 .iso。",
        "Persistence needs an uncompressed image with a partition table; decompress it to .iso first.",
        "Persistence には分割テーブルのある非圧縮イメージが必要です。先に .iso に展開してください。"),
    "n_tails": _t("Tails 請在開機後用它內建的「Persistent Storage」功能建立保存空間。",
                  "Tails 请在启动后使用其内置的“Persistent Storage”功能创建持久化空间。",
                  "For Tails, create persistent storage with its built-in Persistent Storage feature after booting.",
                  "Tails は起動後に内蔵の「Persistent Storage」機能で保存領域を作成してください。"),
    "n_fedora": _t("Fedora Live 不支援 Persistence，資料不會保留。",
                   "Fedora Live 不支持 Persistence，数据不会保留。",
                   "Fedora Live does not support persistence; changes will not be kept.",
                   "Fedora Live は Persistence に対応していないため、変更は保存されません。"),
    "i_not_found": _t("找不到檔案", "找不到文件", "File not found", "ファイルが見つかりません"),
    "i_read_fail": _t("無法讀取映像檔: {e}", "无法读取镜像文件：{e}", "Cannot read image: {e}",
                      "イメージを読み込めません: {e}"),
    "i_too_small": _t("檔案太小，不是開機映像檔。", "文件太小，不是启动镜像文件。",
                      "File is too small to be a bootable image.", "ファイルが小さすぎるため、起動イメージではありません。"),
    "i_unknown_format": _t("不支援的檔案格式", "不支持的文件格式", "Unsupported file format",
                           "対応していないファイル形式です"),
    "i_decompress_fail": _t("解壓縮失敗 (代碼 {rc})", "解压缩失败 (代码 {rc})", "Decompression failed (code {rc})",
                            "展開に失敗しました (コード {rc})"),
    "i_need_zstd": _t("需要 zstd 才能讀取 .zst (brew install zstd)", "需要 zstd 才能读取 .zst (brew install zstd)",
                      "zstd is required for .zst images (brew install zstd)",
                      ".zst の読み込みには zstd が必要です (brew install zstd)"),
    "i_zip_no_image": _t("ZIP 壓縮檔內沒有 .iso / .img 映像檔", "ZIP 压缩包内没有 .iso / .img 镜像文件",
                         "The ZIP archive contains no .iso / .img image", "ZIP 内に .iso / .img イメージがありません"),
    "i_windows": _t("這是 Windows 安裝 ISO，不是 Live OS。直接寫入無法開機，請改用 winUSBCreator 製作 Windows 安裝 USB。",
                    "这是 Windows 安装 ISO，不是 Live OS。直接写入无法启动，请改用 winUSBCreator 制作 Windows 安装 U 盘。",
                    "This is a Windows installer ISO, not a Live OS, and won't boot when written directly. "
                    "Use winUSBCreator to make a Windows installation USB.",
                    "これは Windows インストール ISO で、Live OS ではありません。直接書き込んでも起動しないため、"
                    "winUSBCreator で Windows インストール USB を作成してください。"),
    "i_not_hybrid": _t("這個 ISO 只能燒錄成光碟 (沒有 isohybrid 開機磁區)，直接寫入 USB 無法開機。",
                       "这个 ISO 只能刻录成光盘 (没有 isohybrid 启动扇区)，直接写入 U 盘无法启动。",
                       "This ISO is CD/DVD-only (not isohybrid) and won't boot when written to USB.",
                       "この ISO は CD/DVD 専用（isohybrid ではない）のため、USB に書き込んでも起動しません。"),

    # ------------------------------------------------------------ SHA-256
    "hash_placeholder": _t("貼上官方公布的 SHA-256 (選填；同資料夾有 SHA256SUMS 會自動讀取)",
                           "粘贴官方公布的 SHA-256 (选填；同文件夹有 SHA256SUMS 会自动读取)",
                           "Paste the official SHA-256 (optional; SHA256SUMS next to the image is read automatically)",
                           "公式の SHA-256 を貼り付け（任意。同じフォルダの SHA256SUMS は自動で読み込みます）"),
    "hash_btn": _t("檢查 SHA-256", "校验 SHA-256", "Check SHA-256", "SHA-256 を確認"),
    "hash_stage": _t("計算 SHA-256 中…", "正在计算 SHA-256…", "Computing SHA-256…", "SHA-256 を計算中…"),
    "hash_running": _t("計算中…", "计算中…", "Computing…", "計算中…"),
    "hash_found": _t("找到校驗檔: {file}", "找到校验文件：{file}", "Found checksum file: {file}",
                     "チェックサムファイルを検出: {file}"),
    "hash_src_typed": _t("手動輸入", "手动输入", "entered value", "入力値"),
    "hash_expected": _t("預期 SHA-256 ({src}): <code>{hash}</code>", "预期 SHA-256 ({src})：<code>{hash}</code>",
                        "Expected SHA-256 ({src}): <code>{hash}</code>", "期待される SHA-256 ({src}): <code>{hash}</code>"),
    "hash_actual": _t("SHA-256: <code>{hash}</code> (沒有可比對的官方值)",
                      "SHA-256：<code>{hash}</code> (没有可比对的官方值)",
                      "SHA-256: <code>{hash}</code> (no official value to compare)",
                      "SHA-256: <code>{hash}</code>（比較する公式値がありません）"),
    "hash_match": _t("SHA-256 相符 ({src})，映像檔完整無誤", "SHA-256 一致 ({src})，镜像文件完整无误",
                     "SHA-256 matches ({src}); the image is intact", "SHA-256 が一致しました ({src})。イメージは正常です"),
    "hash_mismatch": _t("SHA-256 不符！({src})<br>預期: {want}<br>實際: {got}",
                        "SHA-256 不一致！({src})<br>预期：{want}<br>实际：{got}",
                        "SHA-256 mismatch! ({src})<br>Expected: {want}<br>Actual: {got}",
                        "SHA-256 が一致しません！({src})<br>期待値: {want}<br>実際: {got}"),
    "hash_bad_title": _t("SHA-256 不符", "SHA-256 不一致", "SHA-256 mismatch", "SHA-256 不一致"),
    "hash_bad_body": _t("映像檔的 SHA-256 與官方值不符，檔案可能下載不完整或遭竄改。\n仍要繼續寫入嗎？",
                        "镜像文件的 SHA-256 与官方值不一致，文件可能下载不完整或被篡改。\n仍要继续写入吗？",
                        "The image's SHA-256 does not match the official value. The download may be incomplete "
                        "or tampered with.\nWrite it anyway?",
                        "イメージの SHA-256 が公式値と一致しません。ダウンロードが不完全か改ざんされている可能性があります。\n"
                        "それでも書き込みますか？"),

    # ------------------------------------------------------------ USB
    "grp_usb": _t("2. 選擇 USB 隨身碟 (內容將全部清除！)", "2. 选择 U 盘 (内容将全部清除！)",
                  "2. Select a USB drive (ALL data will be erased!)",
                  "2. USB メモリを選択（すべてのデータが消去されます！）"),
    "refresh": _t("重新整理", "刷新", "Refresh", "更新"),
    "no_disk": _t("— 未偵測到外接 USB 磁碟，請插入隨身碟 —", "— 未检测到外接 U 盘，请插入 —",
                  "— No external USB drive detected, please insert one —",
                  "— 外付け USB ドライブが見つかりません。挿入してください —"),
    "small_usb_title": _t("USB 容量不足", "U 盘容量不足", "USB drive too small", "USB の容量不足"),
    "small_usb_body": _t("映像檔需要 {need}，但 USB 只有 {have}。", "镜像文件需要 {need}，但 U 盘只有 {have}。",
                         "The image needs {need} but the USB drive only has {have}.",
                         "イメージには {need} 必要ですが、USB は {have} しかありません。"),

    # ------------------------------------------------------------ 選項
    "grp_opt": _t("3. 選項", "3. 选项", "3. Options", "3. オプション"),
    "opt_verify": _t("寫入後讀回驗證 (建議，多花約一半時間)", "写入后读回校验 (建议，多花约一半时间)",
                     "Verify by reading back after writing (recommended, ~50% more time)",
                     "書き込み後に読み戻して検証（推奨、時間が約 1.5 倍）"),
    "opt_persist": _t("建立 Persistence 保存分割區 (保留設定、軟體與檔案)",
                      "创建 Persistence 持久化分区 (保留设置、软件与文件)",
                      "Create a persistence partition (keep settings, apps and files)",
                      "Persistence 領域を作成（設定・アプリ・ファイルを保持）"),
    "opt_persist_tip": _t("在映像後方的剩餘空間建立 ext4 分割區，Live OS 的變更會存在這裡，重新開機後仍保留。",
                          "在镜像后方的剩余空间创建 ext4 分区，Live OS 的变更会存在这里，重新启动后仍保留。",
                          "Creates an ext4 partition in the space after the image. Changes made in the Live OS "
                          "are stored there and survive reboots.",
                          "イメージの後ろの空き領域に ext4 パーティションを作成し、Live OS での変更を保存します。"),
    "persist_size": _t("大小:", "大小：", "Size:", "サイズ:"),
    "persist_all": _t("全部剩餘空間", "全部剩余空间", "All free space", "残り全部"),
    "persist_hint": _t("開機後若沒有自動啟用，請在開機選單按 e (GRUB) 或 Tab (isolinux)，在核心參數最後加上 "
                       "「{param}」。分割區標籤：{label}。Kali 請直接選「Live USB Persistence」。",
                       "启动后若没有自动启用，请在启动菜单按 e (GRUB) 或 Tab (isolinux)，在内核参数最后加上"
                       "“{param}”。分区卷标：{label}。Kali 请直接选“Live USB Persistence”。",
                       "If it isn't enabled automatically, press e (GRUB) or Tab (isolinux) in the boot menu and "
                       "append \"{param}\" to the kernel parameters. Partition label: {label}. On Kali, just pick "
                       "\"Live USB Persistence\".",
                       "自動で有効にならない場合は、起動メニューで e (GRUB) または Tab (isolinux) を押し、"
                       "カーネルパラメータの末尾に「{param}」を追加します。ラベル: {label}。Kali は"
                       "「Live USB Persistence」を選択してください。"),
    "persist_hint_none": _t("Persistence 支援 Ubuntu / Mint / Pop!_OS 等 (casper) 與 Debian Live / Kali 等 (live-boot) 的未壓縮 ISO。",
                            "Persistence 支持 Ubuntu / Mint / Pop!_OS 等 (casper) 与 Debian Live / Kali 等 (live-boot) 的未压缩 ISO。",
                            "Persistence is available for uncompressed ISOs of Ubuntu / Mint / Pop!_OS (casper) "
                            "and Debian Live / Kali (live-boot).",
                            "Persistence は Ubuntu / Mint / Pop!_OS (casper) と Debian Live / Kali (live-boot) の"
                            "非圧縮 ISO で利用できます。"),
    "persist_hint_tool": _t("建立 Persistence 需要 e2fsprogs (mke2fs)，請按右側按鈕安裝。",
                            "创建 Persistence 需要 e2fsprogs (mke2fs)，请点击右侧按钮安装。",
                            "Persistence needs e2fsprogs (mke2fs); install it with the button on the right.",
                            "Persistence には e2fsprogs (mke2fs) が必要です。右のボタンでインストールしてください。"),
    "opt_eject": _t("完成後自動退出 USB", "完成后自动弹出 U 盘", "Eject the USB drive when done",
                    "完了後に USB を取り出す"),
    "brew_btn": _t("用 Homebrew 安裝", "用 Homebrew 安装", "Install with Homebrew", "Homebrew でインストール"),
    "brew_missing": _t("找不到 Homebrew，請先到 https://brew.sh 安裝", "找不到 Homebrew，请先到 https://brew.sh 安装",
                       "Homebrew not found; install it from https://brew.sh first",
                       "Homebrew が見つかりません。先に https://brew.sh からインストールしてください"),
    "brew_installed": _t("✅ e2fsprogs 安裝完成", "✅ e2fsprogs 安装完成", "✅ e2fsprogs installed",
                         "✅ e2fsprogs をインストールしました"),
    "brew_failed": _t("❌ 安裝失敗 (代碼 {code})", "❌ 安装失败 (代码 {code})", "❌ Installation failed (code {code})",
                      "❌ インストールに失敗しました (コード {code})"),
    "fda_missing": _t("ℹ️ 若寫入時出現「Operation not permitted」，請在「完整磁碟取用權限」允許 {app}",
                      "ℹ️ 若写入时出现“Operation not permitted”，请在“完全磁盘访问权限”中允许 {app}",
                      "ℹ️ If writing fails with \"Operation not permitted\", allow {app} in Full Disk Access",
                      "ℹ️ 書き込みで「Operation not permitted」が出る場合は、フルディスクアクセスで {app} を許可してください"),
    "open_settings": _t("打開系統設定", "打开系统设置", "Open System Settings", "システム設定を開く"),
    "fda_title": _t("需要權限", "需要权限", "Permission required", "権限が必要です"),
    "fda_body": _t("macOS 阻擋了對 USB 原始裝置的存取。\n\n"
                   "請到「系統設定 › 隱私權與安全性 › 完整磁碟取用權限」允許「{app}」，"
                   "用 ⌘Q 完全結束後重新開啟，再試一次。",
                   "macOS 阻止了对 U 盘原始设备的访问。\n\n"
                   "请到“系统设置 › 隐私与安全性 › 完全磁盘访问权限”允许“{app}”，"
                   "用 ⌘Q 完全退出后重新打开，再试一次。",
                   "macOS blocked access to the raw USB device.\n\n"
                   "Allow \"{app}\" in System Settings › Privacy & Security › Full Disk Access, "
                   "quit it completely with ⌘Q, reopen it and try again.",
                   "macOS が USB の raw デバイスへのアクセスをブロックしました。\n\n"
                   "「システム設定 › プライバシーとセキュリティ › フルディスクアクセス」で「{app}」を許可し、"
                   "⌘Q で完全に終了してから再度開いて、もう一度お試しください。"),

    # ------------------------------------------------------------ 動作
    "start": _t("開始製作", "开始制作", "Start", "作成開始"),
    "erase_title": _t("確認清除", "确认清除", "Confirm erase", "消去の確認"),
    "erase_body": _t("即將把「{name}」寫入\n\n{disk}\n\n這支 USB 上的所有資料都會被清除，確定要繼續嗎？",
                     "即将把“{name}”写入\n\n{disk}\n\n这个 U 盘上的所有数据都会被清除，确定要继续吗？",
                     "\"{name}\" will be written to\n\n{disk}\n\nALL data on this USB drive will be erased. Continue?",
                     "「{name}」を次のドライブに書き込みます\n\n{disk}\n\nこの USB のデータはすべて消去されます。続行しますか？"),
    "busy_title": _t("正在處理", "正在处理", "Working", "処理中"),
    "busy_body": _t("USB 仍在寫入中，中斷會讓 USB 無法使用。確定要結束嗎？",
                    "U 盘仍在写入中，中断会让 U 盘无法使用。确定要退出吗？",
                    "The USB drive is still being written. Quitting now will leave it unusable. Quit anyway?",
                    "USB への書き込み中です。中断すると USB が使用できなくなります。終了しますか？"),
    "usage_hint": _t("使用方法：把 USB 插到電腦，開機時按 F12 / F11 / F8 / Esc / F2 (依廠牌而定) 開啟開機選單，"
                     "選擇這支 USB (新電腦選「UEFI: …」)。Intel Mac 請按住 Option (⌥) 鍵開機。"
                     "若無法開機，請到 BIOS 關閉「安全開機 (Secure Boot)」再試。",
                     "使用方法：把 U 盘插到电脑，开机时按 F12 / F11 / F8 / Esc / F2 (依品牌而定) 打开启动菜单，"
                     "选择这个 U 盘 (新电脑选“UEFI: …”)。Intel Mac 请按住 Option (⌥) 键开机。"
                     "若无法启动，请到 BIOS 关闭“安全启动 (Secure Boot)”再试。",
                     "How to use: plug the USB drive into a PC and press F12 / F11 / F8 / Esc / F2 (depends on the "
                     "maker) at power-on to open the boot menu, then pick this drive (\"UEFI: …\" on newer PCs). "
                     "On Intel Macs, hold Option (⌥) while starting up. If it won't boot, try disabling Secure Boot.",
                     "使い方：USB を PC に挿し、電源投入時に F12 / F11 / F8 / Esc / F2（メーカーによる）で起動メニューを開き、"
                     "この USB を選択します（新しい PC は「UEFI: …」）。Intel Mac は Option (⌥) キーを押しながら起動します。"
                     "起動しない場合はセキュアブートを無効にしてお試しください。"),
    "restore_btn": _t("還原 USB 隨身碟…", "还原 U 盘…", "Restore USB drive…", "USB を初期化…"),
    "restore_tip": _t("把 Live USB 清除並格式化成一般隨身碟 (exFAT)",
                      "把 Live U 盘清除并格式化为普通 U 盘 (exFAT)",
                      "Erase the Live USB and format it as a normal drive (exFAT)",
                      "Live USB を消去して通常の USB（exFAT）にフォーマットします"),
    "restore_title": _t("還原 USB", "还原 U 盘", "Restore USB drive", "USB の初期化"),
    "restore_confirm": _t("將清除\n\n{disk}\n\n並格式化成 exFAT 一般隨身碟，確定嗎？",
                          "将清除\n\n{disk}\n\n并格式化为 exFAT 普通 U 盘，确定吗？",
                          "This will erase\n\n{disk}\n\nand format it as a normal exFAT drive. Continue?",
                          "次のドライブを消去して exFAT の通常の USB にフォーマットします。\n\n{disk}\n\nよろしいですか？"),
    "restore_stage": _t("還原 USB 中…", "正在还原 U 盘…", "Restoring USB drive…", "USB を初期化中…"),
    "r_done": _t("USB 已還原成一般隨身碟 (exFAT，名稱 {label})", "U 盘已还原为普通 U 盘 (exFAT，名称 {label})",
                 "The USB drive is now a normal exFAT drive named {label}",
                 "USB を通常のドライブ（exFAT、名前 {label}）に初期化しました"),

    # ------------------------------------------------------------ 寫入流程
    "w_stage_check": _t("檢查 USB 與映像檔…", "检查 U 盘与镜像文件…", "Checking USB drive and image…",
                        "USB とイメージを確認中…"),
    "w_stage_open": _t("卸載 {disk} 並取得寫入權限 (請輸入管理員密碼)…",
                       "卸载 {disk} 并获取写入权限 (请输入管理员密码)…",
                       "Unmounting {disk} and requesting write access (enter your admin password)…",
                       "{disk} をアンマウントして書き込み権限を取得中（管理者パスワードを入力してください）…"),
    "w_stage_write": _t("寫入映像到 {disk}…", "写入镜像到 {disk}…", "Writing image to {disk}…",
                        "{disk} にイメージを書き込み中…"),
    "w_stage_verify": _t("讀回驗證中…", "读回校验中…", "Verifying…", "検証中…"),
    "w_stage_persist": _t("建立 Persistence 保存分割區…", "创建 Persistence 持久化分区…",
                          "Creating persistence partition…", "Persistence 領域を作成中…"),
    "w_stage_eject": _t("退出 USB…", "弹出 U 盘…", "Ejecting USB drive…", "USB を取り出し中…"),
    "w_summary": _t("映像: {name} ({size}) → {disk}", "镜像：{name} ({size}) → {disk}",
                    "Image: {name} ({size}) → {disk}", "イメージ: {name} ({size}) → {disk}"),
    "w_speed": _t("{done} / {total}　{rate}/s", "{done} / {total}　{rate}/s", "{done} / {total}　{rate}/s",
                  "{done} / {total}　{rate}/s"),
    "w_eta": _t("　剩餘約 {m} 分 {s} 秒", "　剩余约 {m} 分 {s} 秒", "　about {m}m {s}s left", "　残り約 {m} 分 {s} 秒"),
    "w_written": _t("已寫入 {size}", "已写入 {size}", "Wrote {size}", "{size} を書き込みました"),
    "w_verified": _t("✅ 驗證通過 (SHA-256 {sha}…)", "✅ 校验通过 (SHA-256 {sha}…)", "✅ Verified (SHA-256 {sha}…)",
                     "✅ 検証に成功しました (SHA-256 {sha}…)"),
    "w_verify_fail": _t("驗證失敗：USB 讀回的內容與映像不同，隨身碟可能損壞或是假容量。",
                        "校验失败：U 盘读回的内容与镜像不同，U 盘可能损坏或是扩容盘。",
                        "Verification failed: data read back differs from the image. The drive may be faulty or counterfeit.",
                        "検証に失敗しました：読み戻したデータがイメージと異なります。USB の故障または偽容量の可能性があります。"),
    "w_verify_short": _t("驗證失敗：無法讀取位置 {pos}", "校验失败：无法读取位置 {pos}",
                         "Verification failed: cannot read at offset {pos}", "検証に失敗しました：位置 {pos} を読み込めません"),
    "w_no_space": _t("USB 空間不足：需要 {need}，只有 {have}", "U 盘空间不足：需要 {need}，只有 {have}",
                     "Not enough space on the USB drive: need {need}, have {have}",
                     "USB の空き容量が不足しています：必要 {need}、空き {have}"),
    "w_more_than": _t("超過 {size}", "超过 {size}", "more than {size}", "{size} 以上"),
    "w_disk_changed": _t("選取的 USB 已變更或拔除，請重新選擇。", "选择的 U 盘已变更或拔出，请重新选择。",
                         "The selected USB drive changed or was removed. Please select it again.",
                         "選択した USB が変更または取り外されました。もう一度選択してください。"),
    "w_4kn": _t("這支 USB 的磁區大小是 {bs} bytes，部分映像可能無法從它開機。",
                "这个 U 盘的扇区大小是 {bs} bytes，部分镜像可能无法从它启动。",
                "This drive uses {bs}-byte sectors; some images may not boot from it.",
                "この USB のセクタサイズは {bs} バイトのため、一部のイメージは起動できない可能性があります。"),
    "w_ejected": _t("USB 已退出，可以拔除", "U 盘已弹出，可以拔出", "USB drive ejected; you can unplug it",
                    "USB を取り出しました。抜いても安全です"),
    "w_eject_fail": _t("無法自動退出 USB，請在 Finder 手動退出後再拔除。",
                       "无法自动弹出 U 盘，请在访达中手动弹出后再拔出。",
                       "Could not eject the USB drive automatically; eject it in Finder before unplugging.",
                       "USB を自動で取り出せませんでした。Finder で取り出してから抜いてください。"),
    "w_done": _t("「{name}」Live USB 製作完成！", "“{name}” Live U 盘制作完成！",
                 "\"{name}\" Live USB is ready!", "「{name}」の Live USB が完成しました！"),
    "w_persist_hint": _t("Persistence 分割區 ({label}) 已建立。若開機後沒有保留資料，請在開機選單的核心參數加上「{param}」。",
                         "Persistence 分区 ({label}) 已创建。若启动后没有保留数据，请在启动菜单的内核参数加上“{param}”。",
                         "Persistence partition ({label}) created. If changes aren't kept, add \"{param}\" to the "
                         "kernel parameters in the boot menu.",
                         "Persistence 領域 ({label}) を作成しました。変更が保存されない場合は、起動メニューで"
                         "カーネルパラメータに「{param}」を追加してください。"),
    "w_cancelled": _t("已取消。USB 目前內容不完整，請重新製作或用「還原 USB 隨身碟」清除。",
                      "已取消。U 盘当前内容不完整，请重新制作或用“还原 U 盘”清除。",
                      "Cancelled. The USB drive is incomplete; write it again or use \"Restore USB drive\".",
                      "キャンセルしました。USB の内容は不完全です。再作成するか「USB を初期化」で消去してください。"),
    "w_error": _t("❌ 錯誤: {e}", "❌ 错误：{e}", "❌ Error: {e}", "❌ エラー: {e}"),
    "w_eperm_hint": _t("請在「系統設定 › 隱私權與安全性 › 完整磁碟取用權限」允許「{app}」後重新開啟程式再試。",
                       "请在“系统设置 › 隐私与安全性 › 完全磁盘访问权限”允许“{app}”后重新打开程序再试。",
                       "Allow \"{app}\" in System Settings › Privacy & Security › Full Disk Access, then reopen it and retry.",
                       "「システム設定 › プライバシーとセキュリティ › フルディスクアクセス」で「{app}」を許可し、"
                       "再起動してからお試しください。"),

    # ------------------------------------------------------------ 原始裝置
    "d_need_admin": _t("需要管理員權限才能寫入 USB，請在跳出的視窗輸入密碼…",
                       "需要管理员权限才能写入 U 盘，请在弹出的窗口输入密码…",
                       "Administrator rights are needed to write the USB drive; enter your password in the dialog…",
                       "USB への書き込みには管理者権限が必要です。表示されたダイアログでパスワードを入力してください…"),
    "d_cancelled": _t("已取消管理員授權", "已取消管理员授权", "Administrator authorization was cancelled",
                      "管理者認証がキャンセルされました"),
    "d_eperm": _t("macOS 不允許存取 {dev} (Operation not permitted)", "macOS 不允许访问 {dev} (Operation not permitted)",
                  "macOS does not allow access to {dev} (Operation not permitted)",
                  "macOS が {dev} へのアクセスを許可していません (Operation not permitted)"),
    "d_busy": _t("{dev} 正在使用中，請關閉正在使用 USB 的程式後再試", "{dev} 正在使用中，请关闭正在使用 U 盘的程序后再试",
                 "{dev} is busy; close any app using the USB drive and retry",
                 "{dev} は使用中です。USB を使用しているアプリを終了してから再試行してください"),
    "d_gone": _t("找不到 {dev}，USB 可能已被拔除", "找不到 {dev}，U 盘可能已被拔出",
                 "{dev} not found; the USB drive may have been removed", "{dev} が見つかりません。USB が取り外された可能性があります"),
    "d_io_error": _t("{dev} 讀寫錯誤: {err}", "{dev} 读写错误：{err}", "I/O error on {dev}: {err}",
                     "{dev} の入出力エラー: {err}"),
    "d_open_fail": _t("無法開啟 {dev}: {err}", "无法打开 {dev}：{err}", "Cannot open {dev}: {err}",
                      "{dev} を開けません: {err}"),
    "d_short_write": _t("寫入中斷 (USB 可能已滿或被拔除)", "写入中断 (U 盘可能已满或被拔出)",
                        "Write interrupted (the drive may be full or removed)",
                        "書き込みが中断されました（USB が満杯か取り外された可能性があります）"),

    "d_need_admin_win": _t("需要系統管理員權限才能寫入 USB，請以「以系統管理員身分執行」開啟 BootMaker。",
                           "需要管理员权限才能写入 U 盘，请以“以管理员身份运行”打开 BootMaker。",
                           "Administrator rights are required to write the USB drive. Run BootMaker as administrator.",
                           "USB への書き込みには管理者権限が必要です。BootMaker を「管理者として実行」してください。"),
    "not_admin_win": _t("⚠️ 目前不是以系統管理員身分執行，無法寫入 USB。請在 BootMaker 上按右鍵 →「以系統管理員身分執行」。",
                        "⚠️ 当前不是以管理员身份运行，无法写入 U 盘。请右键 BootMaker →“以管理员身份运行”。",
                        "⚠️ Not running as administrator, so USB drives can't be written. Right-click BootMaker → "
                        "\"Run as administrator\".",
                        "⚠️ 管理者として実行されていないため USB に書き込めません。BootMaker を右クリック →"
                        "「管理者として実行」してください。"),
    "w_stage_open_win": _t("清除 {disk} 的分割表並鎖定磁碟…", "清除 {disk} 的分区表并锁定磁盘…",
                           "Clearing the partition table of {disk} and locking the drive…",
                           "{disk} のパーティションテーブルを消去してドライブをロック中…"),
    "persist_hint_win": _t("Windows 版建立 Persistence 需要 mke2fs.exe (放在 PATH 中)；目前請改用 Mac 版建立。",
                           "Windows 版创建 Persistence 需要 mke2fs.exe (放在 PATH 中)；目前请改用 Mac 版创建。",
                           "On Windows, persistence needs mke2fs.exe on the PATH; for now, use the Mac version to create it.",
                           "Windows 版で Persistence を作成するには PATH 上の mke2fs.exe が必要です。現在は Mac 版をご利用ください。"),

    # ------------------------------------------------------------ WinPE (複製檔案模式)
    "kind_winpe": _t("WinPE ISO (格式化 FAT32 並複製檔案)", "WinPE ISO (格式化 FAT32 并复制文件)",
                     "WinPE ISO (formats FAT32 and copies files)", "WinPE ISO（FAT32 にフォーマットしてファイルをコピー）"),
    "n_winpe": _t("WinPE 不是 isohybrid 映像，將格式化成 FAT32 並複製檔案；UEFI 直接載入 bootx64.efi，"
                  "傳統 BIOS 透過 GRUB 載入 bootmgr。",
                  "WinPE 不是 isohybrid 镜像，将格式化为 FAT32 并复制文件；UEFI 直接加载 bootx64.efi，"
                  "传统 BIOS 通过 GRUB 加载 bootmgr。",
                  "WinPE isn't an isohybrid image, so the USB drive is formatted as FAT32 and the files are copied. "
                  "UEFI loads bootx64.efi directly; legacy BIOS loads bootmgr through GRUB.",
                  "WinPE は isohybrid イメージではないため、FAT32 にフォーマットしてファイルをコピーします。"
                  "UEFI は bootx64.efi を直接読み込み、レガシー BIOS は GRUB 経由で bootmgr を読み込みます。"),
    "n_winpe_no_bios": _t("找不到根目錄的 bootmgr / boot\\BCD，只能用 UEFI 開機。",
                          "找不到根目录的 bootmgr / boot\\BCD，只能用 UEFI 启动。",
                          "No bootmgr / boot\\BCD in the root folder; UEFI boot only.",
                          "ルートに bootmgr / boot\\BCD がないため、UEFI でのみ起動できます。"),
    "verify_files_tip": _t("WinPE 為複製檔案模式，不進行整碟讀回驗證。", "WinPE 为复制文件模式，不进行整盘读回校验。",
                           "WinPE uses file-copy mode, so whole-drive read-back verification doesn't apply.",
                           "WinPE はファイルコピー方式のため、ドライブ全体の読み戻し検証は行いません。"),
    "cat_winpe": _t("WinPE / Windows 工具", "WinPE / Windows 工具", "WinPE / Windows tools", "WinPE / Windows ツール"),
    "w_stage_mount": _t("掛載 ISO…", "挂载 ISO…", "Mounting ISO…", "ISO をマウント中…"),
    "w_stage_format": _t("格式化 {disk} 為 FAT32 (MBR)…", "格式化 {disk} 为 FAT32 (MBR)…",
                         "Formatting {disk} as FAT32 (MBR)…", "{disk} を FAT32 (MBR) でフォーマット中…"),
    "w_stage_bios": _t("寫入傳統 BIOS 開機碼…", "写入传统 BIOS 启动代码…", "Writing legacy BIOS boot code…",
                       "レガシー BIOS ブートコードを書き込み中…"),
    "w_stage_copy": _t("複製檔案到 USB…", "复制文件到 U 盘…", "Copying files to the USB drive…", "USB にファイルをコピー中…"),
    "w_tree": _t("ISO 內共 {count} 個檔案，{size}", "ISO 内共 {count} 个文件，{size}", "{count} files in the ISO, {size}",
                 "ISO 内のファイル {count} 個、{size}"),
    "w_usb_mounted": _t("USB 已掛載於 {path}", "U 盘已挂载于 {path}", "USB drive mounted at {path}",
                        "USB を {path} にマウントしました"),
    "w_copied": _t("已複製 {count} 個檔案 ({size})", "已复制 {count} 个文件 ({size})", "Copied {count} files ({size})",
                   "{count} 個のファイルをコピーしました ({size})"),
    "w_fat32_too_big": _t("以下檔案超過 FAT32 的 4GB 上限，無法製作：\n{files}",
                          "以下文件超过 FAT32 的 4GB 上限，无法制作：\n{files}",
                          "These files exceed the FAT32 4 GB limit:\n{files}",
                          "次のファイルは FAT32 の 4GB 上限を超えているため作成できません：\n{files}"),
    "w_bios_skip": _t("沒有 bootmgr，略過傳統 BIOS 開機碼 (只支援 UEFI)", "没有 bootmgr，跳过传统 BIOS 启动代码 (只支持 UEFI)",
                      "No bootmgr; skipping legacy BIOS boot code (UEFI only)",
                      "bootmgr がないため、レガシー BIOS ブートコードを省略します（UEFI のみ）"),
    "w_bios_warn": _t("傳統 BIOS 開機碼寫入失敗，USB 只能用 UEFI 開機：{e}",
                      "传统 BIOS 启动代码写入失败，U 盘只能用 UEFI 启动：{e}",
                      "Couldn't write the legacy BIOS boot code; the USB drive will boot in UEFI mode only: {e}",
                      "レガシー BIOS ブートコードを書き込めなかったため、USB は UEFI でのみ起動します：{e}"),
    "b_done": _t("✅ 已寫入傳統 BIOS 開機碼 ({kib} KiB)", "✅ 已写入传统 BIOS 启动代码 ({kib} KiB)",
                 "✅ Wrote legacy BIOS boot code ({kib} KiB)", "✅ レガシー BIOS ブートコードを書き込みました ({kib} KiB)"),
    "b_not_mbr": _t("USB 不是 MBR 分割表", "U 盘不是 MBR 分区表", "The USB drive doesn't use an MBR partition table",
                    "USB が MBR パーティションテーブルではありません"),
    "b_no_assets": _t("找不到 GRUB 開機映像 (assets/grub_*.img)", "找不到 GRUB 启动镜像 (assets/grub_*.img)",
                      "GRUB boot images are missing (assets/grub_*.img)", "GRUB ブートイメージ (assets/grub_*.img) が見つかりません"),
    "b_bad_bootimg": _t("grub_boot.img 大小不正確", "grub_boot.img 大小不正确", "grub_boot.img has the wrong size",
                        "grub_boot.img のサイズが正しくありません"),
    "b_no_gap": _t("分割區前的空間不足 (需要 {need} 個磁區，只有 {have})", "分区前的空间不足 (需要 {need} 个扇区，只有 {have})",
                   "Not enough space before the partition (need {need} sectors, have {have})",
                   "パーティション前の領域が不足しています（必要 {need} セクタ、空き {have}）"),
    "b_mismatch": _t("寫入後讀回的開機碼不一致", "写入后读回的启动代码不一致", "The boot code read back doesn't match what was written",
                     "書き込み後に読み戻したブートコードが一致しません"),
    "s_no_mountpoint": _t("無法取得掛載點", "无法获取挂载点", "Couldn't find the mount point", "マウントポイントを取得できません"),

    # ------------------------------------------------------------ Batocera
    "cat_gaming": _t("遊戲 / 復古電玩", "游戏 / 复古游戏", "Gaming / Retro games", "ゲーム / レトロゲーム"),
    "info_persist_builtin": _t("💾 內建保存空間 ({label})：第一次開機會自動擴大到整支 USB，遊戲與存檔都會保留",
                               "💾 内置存储空间 ({label})：第一次启动会自动扩展到整个 U 盘，游戏与存档都会保留",
                               "💾 Built-in storage ({label}): grows to fill the drive on first boot; games and saves are kept",
                               "💾 内蔵の保存領域（{label}）：初回起動時に USB 全体へ自動拡張され、ゲームとセーブデータは保持されます"),
    "n_batocera": _t("遊戲 ROM 與 BIOS 放在 SHARE 分割區 (ext4，Mac / Windows 無法直接寫入)：開機後透過網路芳鄰 "
                     "\\\\BATOCERA\\share 複製，或在 Batocera 內用檔案管理員 (F1) 從另一支 USB 匯入。",
                     "游戏 ROM 与 BIOS 放在 SHARE 分区 (ext4，Mac / Windows 无法直接写入)：启动后通过网络共享 "
                     "\\\\BATOCERA\\share 复制，或在 Batocera 中用文件管理器 (F1) 从另一个 U 盘导入。",
                     "Game ROMs and BIOS files go on the SHARE partition (ext4, which Mac and Windows can't write to). "
                     "After booting, copy them over the network to \\\\BATOCERA\\share, or import them from another "
                     "USB drive with Batocera's file manager (F1).",
                     "ゲーム ROM と BIOS は SHARE パーティション（ext4。Mac / Windows からは直接書き込めません）に置きます。"
                     "起動後にネットワーク共有 \\\\BATOCERA\\share へコピーするか、Batocera のファイルマネージャー (F1) "
                     "で別の USB から取り込んでください。"),
    "n_batocera_board": _t("這是給 {board} 使用的映像，一般 PC 無法開機；請寫入該裝置的 SD 卡或 USB 隨身碟。",
                           "这是给 {board} 使用的镜像，一般 PC 无法启动；请写入该设备的 SD 卡或 U 盘。",
                           "This image is for {board} and won't boot on a regular PC; write it to that device's "
                           "SD card or USB drive.",
                           "これは {board} 用のイメージで、一般的な PC では起動しません。その機器の SD カードか USB に書き込んでください。"),
    "n_batocera_secureboot": _t("支援安全開機：第一次開機若出現 MokManager，選「Enroll key from disk」並登錄 USB 根目錄的 "
                                "ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer；也可以在 BIOS 關閉安全開機。",
                                "支持安全启动：第一次启动若出现 MokManager，选择「Enroll key from disk」并登记 U 盘根目录的 "
                                "ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer；也可以在 BIOS 中关闭安全启动。",
                                "Secure Boot works: if MokManager appears on first boot, choose \"Enroll key from disk\" and "
                                "pick ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer in the drive's root, or turn off Secure "
                                "Boot in the firmware settings.",
                                "セキュアブート対応：初回起動時に MokManager が表示されたら「Enroll key from disk」を選び、USB の"
                                "ルートにある ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer を登録してください。ファームウェア設定で"
                                "セキュアブートを無効にしても構いません。"),

    # ------------------------------------------------------------ ReactOS
    "n_reactos_bios": _t("ReactOS 只支援傳統 BIOS 開機；UEFI 電腦請在 BIOS 設定開啟 CSM / Legacy 模式。",
                         "ReactOS 只支持传统 BIOS 启动；UEFI 电脑请在 BIOS 设置中开启 CSM / Legacy 模式。",
                         "ReactOS boots on legacy BIOS only; on UEFI PCs, turn on CSM / Legacy mode in the firmware settings.",
                         "ReactOS はレガシー BIOS でのみ起動します。UEFI PC ではファームウェア設定で CSM / Legacy を有効にしてください。"),
    "n_reactos_xhci": _t("此版本沒有 RAM 磁碟開機項目，ReactOS 沒有 USB 3.0 (xHCI) 驅動，插在 USB 3.0 埠可能藍屏 0x7B；"
                         "建議改用 0.4.16 以上版本，或插在 USB 2.0 埠。",
                         "此版本没有 RAM 磁盘启动项，ReactOS 没有 USB 3.0 (xHCI) 驱动，插在 USB 3.0 口可能蓝屏 0x7B；"
                         "建议改用 0.4.16 以上版本，或插在 USB 2.0 口。",
                         "This version has no RAM disk boot entry. ReactOS has no USB 3.0 (xHCI) driver, so booting "
                         "from a USB 3.0 port may stop with error 0x7B. Use 0.4.16 or later, or a USB 2.0 port.",
                         "このバージョンには RAM ディスク起動項目がありません。ReactOS には USB 3.0 (xHCI) ドライバーがないため、"
                         "USB 3.0 ポートでは 0x7B で停止することがあります。0.4.16 以降か USB 2.0 ポートをお使いください。"),
    "opt_reactos_ramdisk": _t("ReactOS：預設以 RAM 磁碟啟動 (USB 3.0 電腦需要，約需 1 GB 以上記憶體)",
                              "ReactOS：默认以 RAM 磁盘启动 (USB 3.0 电脑需要，约需 1 GB 以上内存)",
                              "ReactOS: boot from a RAM disk by default (needed on USB 3.0 PCs, about 1 GB+ RAM)",
                              "ReactOS：既定で RAM ディスクから起動（USB 3.0 の PC で必要、メモリ約 1 GB 以上）"),
    "opt_reactos_ramdisk_tip": _t("將整個系統載入記憶體後執行，不再依賴 USB 驅動，可避開 USB 3.0 (xHCI) 的 0x7B 藍屏。"
                                  "寫入後修改 USB 上 freeldr.ini 的預設項目 ({entry})，開機選單中仍可選其他項目。",
                                  "将整个系统加载到内存后运行，不再依赖 USB 驱动，可避开 USB 3.0 (xHCI) 的 0x7B 蓝屏。"
                                  "写入后修改 U 盘上 freeldr.ini 的默认项 ({entry})，启动菜单中仍可选择其他项。",
                                  "Loads the whole system into memory, so it no longer needs a USB driver and avoids the "
                                  "0x7B error on USB 3.0 (xHCI). After writing, the default entry in freeldr.ini on the USB "
                                  "drive is changed to {entry}; the other entries stay in the boot menu.",
                                  "システム全体をメモリに読み込んで実行するため USB ドライバーが不要になり、USB 3.0 (xHCI) の "
                                  "0x7B エラーを回避できます。書き込み後に USB 上の freeldr.ini の既定項目を {entry} に変更します。"
                                  "他の項目も起動メニューから選べます。"),
    "w_stage_reactos": _t("設定 ReactOS 預設開機項目…", "设置 ReactOS 默认启动项…", "Setting the ReactOS default boot entry…",
                          "ReactOS の既定起動項目を設定中…"),
    "w_reactos_patched": _t("已將 ReactOS 預設開機項目設為 {entry}", "已将 ReactOS 默认启动项设为 {entry}",
                            "ReactOS default boot entry set to {entry}", "ReactOS の既定起動項目を {entry} に設定しました"),
    "w_reactos_patch_fail": _t("無法修改 ReactOS 預設開機項目 (USB 仍可開機，請在選單手動選 RAM 磁碟項目)：{e}",
                               "无法修改 ReactOS 默认启动项 (U 盘仍可启动，请在菜单中手动选择 RAM 磁盘项)：{e}",
                               "Couldn't change the ReactOS default boot entry (the drive still boots; pick the RAM disk "
                               "entry in the menu): {e}",
                               "ReactOS の既定起動項目を変更できませんでした（起動は可能です。メニューで RAM ディスク項目を選んでください）：{e}"),
    "ro_no_default": _t("freeldr.ini 中找不到 DefaultOS 設定", "freeldr.ini 中找不到 DefaultOS 设置",
                        "No DefaultOS setting in freeldr.ini", "freeldr.ini に DefaultOS の設定がありません"),
    "ro_no_room": _t("freeldr.ini 沒有足夠空間可在原大小內修改", "freeldr.ini 没有足够空间在原大小内修改",
                     "Not enough room to change freeldr.ini without changing its size",
                     "freeldr.ini をサイズを変えずに変更する余地がありません"),
    "ro_mismatch": _t("USB 上的 freeldr.ini 與映像檔不符", "U 盘上的 freeldr.ini 与镜像文件不符",
                      "freeldr.ini on the USB drive doesn't match the image", "USB 上の freeldr.ini がイメージと一致しません"),
    "ro_verify_fail": _t("寫入後讀回不一致", "写入后读回不一致", "Read-back after writing didn't match",
                         "書き込み後の読み戻しが一致しません"),

    # ------------------------------------------------------------ Persistence
    "p_unsupported": _t("此映像不支援建立 Persistence", "此镜像不支持创建 Persistence",
                        "This image does not support a persistence partition",
                        "このイメージは Persistence 領域に対応していません"),
    "p_need_mke2fs": _t("建立 Persistence 需要 mke2fs，請先安裝 e2fsprogs (brew install e2fsprogs)",
                        "创建 Persistence 需要 mke2fs，请先安装 e2fsprogs (brew install e2fsprogs)",
                        "mke2fs is required for persistence; install e2fsprogs first (brew install e2fsprogs)",
                        "Persistence には mke2fs が必要です。先に e2fsprogs をインストールしてください (brew install e2fsprogs)"),
    "p_sector": _t("Persistence 只支援 512 bytes 磁區的 USB", "Persistence 只支持 512 bytes 扇区的 U 盘",
                   "Persistence is only supported on drives with 512-byte sectors",
                   "Persistence は 512 バイトセクタの USB のみ対応しています"),
    "p_no_table": _t("映像沒有可修改的分割表", "镜像没有可修改的分区表", "The image has no editable partition table",
                     "イメージに編集可能なパーティションテーブルがありません"),
    "p_no_space": _t("USB 剩餘空間不足以建立 Persistence (剩 {free}，至少需要 {need})",
                     "U 盘剩余空间不足以创建 Persistence (剩 {free}，至少需要 {need})",
                     "Not enough free space for persistence ({free} free, need at least {need})",
                     "Persistence を作成する空き容量が不足しています（空き {free}、最低 {need} 必要）"),
    "p_mbr_full": _t("分割表已沒有空位可新增分割區", "分区表已没有空位可新增分区",
                     "No free slot left in the partition table", "パーティションテーブルに空きスロットがありません"),
    "p_gpt_crc": _t("GPT 分割表校驗碼錯誤，無法安全修改", "GPT 分区表校验码错误，无法安全修改",
                    "GPT checksum mismatch; cannot safely modify it", "GPT のチェックサムが一致しないため、安全に変更できません"),
    "p_plan": _t("Persistence 分割區：起點 {start}，大小 {size}，標籤 {label}",
                 "Persistence 分区：起点 {start}，大小 {size}，卷标 {label}",
                 "Persistence partition: start {start}, size {size}, label {label}",
                 "Persistence 領域: 開始 {start}、サイズ {size}、ラベル {label}"),
    "p_mkfs": _t("建立 ext4 檔案系統 ({label})…", "创建 ext4 文件系统 ({label})…", "Creating ext4 file system ({label})…",
                 "ext4 ファイルシステムを作成中 ({label})…"),
    "p_mkfs_fail": _t("mke2fs 失敗: {err}", "mke2fs 失败：{err}", "mke2fs failed: {err}", "mke2fs に失敗しました: {err}"),
    "p_copied": _t("已寫入檔案系統資料 {size}", "已写入文件系统数据 {size}", "Wrote {size} of file system data",
                   "ファイルシステムデータ {size} を書き込みました"),
    "p_verify_fail": _t("寫入分割表後讀回找不到新分割區", "写入分区表后读回找不到新分区",
                        "The new partition is missing after writing the partition table",
                        "パーティションテーブル書き込み後に新しいパーティションが見つかりません"),
    "p_done": _t("✅ Persistence 分割區 ({label}) 建立完成", "✅ Persistence 分区 ({label}) 创建完成",
                 "✅ Persistence partition ({label}) created", "✅ Persistence 領域 ({label}) を作成しました"),

    # ------------------------------------------------------------ system.py
    "s_cmd_failed": _t("指令失敗: {cmd}\n{msg}", "命令失败：{cmd}\n{msg}", "Command failed: {cmd}\n{msg}",
                       "コマンドが失敗しました: {cmd}\n{msg}"),
    "s_unknown_device": _t("未知裝置", "未知设备", "Unknown device", "不明なデバイス"),
    "s_unmount_fail": _t("無法卸載 {disk}，請關閉正在使用 USB 的程式 (Finder 視窗、終端機…) 後再試。\n{msg}",
                         "无法卸载 {disk}，请关闭正在使用 U 盘的程序 (访达窗口、终端…) 后再试。\n{msg}",
                         "Cannot unmount {disk}. Close apps using the drive (Finder windows, Terminal…) and retry.\n{msg}",
                         "{disk} をアンマウントできません。USB を使用中のアプリ（Finder、ターミナルなど）を閉じて再試行してください。\n{msg}"),
    "s_host_app": _t("本程式 (或啟動它的終端機)", "本程序 (或启动它的终端)", "this app (or the terminal that launched it)",
                     "このアプリ（または起動したターミナル）"),
}


def tr(key: str, **kw) -> str:
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_current) or entry["en"]
    return text.format(**kw) if kw else text


def current() -> str:
    return _current


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "en"


def detect_system_language() -> str:
    """依 macOS 偏好語言決定預設語系。"""
    names: list[str] = []
    try:
        from PyQt6.QtCore import QLocale
        names += [n.replace("-", "_") for n in QLocale.system().uiLanguages()]
    except Exception:
        pass
    try:
        loc = locale.getlocale()[0]
        if loc:
            names.append(loc)
    except Exception:
        pass
    for n in names:
        low = n.lower()
        if low.startswith("zh"):
            if any(t in low for t in ("hant", "_tw", "_hk", "_mo")):
                return "zh_TW"
            return "zh_CN"
        if low.startswith("ja"):
            return "ja"
        if low.startswith("en"):
            return "en"
    return "en"
