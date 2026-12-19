# Power Monitor

**言語を選択して移動してください：**

[简体中文](README.md) | [English](README.en.md) | **日本語** | [한국어](README.ko.md) | [Español](README.es.md)

**HP OMEN** ノートPC向けに開発された Windows 用リアルタイム電力 / バッテリーモニターです。

[プリビルド版をダウンロード（Releases）](https://github.com/sunkaiwei-powershell/PowerMonitor/releases)

## 背景

本プロジェクトは当初、**HP OMEN 16-am0xxx（i9-14900HX + RTX 5060）** 向けに、アダプター入力、バッテリーの充放電、CPU/GPU/メモリ/ストレージ/プラットフォームの電力を確認するために開発されました。その後汎用化し、他社製ノートPCでも動作する可能性がありますが、センサーの可用性は機種とドライバーに依存します。

OMEN は HP の商標です。本プロジェクトは HP と提携していません。

## 機能

- アダプター → マザーボード：入力電力/電流の推定、システム全体の消費電力、定格に対する割合
- バッテリー：電圧、電流、電力、残量、健全性、サイクル数、残り時間/満充電時間
- CPU：パッケージ電力、温度、周波数、電圧、負荷、等価電流
- GPU：NVIDIA の電力/温度/負荷/VRAM/周波数。AMD/Intel は LHM が公開するセンサーを利用
- メモリ/ストレージ：使用率、周波数、温度、読み書き速度、空き容量
- プラットフォームその他：メモリ/ストレージ/PCH/画面/ファンなどの残余電力
- リアルタイム電力/電流グラフ（60/120/300 秒）
- バッテリー CSV 診断ログ
- Dell DDV WMI バッテリー電流（対応機種のみ）
- デモモード：`python main.py --demo`

## 重要な注意事項

1. **アダプター入力電力/電流はハードウェアセンサーの実測値ではありません。** CPU + GPU + プラットフォームその他 + バッテリー充電電力から推定し、アダプター電圧で換算しています。UI では「推定」と表示されます。
2. **バッテリー電流**は EC/ACPI の ChargeRate/DischargeRate または Dell DDV WMI を優先します。利用できない場合は残量変化率から推定し、安定まで約 45–60 秒かかります。一部機種（一部の HP など）では EC が電流を報告せず、満充電/未充放電時に 0 と表示されることがあります。
3. **電量計はドリフトすることがあります。** 100% → 92% のようなジャンプは、実際に 8% のエネルギーが失われたとは限りません。電圧、電流、電力、OS のバッテリーレポートと合わせて判断してください。
4. **CPU の温度/周波数/電圧などの完全なセンサーは通常管理者権限が必要です。** 制限モードでは一部のみ取得できます。
5. メモリ/ストレージ/PCH には公開された瞬間電力インターフェースがありません。使用率/温度を表示し、電力は「プラットフォームその他」にまとめています。
6. コンシューマー向け NVIDIA ドライバーは GPU 電圧/電流を公開していません。GPU 電力は NVML から取得します。
7. アダプターの定格電力/電圧は設定で変更できます。既定値は 230W / 19.5V で、推定にのみ使用します。

## 動作環境

- Windows 10/11
- Python 3.10+
- .NET Framework 4.8（LibreHardwareMonitorLib が必要）
- 完全な CPU センサーを読むには管理者権限を推奨

## インストールと実行

```powershell
pip install -r requirements.txt
python main.py
```

デモモード：

```powershell
python main.py --demo
```

## ダウンロード / Releases

プリビルド版 EXE は [Releases](https://github.com/sunkaiwei-powershell/PowerMonitor/releases) ページにあります。  
まだビルドがない場合は、ソースから実行するか、ご自身でビルドしてください。

## ビルド

```powershell
pip install -r requirements-dev.txt
python build.py --no-uac
# または python build.py（管理者権限を要求する exe を生成）
```

出力は `dist/PowerMonitor.exe` です。

## マルチプラットフォームビルド

- Windows：`python build.py --no-uac`（または `python build.py` で管理者権限を要求）
- Linux：`bash build_deb.sh`（WSL / Debian / Ubuntu）
- macOS：`bash build_macos.sh`

Linux/macOS は psutil / RAPL / sysfs / NVML の限定バックエンドを使用し、Windows は完全なセンサーバックエンドを提供します。詳細は [PACKAGING.md](PACKAGING.md) を参照してください。

## 診断ログ

アプリ内で「診断」→「記録開始」をクリックすると、次の場所にログが書き出されます：

`%USERPROFILE%\Documents\PowerMonitorLogs`

ヘッドレス記録：

```powershell
python live_monitor.py --duration 1800
```

CSV には AC 状態、バッテリー電圧/電流/電力、CPU/GPU 電力、システム全体/アダプター推定電力などが含まれ、「アダプターを接続しているのにバッテリーが減る」といった問題の調査に使えます。

## ディレクトリ構成

```text
main.py                 エントリーポイント
build.py                PyInstaller ビルド
live_monitor.py         ヘッドレス診断ログ
power_monitor/
  sensors.py            ハードウェア/バッテリー/電力取得
  ui.py                 メイン画面
  widgets.py            カスタムウィジェット
  theme.py              テーマ
  diagnostics.py        CSV ログ
  worker.py             Qt 取得スレッド
assets/                 アイコン
lib/                    LibreHardwareMonitorLib / HidSharp
tools/make_icon.py      アイコン生成（開発補助）
```

## サードパーティ製コンポーネント

- LibreHardwareMonitorLib 0.9.3 — MPL-2.0
- HidSharp 2.1.0 — Apache-2.0
- PySide6 — LGPL-3.0
- pyqtgraph — MIT
- psutil — BSD-3-Clause
- pywin32 — PSF
- nvidia-ml-py — BSD-3-Clause
- pythonnet — MIT

詳細は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。

## プライバシー

本アプリはネットワーク接続やデータ送信を行いません。ログとスクリーンショットはすべてローカルに保存されます。

## お問い合わせ

問題や質問は **2409172545@qq.com**（QQ メール）までご連絡ください。
