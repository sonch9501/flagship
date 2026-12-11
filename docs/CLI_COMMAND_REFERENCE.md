# CLI コマンドリファレンス

| コマンド | 状態 | 説明 |
|---|---|---|
| `flagship` | ✅ | TUI 起動 |
| `flagship setup` | ✅ | ガイド付き初期セットアップ。非対話: `FLAGSHIP_SETUP_CODE=… flagship setup --admin-username admin --password-stdin --yes` |
| `flagship login` / `logout` | ✅ | `-u USER`、`--password-stdin` |
| `flagship status` | ✅ | 接続先・Core 稼働・セットアップ・ログイン状態 |
| `flagship doctor` | ✅ | 13項目の診断。`--report diag.json|diag.txt` で書き出し。異常時 exit 10 |
| `flagship version` | ✅ | CLI とサーバーのバージョン |
| `flagship config list` | ✅ | `--mode`, `--category`, `--search/-q`, `--scope` |
| `flagship config get KEY` | ✅ | 有効値と適用元・ロック元 |
| `flagship config set KEY VALUE` | ✅ | `--scope`, `--lock/--unlock`（管理者）, `--dry-run`, `--yes`, `--reason` |
| `flagship config set-secret KEY` | ✅ | 非表示入力または `--stdin` |
| `flagship config unset KEY` | ✅ | 下位範囲／既定値へ戻す |
| `flagship config reset [KEY…]` | ✅ | キー省略時は範囲全体（確認必須） |
| `flagship config history` | ✅ | 誰が・いつ・どの経路で・何を |
| `flagship config export [FILE]` / `import FILE` | ✅ | 機密は含まれない。import は差分表示後に適用 |
| `flagship config schema [KEY]` | ✅ | 型・範囲・推奨値・説明 |
| `flagship note add TITLE` | ✅ | 本文は `--body`／標準入力／エディター。`-c カテゴリ` `-t タグ` |
| `flagship note list` / `show ID` / `edit ID` | ✅ | `edit` は `--stdin` または $EDITOR |
| `flagship note delete ID` / `restore ID` | ✅ | 既定はゴミ箱。`--permanent --yes` で完全削除 |
| `flagship search 語…` | ✅ | 全文＋意味のハイブリッド検索。`-m keyword|semantic`、`-c` で絞り込み |
| `flagship index status` / `rebuild --yes` | ✅ | 意味で検索するための検索データ |
| `flagship provider add ollama` / `pull ID MODEL` | ✅ | ローカルLLM（APIキー不要） |
| `flagship import FILE…` | ✅ | .md .txt .pdf .docx .html 等 |
| `flagship provider add openrouter` | ✅ | APIキーは非表示入力または `--stdin`（引数不可）。保存前に接続テスト |
| `flagship provider list` / `test ID` / `set-model ID MODEL` / `set-key ID` / `remove ID --yes` | ✅ | |
| `flagship model list` | ✅ | `-p ID` `-q 語` `--free`。料金は $/100万トークン |
| `flagship update` | Phase 3 | exit 7 |
| `flagship backup create [--no-secrets]` / `list` / `download ID -o FILE` / `delete ID --yes` | ✅ | |
| `flagship restore ID\|FILE.zip --yes` | ✅ | 直前の状態を自動退避。復元後は再ログイン |
| `flagship export [-o FILE]` | ✅ | ナレッジを Markdown ZIP で書き出し |
| `flagship config rollback VER --yes` | ✅ | 設定変更の取り消し |
| `flagship ask` | Phase 5 | exit 7（AIチャットは不要と決定し削除） |
| `flagship agent` | Phase 7 | exit 7 |

## 例
```bash
flagship config set appearance.theme dark
flagship config set privacy.external_ai_sending disabled --scope system --lock      # 管理者ポリシー
flagship config set rag.chunk_size 1200 --scope system --dry-run                   # 影響: 再インデックス
flagship --json doctor | jq '.checks[] | select(.status=="error")'
echo "$PROXY_PASS" | flagship config set-secret network.proxy_password --scope system --stdin
```
※ 仕様書の例 `flagship config set ui.theme titanium-dark` は、レジストリ上 `cli.theme titanium_dark` に対応。
