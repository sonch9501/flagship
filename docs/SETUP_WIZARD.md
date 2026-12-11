# 初期セットアップウィザード

ステップ（`GET /setup/status` の `steps`）: Welcome → 利用目的 → 操作モード → 保存先/サーバー → AIサービス（スキップ可）→ 接続情報 → 接続テスト → プライバシー → 確認 → 完了。

## Phase 0 実装
- Core 初回起動時にセットアップ用コード（8桁英数字）を発行し、ログと `data/setup-token`（権限600）に出力。
- `POST /setup/initialize`（`X-Setup-Token`）で管理者作成・初期設定（言語・モード・AI有効化・外部AI送信）・トークン発行。完了後は 409 を返し再実行不可、コードファイルも削除。
- CLI: `flagship setup`（対話5ステップ）／非対話（`FLAGSHIP_SETUP_CODE` + `--password-stdin --yes`）。
- AI を接続しなくても完了でき、メモと検索は利用可能（AI は既定でオフ）。

## Phase 3 で追加
GUI ウィザード（Liquid）、インストーラーからのコード自動受け渡し（利用者がコードを意識しない）、サンプルナレッジによるチュートリアル。
