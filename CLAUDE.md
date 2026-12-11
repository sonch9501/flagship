# FLAGSHIP — Claude Code 作業ルール

> Engineering Knowledge, Reimagined. / Advanced Inside. Effortless Outside.

## 正本（Single Source of Truth）
- 要求仕様: `docs/spec/UX_SETTINGS_CLI_EXTENSION_v3.0.md`（原文。編集しない）
- 設定スキーマ: `shared/schemas/settings.registry.json` — GUI・CLI・Core はこれ以外に設定定義を持たない
- 表示文言: `shared/locales/{ja,en}.json` — ソースコードに日本語/英語の表示文言を直接書かない（i18n基盤経由）
- API契約: `shared/api-contracts/openapi.json`（`scripts/export_openapi.py` で再生成）
- デザイントークン: `shared/design-tokens/tokens.json`

## 絶対ルール
1. GUIとCLIでビジネスロジック・入力値検証を重複実装しない。検証は Core の `POST /api/v1/settings/validate` に一本化。
2. CLIはDBへ直接接続しない。必ず FLAGSHIP Core API を使う。
3. 操作モード（Essential/Professional/Expert）は表示の違いのみ。セキュリティ制御を弱めない。
4. 機密値（APIキー・パスワード・トークン）を、ログ・設定エクスポート・診断レポート・履歴・ブラウザ永続ストレージ・コマンド引数に出さない。
5. 非対話モードで暗黙の承認をしない（危険な変更は `--yes` または `confirm: true` が必須）。
6. 一般利用者向けエラーにスタックトレース・内部情報を出さない。エラーは「何が起きたか／原因／解決方法／再試行／（Expertのみ）技術詳細」。
7. 既存機能を削除しない。コンテナ削除・既存データ上書きを無断で実行しない。

## 開発コマンド
```bash
# Core
cd backend && pip install -e '.[dev]' && pytest
uvicorn --factory app.main:get_app --reload      # 初回起動時にセットアップ用コードを表示
# CLI
cd cli && pip install -e '.[dev]' && pytest      # tests は backend を in-process で起動して結合テスト
flagship --server http://127.0.0.1:8000 setup
```

## フェーズ
現在: **Phase 0（Architecture）完了・レビュー待ち**。次フェーズの範囲と順序は `docs/MVP_PLAN.md`。
