# BootMaker

[繁體中文](ReadMe.md) | [English](README.en.md) | **日本語**

**Live OS USB 作成ツール**：Mac（または Windows）で Linux などの Live OS イメージを USB メモリに書き込みます。どのパソコンでもその USB から直接起動でき、内蔵ディスクへのインストールは不要です。

Python + PyQt6 の GUI アプリです。**UEFI** と**レガシー BIOS** の両方で起動でき、書き込み後は読み戻して検証します。**Persistence 領域**も作成できるので、Live OS の設定・インストールしたアプリ・ファイルを再起動後も残せます。

UI 言語：繁體中文、简体中文、English、日本語。初期設定ではシステムの言語に合わせます。ウィンドウ右上で切り替えると、その設定を記憶します。

公式サイト：<https://siomue.com/#/>

**WinPE Live USB**（Windows ADK で作成した WinPE、Hiren's BootCD PE など）も作成でき、Windows のメンテナンスツールやレスキューツールを USB から直接起動できます。

**ReactOS**（オープンソースの Windows 互換 OS）の Live USB と、レトロゲームを遊べる **Batocera** も作成できます。

> **Windows インストール USB** を作成するには、姉妹プロジェクトの winUSBCreator を使ってください。Windows インストール ISO を選ぶと、BootMaker が winUSBCreator を使うよう案内します。

## ダウンロード

[Releases](../../releases) からダウンロードできます。

| プラットフォーム | ファイル |
|---|---|
| macOS (Apple Silicon) | `BootMaker-<バージョン>-macOS-arm64.dmg`。BootMaker を「アプリケーション」フォルダにドラッグします |
| Windows 10 / 11 (x64) | `BootMaker-<バージョン>-Windows-x64.exe`。そのまま実行します（管理者権限を求められます） |

> Windows 版は mke2fs がないため、現在 Persistence 領域を作成できません。それ以外の機能は Mac 版と同じです。

## 機能

| 機能 | 内容 |
|---|---|
| 対応形式 | WinPE ISO（自動でファイルコピー方式に切り替え）、`.iso`（isohybrid）、`.img` / `.raw` ディスクイメージ、圧縮形式の `.img.gz` / `.xz` / `.bz2` / `.zst` / `.zip`（展開しながら書き込みます） |
| イメージ解析 | MBR / GPT / ISO9660 / El Torito を Python だけで読み取るので、マウントは不要です。ディストリビューション名、BIOS / UEFI で起動できるか、EFI アーキテクチャ、Persistence に対応しているかを表示します |
| 誤操作の防止 | CD 専用の ISO（isohybrid でも WinPE でもないもの）と Windows インストール ISO は USB から起動できないため、選んだ時点で受け付けません。システムディスクと内蔵ディスクは一覧に表示されません |
| SHA-256 チェック | イメージと同じフォルダにある `SHA256SUMS`・`*.sha256`・Fedora の `CHECKSUM` などを自動で読み込みます。公式の値を貼り付けて比較することもできます |
| 書き込み | macOS 標準の `authopen` を使うので、管理者認証は **1 回** だけです。`/dev/rdiskN` に直接書き込み、速度と残り時間を表示します。いつでもキャンセルできます |
| 読み戻し検証 | 書き込み後にイメージ全体を読み戻して SHA-256 を比較し、故障した USB や偽容量の USB を見つけます |
| Persistence | イメージの後ろの空き領域に ext4 パーティションを追加します（MBR と GPT の両方に対応）。Ubuntu / Mint / Pop!_OS など casper 系はラベル `writable` を使います。Debian Live / Kali など live-boot 系はラベル `persistence` を使い、`persistence.conf` も作成します |
| Live OS を入手 | 主要な Live OS（デスクトップ、ゲーム、セキュリティ、レスキュー、軽量）の公式ダウンロードページをメニューにまとめています。★ は Persistence に対応しているものです |
| WinPE Live USB | MBR + FAT32 でフォーマットし、ISO 内のファイルをコピーします。UEFI は `EFI/BOOT/bootx64.efi` を直接読み込み（セキュアブート対応）、レガシー BIOS は GRUB2 経由で `bootmgr` を読み込みます。UDF のみの ISO にも対応しています |
| USB の初期化 | 使い終わった Live USB を消去し、ワンクリックで通常の exFAT USB に戻します |

## 仕組み

