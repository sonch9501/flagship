# UX 仕様（要約）

原文: `spec/UX_SETTINGS_CLI_EXTENSION_v3.0.md`。ここでは実装上の決定のみを記す。

## 操作モード
| モード | 表示する設定 | 既定 |
|---|---|---|
| Essential | `mode: essential` の項目のみ | ✅ 初期値 |
| Professional | essential + professional | |
| Expert | 全項目、技術詳細、JSON/YAML 編集 | |
モードは `general.ui_mode`（system / user / device 範囲）。モードはセキュリティ制御に影響しない（権限・ロック・確認はモード非依存）。

## 言葉遣い
用語集（RAG→「保存した資料を使ってAIに質問」等）は `shared/locales/ja.json` の `glossary`。Essential では用語集の表現を使用。

## エラー表示
何が起きたか（title）／なぜ（cause）／どうすれば（resolution）／再試行可否（retryable）／技術詳細（Expert のみ detail）。request_id を表示し、問い合わせに使う。
