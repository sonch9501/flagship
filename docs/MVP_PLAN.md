# MVP 実装計画（レビュー用）

## 0. 前提と差分分析
- 仕様 §16「既存のFLAGSHIP設計を確認」: projects フォルダ内に既存の FLAGSHIP 実装・マスタープロンプトは見つからなかった。そのため本リポジトリは **新規** として Phase 0 を構築し、既存要件（RAG、LLM Gateway、OpenCode、MCP、Liquid Glass、HDR、高リフレッシュレート、Apple デバイス対応）は設定レジストリ・API 予約・フェーズ計画として受け皿のみ用意した。既存マスタープロンプトがある場合は `docs/spec/` に追加し、差分を再分析する。
- 設計判断で仕様から読み替えた点
  1. 表示文言の正本を `frontend/locales` ではなく `shared/locales` に置いた（Core のエラー文言・CLI と共有するため）。GUI へはビルド時に同期。
  2. CLI の例 `config set ui.theme titanium-dark` → キーは `cli.theme`、値は `titanium_dark`（スキーマ規約: snake_case）。
  3. Ctrl+C は「中止」、TUI の終了は Ctrl+Q（仕様の Ctrl+C=Cancel を優先）。

## 1. Phase 0 の完了内容
設定スキーマ（50項目/25カテゴリ）・共通 Settings API・認証・セットアップ・診断・CLI 骨格・TUI 骨格・設計書13本・テスト57件。詳細は `CHANGELOG.md`。

## 2. 決定事項（2026-12-10 レビュー）
| # | 論点 | 決定 | 反映内容 |
|---|---|---|---|
| 1 | AIチャット | **不要** | チャットボット機能をスコープ外に。`flagship chat` コマンド、TUI の「AI Chat」を削除。資料への一問一答（`ask`）は Phase 5 で別途判断 |
| 2 | GUI フレームワーク | **Claude に一任・Apple Liquid Glass 採用・品質は Apple 公式サイト以上** | Vite + React + TypeScript（UIライブラリ不使用・自作デザインシステム）。Liquid Glass は SDF 由来の変位マップによる屈折＋色収差＋鏡面ハイライトを実装 |
| 3 | DB | **ベクトル検索が楽にできるなら PostgreSQL は不要** | SQLite に一本化。全文検索 = SQLite FTS5（trigram で日本語対応）、ベクトル = sqlite-vec（Phase 5）。Docker・DBサーバー不要 |
| 4 | ワークスペース | **不要** | 適用範囲から workspace を削除（system < user < device の3層）。管理者ロールは admin / member のみ |
| 5 | 配布 | **macOS のブラウザ画面で確認できる形** | Core が GUI を同一オリジンで配信。`FLAGSHIP.command` をダブルクリック → 起動 → ブラウザが開く（初回はセットアップ用コードを自動入力） |

## 3. MVP の定義
「非エンジニアが Mac 上でダブルクリックだけでセットアップし、ブラウザ（GUI）と CLI の両方から同じナレッジを登録・検索でき、設定を一元管理できる」状態。AI チャットは含めない。

## 4. 実装順序と範囲
| 順 | 範囲 | 状態 |
|---|---|---|
| 1 | GUI 基盤（Liquid Glass デザインシステム、セットアップウィザード、ログイン、設定センター、システム診断） | **実装済み（v0.2.0）** |
| 2 | Mac ランチャー（FLAGSHIP.command / 停止.command） | **実装済み（v0.2.0）** |
| 3 | ナレッジ: メモ CRUD・カテゴリ・資料取り込み（md/txt/pdf/docx/html）・全文検索（FTS5 trigram）を Core API / GUI / CLI に | **実装済み（v0.3.0）** |
| 3b | OpenRouter 接続（APIキー暗号化保管・接続テスト・モデル選択） | **実装済み（v0.3.0）** |
| 4 | 設定ロールバック API、機密設定（プロキシパスワード）の暗号化、バックアップ実行・復元 | **実装済み（v0.4.0）** |
| 5 | TUI の検索・メモ画面、キーバインド設定 | |
| 6 | ベクトル検索（sqlite-vec・このMac／Ollama／OpenRouter）・ハイブリッド検索 | **実装済み（v0.5.0）** |
| 7 | （MVP後）資料を使ったAIへの質問（Ollama／OpenRouter）・OpenCode・MCP | |

## 5. 受入基準（§15）の現状
| 基準 | 状態 |
|---|---|
| 非エンジニアがGUIから初期設定を完了できる | ✅（ダブルクリック起動 → ブラウザのウィザード） |
| AIサービスを接続しなくても基本機能が利用できる | ✅ |
| GUIからAIサービスの追加と接続テスト | ✅（OpenRouter） |
| Essentialモードでは専門知識を要求しない | ✅ |
| Expertモードでは詳細な設定が可能 | ✅（GUI・CLI） |
| 設定画面から必要な項目を検索できる | ✅（⌘F） |
| GUIとCLIから同じナレッジを操作できる | ✅ |
| GUIで変更した共通設定がCLIにも反映される | ✅ |
| CLIのJSON出力を外部スクリプトで処理できる | ✅ |
| TUIでナレッジ検索 | ✅（AIチャットは不要のため対象外） |
| TUIでOpenCodeを安全に操作できる | MVP後 |
| 設定変更が監査ログに記録される | ✅ |
| APIキーがログや設定エクスポートへ露出しない | ✅ |
| macOS・Windows・Linuxの主要ターミナルで動作する | Linux で自動テスト済み／macOS 実機確認は次回 |
| インストール・設定・更新・復元の利用者向け説明 | 初版あり（復元は ADMIN_GUIDE に追記） |

## 6. 既知の制約
- Liquid Glass の屈折（背景が曲がって見える効果）は Chrome / Edge / Arc など Chromium 系で有効。Safari は SVG backdrop-filter 非対応のため、すりガラス＋光の縁取りで表示（デザインは崩れない）。
- HDR は Display P3 と `dynamic-range: high` での鏡面ハイライト強化まで。実機での見え方は未検証。
- APIキー・機密設定はすべて暗号化して保存。
- `data/vault.key` を失うと保存済みAPIキーは復号できません。バックアップは既定で鍵を含みます（含めない設定も可）。鍵入りのバックアップファイルは他人に渡さないこと。
- ログイン試行のレート制限は順3で追加。