| 手順 | 方法 |
|---|---|
| 起動できる理由 | 最近の Linux Live ISO はほぼすべて **isohybrid** です。1 つのファイルが CD イメージであると同時に、MBR/GPT パーティションテーブル・BIOS ブートコード・EFI システムパーティションを含むディスクイメージでもあります。これをバイト単位でそのまま USB に書き込むと、UEFI とレガシー BIOS の両方で起動できます |
| デバイスへのアクセス | `diskutil unmountDisk` でアンマウントしてから、`/usr/libexec/authopen -stdoutpipe` で `/dev/rdiskN` を開きます。認証が済むとファイルディスクリプタが UNIX ソケット経由で BootMaker に渡され、それ以降の読み書きはすべて BootMaker 内で行います |
| 書き込み | 4 MiB 単位で順に書き込みます。古いバックアップ GPT が残っていると一部のシステムが誤認識するため、最初に USB の最後の 1 MiB を消去します |
| Persistence のパーティションテーブル | MBR の場合は、空いているエントリに 0x83 のパーティションを追加します。GPT の場合、ISO のバックアップ GPT はディスクの末尾ではなくイメージの末尾にあります。そこでバックアップ GPT をディスクの末尾に作り直し、使用可能な範囲を広げ、保護 MBR を更新して CRC32 を再計算します |
| Persistence のファイルシステム | `mke2fs` でまず手元に ext4 の**スパースファイル**を作り、データのある部分だけを USB に書き込みます。そのため 32 GB の領域でも書き込みは数百 MB で済みます。パーティションテーブルは最後に書き込みます |

## WinPE Live USB

WinPE ISO はたいてい CD 専用（isohybrid ではない）なので、そのままバイト単位で USB に書き込んでも起動しません。そこで BootMaker は WinPE を検出すると（ルートに `bootmgr` + `boot/BCD` または `EFI/Microsoft/Boot/BCD` があり、`sources/install.wim` がない場合）、自動でファイルコピー方式に切り替えます。

| 手順 | 方法 |
|---|---|
| 検出 | ISO9660 / Joliet は直接読み取ります。UDF のみの ISO（Windows の `oscdimg -u2`）は読み取り専用でマウントしてから確認します |
| フォーマット | macOS：`diskutil eraseDisk FAT32 WINPE MBRFormat`。Windows：`diskpart` でアクティブな FAT32 パーティションを作成します。diskpart は 32 GB を超える FAT32 ボリュームを作れないため、それより大きい USB では先頭の 32 GB だけを使います |
| UEFI 起動 | ファームウェアが FAT32 から `EFI/BOOT/bootx64.efi` を直接読み込みます（Microsoft 署名済みなのでセキュアブートでも起動できます） |
| レガシー BIOS 起動 | MBR に GRUB2 のブートコードを、パーティション前の 1 MiB の隙間に core.img を書き込みます。既存のパーティションテーブルはそのままで、アクティブフラグだけを設定します。起動時に GRUB が `/winusb.tag` で USB のパーティションを見つけ、`ntldr /bootmgr` で Windows ブートマネージャーに制御を渡します |
| コピー | ISO を読み取り専用でマウントし、ファイルを 1 つずつ USB にコピーします（1 ファイルあたり FAT32 の上限 4 GB まで） |

起動方法は通常の Live USB と同じで、起動メニューで「UEFI: <USB 名>」または「USB HDD: <USB 名>」を選びます。WinPE はファイルコピー方式のため、ドライブ全体の読み戻し検証と Persistence には対応していません。

## Batocera（レトロゲーム）

Batocera は起動するとすぐにゲームメニューが使えるレトロゲームエミュレーター OS です。公式イメージ `batocera-<ボード>-<バージョン>-<日付>.img.gz`（<https://batocera.org/download>）は完全なディスクイメージで、BootMaker は展開しながらバイト単位で書き込むため、事前に解凍する必要はありません。

