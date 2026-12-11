# システム診断（DIAGNOSTICS）

`POST /api/v1/system/diagnostics`（`?format=text` で人間が読める形式）／`flagship doctor`／TUI「06 Diagnostics」。

状態: `ok`（正常）/ `warning`（注意）/ `error`（異常）/ `unconfigured`（未設定）。総合判定は未設定を除いた最悪値。

| id | Phase 0 の判定内容 | 本実装フェーズ |
|---|---|---|
| core | 稼働時間 | ✅ |
| database | `SELECT 1` | ✅ |
| storage | データ保存先への書き込み試験 | ✅ |
| disk_usage | 空き10%未満で注意 | ✅ |
| search_engine | 未設定 | Phase 1 |
| rag_index | 未設定 | Phase 5 |
| llm_gateway / external_ai_providers | AI 無効なら未設定、有効で未接続なら注意 | Phase 5 |
| opencode_server | 接続先の有無 | Phase 7 |
| mcp_connections | 未設定 | Phase 7 |
| backup_status | 自動バックアップ無効で注意 | Phase 4 |
| network | TLS 検証オフで注意 | ✅ |
| application_version | バージョン | ✅ |

各項目は `summary`（平易な説明）、`remediation`（修復手順）、Expert（`X-Flagship-Detail: 1` / `--verbose`）時のみ `detail`。
認証情報・機密値はレポートに含めない（テストで検証）。
