# テスト計画

| 区分 | 場所 | Phase 0 件数 | 主な観点 |
|---|---|---|---|
| Core 単体・API | `backend/tests` | 30 | セットアップ保護、認証、範囲優先順位、ロック、危険変更、機密マスキング、排他、履歴、import/export、診断、エラー秘匿 |
| CLI 自動テスト | `cli/tests/test_cli.py` | 25 | JSON出力の純度、終了コード、非対話で暗黙承認しない、機密を引数で受けない、キーチェーン保存 |
| GUI/CLI 結合 | 同上（Core を in-process 起動） | 含む | GUI経路の変更がCLIに反映、履歴に経路記録 |
| TUI 自動テスト | `cli/tests/test_tui.py` | 2 | 起動・接続表示・画面遷移・キー操作・小さい端末 |
| インストーラー | `installer/tests` | Phase 3 | |
| 実機・ターミナル互換 | 手動＋CI マトリクス | Phase 6 | macOS Terminal/iTerm2/Ghostty、Windows Terminal/PowerShell、GNOME Terminal |

受入基準（§15）との対応は `MVP_PLAN.md` §4。