| 項目 | 説明 |
|---|---|
| 認識 | ラベルが `BATOCERA` で `batocera-boot.conf` を含む FAT32 パーティション。ボードは `boot/batocera.board` またはファイル名から判断します |
| 起動 | PC 版（x86_64）はレガシー BIOS（syslinux）と UEFI（`EFI/BOOT/BOOTX64.EFI`、`BOOTIA32.EFI`）で起動します。FAT パーティションの種類が ESP ではなく Basic Data のため、BootMaker は FAT の中身を読んで UEFI 対応を判断します |
| セキュアブート | 対応しています。初回起動時に MokManager が表示されたら「Enroll key from disk」を選び、USB のルートにある `ENROLL_THIS_KEY_IN_MOKMANAGER_batocera.cer` を登録するか、ファームウェア設定でセキュアブートを無効にしてください |
| 保存領域 | Persistence なしでゲーム・セーブデータ・設定が保持されます。2 番目のパーティション `SHARE`（ext4）は初回起動時に USB 全体へ自動拡張されます（`autoresize=true`） |
| ゲームの追加 | SHARE は ext4 のため Mac / Windows からは直接書き込めません。起動後にネットワーク共有 `\\BATOCERA\share` へ ROM と BIOS をコピーするか、Batocera のファイルマネージャー (F1) で別の USB から取り込んでください |
| USB の容量 | .gz は展開後のサイズが分からないため、BootMaker は GPT から必要な容量を求めます（現在の x86_64 版は約 11.3 GB）。16 GB 以上の USB が必要で、容量が足りない場合は書き込み前に止めます |
| 他のボード | Raspberry Pi（bcm2711 / bcm2712）や携帯ゲーム機などのイメージはその機器でのみ起動し、BootMaker がその旨を表示します。SD カードへの書き込み方法は同じです |

## ReactOS Live USB

公式の ReactOS ISO（<https://reactos.org/download/>）は isohybrid イメージなので、通常のバイト単位の書き込みで作成します。ルートに `freeldr.ini`・`loader/`・`reactos/` があれば ReactOS として認識します。

| 項目 | 説明 |
|---|---|
| 起動モード | **レガシー BIOS のみ**。ReactOS にはまだ UEFI ブートローダーがありません。UEFI PC ではファームウェア設定で CSM / Legacy を有効にしてください |
| USB 3.0 の問題 | ReactOS には USB 3.0 (xHCI) ドライバーがありません。FreeLoader は BIOS 経由で USB を読めますが、カーネルに切り替わると起動ディスクが見つからず `STOP 0x0000007B` で停止します |
| RAM ディスクモード | 0.4.16 以降の ISO には、システム全体を先にメモリへ読み込む `LiveImg_RamDisk` 項目があり、カーネルが USB にアクセスする必要がなくなります。オプション「ReactOS：既定で RAM ディスクから起動」（既定でオン）を選ぶと、書き込みと検証の後に USB 上の `freeldr.ini` の `DefaultOS` をこの項目に変更します（ファイル長を変えずにその場で変更し、増えた文字数はコメント行から削ります）。他の項目も起動メニューから選べます。メモリが約 1 GB 以上必要です |
| 旧バージョン | 0.4.15 以前には RAM ディスク項目がなく、USB 2.0 (EHCI) ポートからのみ起動できます。0.4.16 以降をお使いください |

QEMU で検証済み：0.4.15 と 0.4.16 はどちらも EHCI でデスクトップまで起動します。xHCI では既定の項目が 0x7B で停止し、RAM ディスク項目ならデスクトップまで起動します。ReactOS は Persistence に対応していません。

