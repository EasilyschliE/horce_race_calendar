# JRAカレンダー改善 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 手元PDFを検証付きで整形し、検索ボタン方式の新画面と3案のローテーション図を実装する。

**Architecture:** Streamlitを継続し、検索・取り込み・計画データ・表示を分離する。フォーム送信時だけ検索し、結果IDをセッションに保持する。レース枠と分岐図は共通の色定義からHTML/CSSを生成し、ブラウザで常時計算するグラフエンジンは使用しない。

**Tech Stack:** Python 3.11、Streamlit、pandas、PDF抽出ライブラリ、unittest、ブラウザでの画面検証。追加のPDF依存は抽出検証後に固定する。

**Spec:** ../specs/2026-11-25-calendar-redesign-design.md

## Global Constraints

- Webサイトのスクレイピングや自動ダウンロードは行わない。
- 元のPDF・CSVは変更しない。移動済みの2026年CSVを復元・削除しない。
- 条件変更中は検索せず、検索ボタン押下時に反映する。
- 検索結果は1ページ20件、ローテーションは最大3案。
- JRAゼッケン由来の格別配色、芝／ダートの帯、牝馬限定のピンク文字を併用する。
- 未確認データを推測して公開用CSVに混ぜない。
- スマホ幅360pxで主要操作を行えるようにする。
- 説明文は操作・条件・結果を具体的に書き、キャッチコピーを追加しない。

## Review Focus

1. PDFの文字化け・結合セル・脚注による条件継承ミスを取り込み検証で検出する。
2. 移動済みCSVと生成CSVが同じレースを含んでも、重複や無言の上書きを起こさない。
3. 編集中の検索条件が、ページ送りや計画操作で勝手に適用されない。
4. 年越しと土日差を含む間隔計算、置換後の逆転、読み込んだJSONの不正データを拒否する。
5. 長いレース名、暗い背景とピンク文字、深緑と芝表示が重なっても読めるようにする。

## ファイル構成

- app/race_data.py: CSV読み込み、ID、データ検証、条件検索。
- app/import_pdf.py: ローカルPDF取り込みCLI、原本照合用レポート。
- app/text_to_csv.py: UTF-8ファイル／標準入力を受け付けるCLIに変更。
- app/rotation.py: 計画編集、間隔計算、JSON保存・読み込み。
- app/presentation.py: 色の選択、HTMLエスケープ、レースカードと分岐図。
- app/styles.css: 画面共通の余白、配色、レスポンシブ配置。
- app/app.py: 検索フォーム、ページ切り替え、計画編集の画面構成。
- tests/: 取り込み・検索・計画・表示・Streamlit操作の回帰テスト。
- data/generated/: 検証済み月別CSV。入力PDFとは分離する。
- output/import/: 元ファイル／ページ付き取り込み結果・要確認行。
- README.md: 起動、変換、保存、収録データの制約。

## Task 1: データ読込と検索の分離

**Files:** app/race_data.py、tests/test_race_data.py、データ入力設定。

**Interfaces:** `load_races(paths: list[Path]) -> DataFrame`、`search_races(data: DataFrame, filters: dict) -> DataFrame`、`race_id(date: str, location: str, race_num: int) -> str`。

- [ ] 重複、日付不正、空値、移動済みCSV、全既存フィルタ、レース名検索のテストを書く。複数ファイルの同一IDで内容が異なる場合は明示的なエラーを期待する。
- [ ] `python -m unittest discover -s tests -p test_race_data.py` で未実装による失敗を確認する。
- [ ] 日付・数値を正規化し、元ファイルを含む検証エラーを返す。入力パスを明示し、フォルダ全体の無条件再帰読み込みを避ける。
- [ ] 同コマンドで成功を確認し、変更ファイルだけをコミットする。

## Task 2: PDFと貼り付けテキストの整形

**Files:** app/import_pdf.py、app/text_to_csv.py、tests/test_import.py、docker/requirements.txt。

**Interfaces:** `extract_program(path: Path) -> tuple[list[dict], list[dict]]`（レコードと問題一覧）、`validate_program(records: list[dict]) -> list[dict]`。CLIは `python app/import_pdf.py --input <folder> --output data/generated --report output/import`。

- [ ] 全19PDFの文字マップとページ構造を調査し、表ページを画像にして日付列・競走番号・条件・脚注を確認する。抽出方式の評価結果をレポートに残す。
- [ ] 原本で確認できた複数開催の代表行を期待値にするテストを書く。文字化け、牝馬限定、障害、特別／一般、脚注重量、欠番・重複、年度不一致を含める。
- [ ] `python -m unittest discover -s tests -p test_import.py` の失敗を確認する。
- [ ] 検証した文字対応と表座標を使って抽出する。OCRが必要ならローカルで実行し、未確認行を分離する。公開CSVは全検証通過後に一時ファイルから置換する。
- [ ] 貼り付けテキストCLIを `--input <file>` または標準入力対応にする。ソースコード編集を不要にし、既存CSVへの重複統合を検証する。
- [ ] 全19PDFを変換し、開催日ごとの件数と番号、元の表・脚注を照合する。未解決があればCSVへの混入を止め、ファイルとページを報告する。
- [ ] テスト成功と元ファイル未変更を確認し、変換処理・テスト・レポートをコミットする。

