# FLAGSHIP

**Engineering Knowledge, Reimagined.** — **Advanced Inside. Effortless Outside.**

AIネイティブ型ナレッジプラットフォーム。GUI（FLAGSHIP Liquid）・CLI/TUI（FLAGSHIP Terminal）・API が、同じ FLAGSHIP Core（共通REST API・認証・設定管理）を使います。

| ブランド | 役割 | ディレクトリ | 状態 |
|---|---|---|---|
| FLAGSHIP Core | 共通バックエンド | `backend/` | Phase 0 実装済み（設定・認証・セットアップ・診断） |
| FLAGSHIP Terminal | CLI・TUI | `cli/` | Phase 0 実装済み（骨格・設定・診断・ログイン） |
| FLAGSHIP Settings | 統合設定センター | `shared/schemas`, `backend/app/configuration`, `frontend/features/settings` | 実装済み |
| FLAGSHIP Liquid | GUI | `frontend/` | v0.2.0 実装済み（セットアップ・ログイン・設定センター・診断） |
| FLAGSHIP Setup | インストール・初期設定 | `FLAGSHIP.command`, `/api/v1/setup` | Mac ランチャー＋GUIウィザード実装済み |
| FLAGSHIP Diagnostics | システム診断 | `backend/app/diagnostics` | 実装済み |

## 起動（macOS）
`FLAGSHIP.command` をダブルクリック → ブラウザで http://127.0.0.1:8790 が開きます。停止は `FLAGSHIP を停止.command`。詳細は `docs/INSTALLATION.md`。

## CLI
```bash
cd cli && uv tool install .
flagship --server http://127.0.0.1:8790 status
flagship config set appearance.theme dark
flagship                                        # TUI
```

ドキュメント: `docs/`（入口は `docs/ARCHITECTURE.md` と `docs/MVP_PLAN.md`）。