## インストール（ソースから実行）

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 任意：Persistence を作成するには mke2fs が必要です（アプリ内のボタンでもインストールできます）
brew install e2fsprogs
```

## 実行

```bash
./run.sh
# または
.venv/bin/python main.py [イメージのパス]
```

1. Live OS イメージを選択するか、ウィンドウにドラッグします。どれを使うか迷ったら「Live OS を入手…」を押してください。
2. （推奨）「SHA-256 を確認」を押して、ダウンロードが完全か確認します。
3. USB メモリを挿して選択します（**中のデータはすべて消去されます**）。
4. 必要なら「Persistence 領域を作成」にチェックを入れ、サイズを指定します（0 = 残り全部）。
5. 「作成開始」を押し、macOS の認証ダイアログで管理者パスワードを 1 回入力します。

## Live USB から起動する

USB を PC に挿し、電源を入れた直後に **F12 / F11 / F8 / Esc / F2**（メーカーによって異なります）を押して起動メニューを開き、この USB を選びます。

- 新しい PC（UEFI）：**「UEFI: <USB 名>」**を選びます。起動しない場合は、BIOS 設定でセキュアブートを無効にしてからもう一度試してください（Ubuntu・Fedora・Debian など主要なディストリビューションはセキュアブートに対応しています）。
- 古い PC / CSM モード：**「USB HDD: <USB 名>」**を選びます。
- Intel Mac：**Option (⌥)** キーを押しながら起動します（Apple Silicon Mac では x86 の Live OS は起動できません）。

### Persistence を有効にする

| ディストリビューション | 方法 |
|---|---|
| Kali Linux | 起動メニューで **Live USB Persistence** を選びます |
| Ubuntu / Mint / Pop!_OS など（casper） | 起動メニューで `e`（GRUB）または `Tab`（isolinux）を押し、`linux` の行の末尾に `persistent` を追加してから F10 で起動します |
| Debian Live など（live-boot） | 上と同じ手順で、カーネルパラメータの末尾に `persistence` を追加します |

Fedora Live は Persistence に対応していません。Tails では内蔵の Persistent Storage 機能を使ってください。

## 重要：権限について

- USB への書き込みには管理者の認証が必要です。作成のたびに macOS の認証ダイアログが **1 回** 表示されます。
- `Operation not permitted` と表示された場合は、macOS のプライバシー保護によって raw デバイスへのアクセスがブロックされています。「システム設定 › プライバシーとセキュリティ › フルディスクアクセス」で、BootMaker を動かしているアプリを許可してください。パッケージ版なら **BootMaker** 自体、ソースから実行している場合はターミナル・iTerm・Visual Studio Code などです。許可したら ⌘Q でそのアプリを完全に終了し、開き直してもう一度試してください。
- 書き込み後に macOS が「挿入したディスクは、このコンピュータで読み取れないディスクでした」と表示することがあります。Linux の ISO9660 / ext4 パーティションを macOS が読めないためで、USB 自体に問題はありません。「取り出す」を押してください。

## 制限事項

- イメージは isohybrid ISO かディスクイメージである必要があります。CD/DVD 専用の ISO は使えません。
- Persistence には、パーティションテーブルのある非圧縮イメージと、512 バイトセクタの USB が必要です。起動パラメータは手動で追加する必要があります（上の表を参照）。
- `.zst` を読み込むには、Python 3.14 以上か `zstd` コマンドが必要です。
- WinPE をレガシー BIOS で起動するには、ISO のルートに `bootmgr` と `boot/BCD` があり、USB が 512 バイトセクタである必要があります。条件を満たさない場合は UEFI でのみ起動します。WinPE 内の 1 ファイルは 4 GB を超えられません。
- ReactOS はレガシー BIOS でのみ起動します。USB 3.0 の PC では 0.4.16 以降の RAM ディスクモードが必要です。

## Windows 版について

- PowerShell の `Get-Disk` で USB / SD ディスクを一覧表示します。起動ディスクとシステムディスクは自動的に除外されます。
- 書き込み前に `diskpart clean` でパーティションテーブルを消去し、Windows にディスク上のボリュームをすべてアンマウントさせます。そのうえで `\\.\PhysicalDriveN` に直接書き込み、`FSCTL_LOCK_VOLUME` でロックします。書き込みが終わると、Windows にパーティションテーブルを読み直させます。
- 管理者として実行する必要があります。パッケージ版の `BootMaker.exe` は自動で UAC を表示します。ソースから実行する場合は、「管理者として実行」で開いたターミナルを使ってください（`python main.py`）。
- 「USB を初期化」は `diskpart` で exFAT にフォーマットします。

## プロジェクト構成

```
main.py                  エントリポイント
bootmaker/splash.py      起動画面（最低 5 秒表示、進捗バーのアニメーション、実際のバージョン番号を表示）
bootmaker/winpe.py       WinPE のファイルコピー方式（ファイル一覧、GRUB によるレガシー BIOS ブートコード）
bootmaker/reactos.py     ReactOS の freeldr.ini 解析と既定起動項目の変更
bootmaker/batocera.py    Batocera イメージの認識（ボード、セキュアブート、内蔵の保存領域）
bootmaker/fat.py         読み取り専用の FAT12/16/32 リーダー（ディスクイメージ内の起動パーティション）
bootmaker/winplat.py     Windows 用の実装（Get-Disk / diskpart / 物理ディスクのロック）
bootmaker/assets/        起動画面の画像 splash.jpg、grub_boot.img / grub_core.img（WinPE のレガシー BIOS 起動用 GRUB2 イメージ）
bootmaker/gui.py         PyQt6 メインウィンドウ
bootmaker/worker.py      バックグラウンド処理（解析 / SHA-256 / 書き込み / 検証 / Persistence / 初期化）
bootmaker/image.py       イメージ解析：MBR / GPT / ISO9660 / El Torito / 展開ストリーム
bootmaker/rawdisk.py     raw デバイスへのアクセス（authopen によるファイルディスクリプタ取得、境界を揃えた読み書き）
bootmaker/persistence.py Persistence 領域（MBR / GPT の編集、ext4 スパースイメージの書き込み）
bootmaker/checksum.py    SHA-256 とチェックサムファイルの解析
bootmaker/catalog.py     「Live OS を入手」メニューの公式ダウンロードページ
bootmaker/system.py      ディスクの一覧 / アンマウント / 初期化（macOS は diskutil、Windows は winplat を呼び出し）、権限チェック
bootmaker/i18n.py        UI 文字列（zh_TW / zh_CN / en / ja）
tests/test_core.py       USB 不要のユニットテスト
tools/build_e2fsprogs.sh mke2fs をビルド（パッケージ用）
tools/build_bios_boot.sh GRUB イメージを再ビルド（brew install i686-elf-grub が必要）
tools/build_app.sh       .app と .dmg を作成
BootMaker.spec           PyInstaller の設定（macOS は .app / Windows は単一 .exe）
.github/workflows/       GitHub Actions のビルドワークフロー
```

## テスト

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

ユニットテストでは次の項目を確認します。

- WinPE の検出（ISO9660 と UDF のみの ISO）とレガシー BIOS ブートコード
- ReactOS の検出と freeldr.ini のその場での変更
- FAT の読み取りと Batocera の認識（.img.gz を含む）
- パーティションテーブルの解析と編集（編集後の GPT が有効かどうかを macOS の `hdiutil imageinfo` で確認）
- ISO9660 の読み取り
- 展開ストリーム
- チェックサムファイルの解析

`mke2fs` がある場合は、Persistence のエンドツーエンドテスト（`e2fsck` による検査を含む）も実行します。

## ビルドとリリース

### GitHub Actions：バージョンタグで自動リリース

[.github/workflows/build.yml](.github/workflows/build.yml) の手順：

```bash
# 1. bootmaker/__init__.py の __version__ を更新して（例：1.0.1）コミット
# 2. バージョンタグを作成してプッシュ
git tag v1.0.1
git push origin v1.0.1
```

`v*` タグをプッシュすると、次の処理が自動で実行されます。

1. **macOS**（Apple Silicon ランナー）：ユニットテスト → `mke2fs` をソースからビルドして Persistence のエンドツーエンドテスト → PyInstaller で `BootMaker.app` を作成して DMG にまとめる → `BOOTMAKER_SELFTEST` で自己テスト
2. **Windows**（x64 ランナー）：ユニットテスト → PyInstaller で管理者権限を求める単一の `BootMaker.exe` を作成 → 自己テスト
3. 両方が成功すると **GitHub Release** を作成し、`.dmg`、`.exe`、それぞれの `.sha256` を添付します

通常の push / PR ではビルドして Artifact をアップロードするだけで（30 日間保存）、Release は作成しません。タグのバージョンが `__version__` と違う場合は警告を出し、タグの方を使います。

macOS 用の任意の Secrets：`MACOS_CERTIFICATE`、`MACOS_CERTIFICATE_PASSWORD`、`MACOS_SIGNING_IDENTITY`、`APPLE_ID`、`APPLE_TEAM_ID`、`APPLE_APP_PASSWORD`。すべて設定すると Developer ID で署名・公証します。設定しない場合は ad-hoc 署名になります。

### ローカルでのビルド

```bash
.venv/bin/pip install -r requirements-build.txt
# macOS
PYTHON=.venv/bin/python tools/build_app.sh                    # mke2fs を同梱しない
PYTHON=.venv/bin/python BUILD_E2FSPROGS=1 tools/build_app.sh  # mke2fs を同梱（ソースからビルド）
BOOTMAKER_SELFTEST=1 dist/BootMaker.app/Contents/MacOS/BootMaker   # 自己テスト
# Windows
python -m PyInstaller --noconfirm --clean BootMaker.spec      # dist\BootMaker.exe を作成
```

ダウンロードした未署名のアプリが Gatekeeper にブロックされた場合は、`xattr -dr com.apple.quarantine /Applications/BootMaker.app` を実行してください。Windows の SmartScreen にブロックされた場合は「詳細情報 → 実行」を押してください。

## 言語の追加 / 翻訳の修正

UI の文字列はすべて [bootmaker/i18n.py](bootmaker/i18n.py) の `STRINGS` にあります。各項目は 繁體中文、简体中文、English、日本語 の順に並んでいます。

## ライセンスについて

`bootmaker/assets/grub_*.img` は改変していない GNU GRUB 2.12（GPLv3）からビルドしたものです。ソースコード：<https://www.gnu.org/software/grub/>

パッケージ版には、改変していない e2fsprogs（`mke2fs`、GPLv2）からビルドした実行ファイルを同梱しています。ソースコード：<https://e2fsprogs.sourceforge.net/>