## Task 3: ローテーションの操作と保存

**Files:** app/rotation.py、tests/test_rotation.py。

**Interfaces:** `interval_label(previous: str, following: str) -> str`、`validate_plan(plan: dict) -> dict`、`import_plan(raw: bytes) -> dict`、`export_plan(plan: dict) -> bytes`。計画はversion、name、base、branches（nameとraces）を持ち、レースにはIDと表示用スナップショットを保持する。

- [ ] 翌週は連闘、同週は同週、月曜起算で空いた週数を中N週とするテストを書く。年越し、曜日差、同日・逆順、3案超過、不正JSON、保存往復も含める。
- [ ] `python -m unittest discover -s tests -p test_rotation.py` の失敗を確認する。
- [ ] 追加・置換・削除・複製後に計画全体を検証する。JSONは1MBまで、文字列型・ID・日付順を検証し、実行可能な内容を扱わない。
- [ ] テスト成功を確認しコミットする。

## Task 4: 画面全面刷新とレースカード

**Files:** app/app.py、app/presentation.py、app/styles.css、tests/test_presentation.py、tests/test_app.py。

**Interfaces:** `race_style(race: dict) -> dict`、`render_race_card(race: dict) -> str`。検索結果IDと適用済み条件をsession_stateに保存する。

- [ ] G1/G2/G3/L/特別/一般/不明、ダービーと他クラシック、牝馬限定、芝・ダート併用、HTML文字のエスケープをテストする。
- [ ] StreamlitのAppTestで初回未検索、送信後の結果、条件編集中の結果維持、20件単位のページ送り、空結果をテストする。
- [ ] 各テストの失敗を確認する。
- [ ] UI/UXの設計指針を参照して共通スタイルを定義する。上部ナビ、本文内の検索フォーム、詳細条件の折り畳み、結果カード／PC表、基準レース設定を実装する。
- [ ] 条件入力中に検索関数を呼ばない。表示対象ページのカードのみ生成し、検索後に条件欄を折り畳めるようにする。
- [ ] テスト成功、360pxとPC幅での画面確認、通常文字4.5:1以上のコントラスト確認後にコミットする。

## Task 5: 分岐図と計画編集画面

**Files:** app/presentation.py、app/app.py、app/styles.css、tests/test_app.py、tests/test_presentation.py。

**Interfaces:** `render_rotation(plan: dict) -> str`。Task 3の検証と保存APIを使用する。

- [ ] 基準レースから3案への分岐、間隔ラベル、長い名前、データから消えたIDの表示をテストする。編集操作後に他案が維持されることも検証する。
- [ ] テストの失敗を確認する。
- [ ] PCは共通基準から右へ3行、スマホは案切り替えと縦の接続を実装する。SVGまたはCSSで矢印と間隔を表示し、同じ情報をテキストでも読めるようにする。
- [ ] 次走候補の検索・追加・置換・削除・案複製と名称変更、JSONダウンロード・読み込みを接続する。基準変更で未保存計画を暗黙に失わないようにする。
- [ ] ブラウザで3案編集から保存・読み戻しまで確認し、スマホで重なりとページ全体の横はみ出しがないことを確認する。
- [ ] テスト成功を確認しコミットする。

## Task 6: 統合検証と操作手順

**Files:** README.md、docker/requirements.txt、必要な起動設定。

- [ ] 実環境で使用した依存関係と起動コマンドを固定し、PDF変換・検索・保存の操作手順を書く。
- [ ] `python -m unittest discover -s tests` と `python -m compileall app`、`git diff --check` を実行する。
- [ ] アプリを起動し、収録期間、検索、ページ送り、計画編集、保存往復、PC・スマホ表示を確認する。
- [ ] 原本PDFとユーザー移動済みCSVの保全、全19PDFの処理状況を最終確認する。
- [ ] 再実行と描画件数の削減結果を報告し、スマホ実機の発熱は未測定なら明示する。
- [ ] 仕様と差分をレビューし、未達があれば完了とせず具体的に記録する。

## 実行方法

このチャットで順番に実装する方法を推奨する。PDFで確定するデータ構造を検索とローテーションが共有するため、同じ担当で続けて整合性を確認しやすい。実装開始前に本計画のレビューを行う。

## 実行結果（2026年11月26日）

Task 1〜6の実装を完了。工程チェック欄は当初の手順を保持し、実施した検証と制約は [検証記録](../../verification-2026-11-26.md) に集約した。第2回阪神の追加を反映し、19PDF・1,488競走を取り込んだ。画面操作の複製・置換・削除はAppTest、検索・追加・保存復元と360px表示はChromeで検証した。
