# ローカライズ
- 対応: 日本語（既定）・英語。
- 正本: `shared/locales/{ja,en}.json`（categories / settings / errors / diagnostics / modes / scopes / effects / glossary）。
- Core は `Accept-Language` で言語を選択。CLI は `FLAGSHIP_LANG` → `LANG` の順で判定。
- 新しい設定・エラーを追加したら両言語のキーを必ず追加（テストで欠落を検出）。
- 既知の残課題: CLI のプロンプト文言の一部と診断メッセージ（`backend/app/diagnostics/service.py`）がまだコード内にある → Phase 1 で locales へ移す。
