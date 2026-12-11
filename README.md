<div align="center">

# FLAGSHIP

**チームの技術ナレッジを、言葉が違っても見つかる場所に。データは手元から出さない。**

エンジニアのためのローカルファーストなナレッジベース。<br>
メモを書き、PDF や Word を放り込めば、正確な言葉を覚えていなくても探し出せます。

[日本語](README.md) · [English](README.en.md)

![Version](https://img.shields.io/badge/version-0.5.0-0A84FF)
![Platform](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/react-18-61DAFB?logo=react&logoColor=black)
![SQLite](https://img.shields.io/badge/storage-SQLite%20%2B%20sqlite--vec-003B57?logo=sqlite&logoColor=white)

<img src="docs/assets/hero.jpg" alt="FLAGSHIP のようこそ画面" width="900">

</div>

---

## なぜ FLAGSHIP？

技術ナレッジは、チャットの流れや Word ファイル、誰かの頭の中に散らばりがちです。
深夜に証明書の更新手順が必要になっても、「HTTPSの鍵が切れそう」と検索した手順書のタイトルが
「サーバー証明書の更新手順」なら、キーワード検索では見つかりません。

FLAGSHIP は3つの考え方でこれを解決します。

- **📝 ぜんぶ一か所に。** Markdown のメモと取り込んだ資料（`.md` `.txt` `.pdf` `.docx` `.html`）を同じ場所で管理。
- **🔍 言葉ではなく意味で検索。** 全文検索（BM25）とベクトル検索を RRF で統合したハイブリッド検索。言い換えでもヒットします。
- **🔒 AI は使いたいときだけ。** `127.0.0.1` で動作。検索データの作成は **この Mac**／**Ollama**／**OpenRouter** から選択。プライバシー設定で外部送信を完全に止められます。

Docker もデータベースサーバーも不要。ダブルクリックでブラウザに開きます。

## スクリーンショット

| ホーム（ライト） | ホーム（ダーク） |
|---|---|
| <img src="docs/assets/home-light.jpg" alt="ホーム ライトモード"> | <img src="docs/assets/home-dark.jpg" alt="ホーム ダークモード"> |
| **検索（ハイライト表示）** | **設定センター（25カテゴリ）** |
| <img src="docs/assets/search.jpg" alt="検索結果"> | <img src="docs/assets/settings.jpg" alt="設定センター"> |

## 主な機能

| | |
|---|---|
| **ナレッジ** | 自動保存・カテゴリ・タグ・Markdown 表示・ゴミ箱と復元。資料はドラッグ＆ドロップで取り込み（25MBまで、Shift_JIS 自動判定）。 |
| **検索** | SQLite FTS5（trigram・日本語対応）＋ [sqlite-vec](https://github.com/asg017/sqlite-vec) のベクトルを **同じDBファイル** に保存。検索データはバックグラウンドで作成し、変わったメモだけ再計算。 |
| **AIサービス** | OpenRouter（保存前に接続テスト、料金付きモデル選択）、Ollama（APIキー不要・ローカル）、OpenAI 互換エンドポイント。 |
| **GUI — FLAGSHIP Liquid** | Vite + React + TypeScript。Apple の *Liquid Glass* 風デザインシステム。ライト／ダーク・アクセントカラー・コントラスト・視覚効果を即時反映。 |
| **CLI / TUI — FLAGSHIP Terminal** | GUI でできることはすべてコマンドでも。`--json` 出力でスクリプトに組み込めます。 |
| **安全性** | 機密値は暗号化して保存し、画面・ログ・書き出しではマスク。ワンクリックのバックアップ（チェックサム付きZIP）、復元前の自動退避、設定変更の取り消し、13項目のシステム診断。 |

## クイックスタート（macOS）

**必要なもの：** [`uv`](https://docs.astral.sh/uv/)（`brew install uv`）、Node.js 20以上（GUI を一度ビルドするときだけ）

```bash
git clone https://github.com/sonch9501/flagship.git
cd flagship
(cd frontend && npm ci && npm run build)   # GUI を一度だけビルド
open FLAGSHIP.command                      # Core を起動し http://127.0.0.1:8790 を開く
```

初回はセットアップ画面が開きます。セットアップ用コードは自動で入力されるので、管理者アカウントを作るだけです。
止めるときは `FLAGSHIP を停止.command`。

> 「開発元を確認できない」と表示されたら、`.command` ファイルを右クリック →「開く」。

## CLI

```bash
cd cli && uv tool install .
flagship --server http://127.0.0.1:8790 login
flagship search 証明書
```

```text
#1  サーバー証明書の更新手順  インフラ
    ## 手順 1. 新しい証明書（.pfx）を証明書ストアにインポート 2. IIS のサイトバインド…
1 件（全文）
```

```bash
flagship note add "証明書の更新" -c インフラ -t SSL       # メモを追加
flagship import runbook.pdf                                # 資料を取り込む
flagship provider add ollama                               # ローカルLLMを接続（APIキー不要）
flagship config set search.embedding_provider ollama       # ローカルで意味検索をオンに
flagship config set search.semantic true
flagship doctor                                            # 13項目の診断
flagship                                                   # 全画面の TUI
```

コマンド一覧：[`docs/CLI_COMMAND_REFERENCE.md`](docs/CLI_COMMAND_REFERENCE.md)

## アーキテクチャ

```text
 FLAGSHIP Liquid (GUI)    FLAGSHIP Terminal (CLI/TUI)    スクリプト / MCP
          │                         │                          │
          └──────────── REST /api/v1 (+ SSE) ──────────────────┘
                                    │
                         FLAGSHIP Core (FastAPI)
      設定レジストリ・認証/権限・監査・ナレッジ・検索・バックアップ・診断
                                    │
               SQLite（FTS5 全文検索 + sqlite-vec ベクトル）・ファイル保存
```

- GUI と CLI は **同じ** バックエンド・DB・設定を使います。CLI が DB に直接触ることはありません。
- 1つのスキーマ（`shared/schemas/settings.registry.json`）から GUI のフォーム、CLI の型変換、サーバーの検証を行います。
- 表示文言はすべて `shared/locales/{ja,en}.json` に集約。

詳しくは [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## ロードマップ

- [x] 設定・認証・セットアップウィザード・診断
- [x] Liquid Glass GUI ＋ Mac ランチャー
- [x] メモ・資料取り込み・全文検索・OpenRouter
- [x] バックアップ・復元・設定の取り消し
- [x] 意味検索（sqlite-vec）＋ Ollama
- [ ] 自動アップデート
- [ ] エージェント・MCP 連携
- [ ] Windows / Linux インストーラー

詳細は [`CHANGELOG.md`](CHANGELOG.md)

## 開発

```bash
cd backend  && uv run --python 3.12 uvicorn --factory app.main:get_app --port 8790 --reload
cd frontend && npm install && npm run dev
cd backend  && uv run pytest
```

## コントリビュート

Issue・Pull Request 歓迎です。役に立ったら ⭐ をもらえると、ほかの人にも届きやすくなります。

> **補足：** 画面は日本語と英語に対応（設定 → 一般 → 表示言語）。Liquid Glass の屈折効果は Chromium 系ブラウザで有効で、Safari ではすりガラス表示になります。
