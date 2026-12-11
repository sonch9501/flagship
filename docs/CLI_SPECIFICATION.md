# CLI 仕様（CLI_SPECIFICATION）

## 1. 動作モード
| モード | 条件 | 挙動 |
|---|---|---|
| Interactive TUI | 引数なし かつ stdin/stdout が TTY | Textual の TUI を起動 |
| Standard CLI | サブコマンド指定 | Rich による整形出力。確認はプロンプト |
| Non-interactive Automation | `--json`、TTYでない、または `FLAGSHIP_NONINTERACTIVE=1` | プロンプトなし。危険操作は `--yes` 必須（暗黙承認しない） |

引数なしで TTY でない場合はヘルプを出して終了コード 2。

## 2. グローバルオプション
`--help -h` / `--version` / `--json` / `--plain` / `--quiet -q` / `--verbose -v` / `--no-color`（`NO_COLOR` も尊重）/ `--profile` / `--server` / `--timeout`

## 3. 出力の分離
- `--json`: 標準出力には JSON ドキュメント1つだけ。色・スピナー・進捗・メッセージは出さない。エラーは標準エラーに `{"error":{...}}`。
- 通常: 結果は標準出力、進捗・警告は標準エラー。
- `--plain`: ANSI エスケープなし、ASCII 記号（`[OK]` 等）にフォールバック。

## 4. 終了コード（変更禁止）
| code | 意味 |
|---|---|
| 0 | 成功 |
| 1 | 予期しないエラー |
| 2 | 引数・使い方の誤り |
| 3 | 認証・権限（未ログイン、認証失敗、権限不足、ポリシーロック） |
| 4 | 接続失敗・タイムアウト |
| 5 | 検証エラー、確認が必要、競合 |
| 6 | 対象が存在しない |
| 7 | 後続フェーズで提供予定の機能 |
| 10 | `doctor` で異常を検出 |
| 130 | Ctrl+C／確認で中止 |

## 5. 認証情報（§10）
- トークンは OS キーチェーン（macOS Keychain / Windows 資格情報マネージャー / Secret Service）に保存。利用できない環境では権限 600 のファイルに保存し警告。
- パスワード・機密値はコマンド引数で受け付けない。対話入力（非表示）または `--password-stdin` / `--stdin`。
- CI 向けに `FLAGSHIP_TOKEN` 環境変数を受け付ける。
- `flagship config set` は機密項目を拒否し `config set-secret` へ誘導。

## 6. 接続プロファイル
`~/.config/flagship/config.json`（Windows: `%APPDATA%\FLAGSHIP`）。サーバーURLと端末IDのみを保存し、共有設定は保存しない（正本は Core）。

## 7. 技術スタック
Python / Typer（コマンド・ヘルプ・補完）/ Rich（整形）/ Textual（TUI）/ HTTPX（同期クライアント、SSE は `stream_sse`）/ Pydantic / keyring。配布は uv・PyPI・Homebrew・単体実行ファイル（Phase 6）。
