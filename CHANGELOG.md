# Changelog

## 0.5.0 — ベクトル検索（意味で検索）と Ollama — 2026-12-11
- ベクトルDB: SQLite 拡張 sqlite-vec（同じデータベースファイル内。バックアップ・復元にもそのまま含まれる）
- 検索データの作成場所を選択: このMac（fastembed・多言語モデル）／Ollama（bge-m3 など）／OpenRouter（text-embedding-3-small など）
- バックグラウンドで自動作成: 追加・編集・取り込み・ゴミ箱を検知し、変わったメモだけ再計算。モデルを変えると自動で作り直し
- ハイブリッド検索: 全文検索（BM25）と意味検索を RRF で統合。言い回しが違っても見つかり、結果に「意味が近い」を表示
- Ollama 対応: AIサービスとして接続（APIキー不要・ローカル）、モデル一覧、モデルの取得（ダウンロード）
- 安全策: OpenRouter で作る場合は確認が必要。プライバシー設定が「送信しない」なら外部へは送らない
- 設定 → 検索 に作成状況（進み具合・モデル・次元数・作り直し）、診断に検索データの状態
- CLI: `index status` / `index rebuild`、`search --mode`、`provider add ollama`、`provider pull`

## 0.4.0 — バックアップ・復元・設定の取り消し — 2026-12-11
- バックアップ: メモ・資料・設定・ユーザー・AIサービス接続を1つの ZIP に（SQLite オンラインバックアップで稼働中も整合）。チェックサム・整合性検査付き、権限600
- 自動バックアップ: 設定（毎日／毎週・保存期間）に従って作成し、古い自動バックアップを削除（最新1件は常に保持）
- 復元: 復元前に現在の状態を自動で退避してから置き換え。ファイルからの復元（アップロード）にも対応。改ざん・破損・不正なパスを含むファイルは拒否
- ナレッジの書き出し: カテゴリ別フォルダの Markdown（front matter 付き）＋元の資料を ZIP で
- 設定の取り消し: 履歴の任意の変更を「元に戻す」変更として記録（履歴は書き換えない）
- 機密設定（プロキシのパスワード）を暗号化して保存。旧バージョンの平文は起動時に自動で暗号化
- 診断: バックアップの鮮度・失敗を判定
- CLI: `backup create/list/download/delete`、`restore ID|FILE`、`export`、`config rollback`

## 0.3.0 — ナレッジと OpenRouter — 2026-12-11
- ナレッジ: メモの作成・編集・自動保存（⌘S／入力停止後／設定の間隔）・カテゴリ・タグ・Markdown 表示・ゴミ箱（復元・完全削除）
- 資料の取り込み: .md .txt .pdf .docx .html ほか（ドラッグ＆ドロップ可、25MBまで、Shift_JIS 自動判定、元ファイルを保存しダウンロード可）
- 全文検索: SQLite FTS5（trigram）で日本語対応。2文字の語は部分一致で補完。検索語のハイライト表示
- ホーム: ナレッジ検索ボックス、最近のメモ、AIサービスの状態
- OpenRouter 対応: APIキーを保存前に接続テスト（残り利用枠・利用額・モデル数）、既定モデル選択（料金・コンテキスト長・推奨表示）、接続テスト・解除
- APIキーは暗号化して保存（data/vault.key、権限600）。画面・API・ログ・エクスポートに出さない
- OpenAI 互換エンドポイントも同じ仕組みで登録可能（API・CLI）
- CLI: `note add/list/show/edit/delete/restore`、`search`、`import`、`provider add/list/test/set-model/set-key/remove`、`model list`
- TUI: 01 Search Knowledge で検索・最近のメモ表示
- 診断: 検索エンジン・AIサービスの状態を実測

## 0.2.0 — GUI（FLAGSHIP Liquid）と Mac 配布 — 2026-12-10
レビュー決定（チャット不要／Liquid Glass／SQLite／ワークスペース不要／Mac ブラウザ配布）を反映。
- GUI: Vite + React + TypeScript、Apple Liquid Glass デザインシステム（屈折・色収差・鏡面ハイライト・レンズ化するコントロール・バネアニメーション）
- 画面: ようこそ・セットアップウィザード（8ステップ）・ログイン・ホーム・設定センター（25カテゴリ、⌘F 横断検索、モード切替、推奨値、適用元、初期値に戻す、危険変更の確認シート、差分表示、変更履歴、書き出し・読み込み、Expert の JSON 表示）・システム診断（レポート書き出し）
- 外観設定（テーマ・Liquid Glass・透明度・アクセントカラー・文字サイズ・コントラスト・視覚効果）が即時に画面へ反映
- Core が GUI を同一オリジンで配信、CSP 等のセキュリティヘッダー
- GUI 用 Cookie セッション（HttpOnly・SameSite=Strict）と CSRF ガード
- 適用範囲から workspace を削除（system / user / device）
- `flagship chat` を削除（AIチャットはスコープ外）
- DB を SQLite に一本化する方針（FTS5 / sqlite-vec）
- `FLAGSHIP.command`（ダブルクリック起動・ブラウザ自動表示・セットアップ用コード自動入力）と停止用コマンド

## 0.1.0 — Phase 0 (Architecture) — 2026-12-10
- 設定レジストリ（50項目・25カテゴリ・4適用範囲・3操作モード）を `shared/schemas` に一元化
- FLAGSHIP Core: Settings API 一式（schema / list / patch / validate / reset / history / export / import）
- 適用範囲の優先順位解決、管理者ポリシーによるロック、危険な変更の確認、楽観的排他（base_version）
- 機密設定のマスキング（一覧・履歴・監査・エクスポート・診断から除外）
- 初期セットアップAPI（ワンタイムのセットアップ用コード、完了後は無効化）
- 認証（scrypt パスワード、ハッシュ保存の API トークン、ログイン/ログアウト、監査ログ）
- システム診断（13項目、正常/注意/異常/未設定、JSON・テキスト出力）
- FLAGSHIP CLI: setup / login / logout / status / doctor / config / version、後続フェーズのコマンドを予約
- グローバルオプション、JSON出力の分離、終了コード体系、OSキーチェーン保存
- TUI 骨格（Textual、Titanium Dark / Silver Light / OLED Black）
- テスト 57件（Core 30 / CLI・結合 25 / TUI 2）
