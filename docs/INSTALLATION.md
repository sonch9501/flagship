# インストール・起動（macOS）

## 使い方
1. Finder で `FLAGSHIP` フォルダを開き、**`FLAGSHIP.command` をダブルクリック**。
2. 初回だけ必要な部品を準備します（1〜2分）。準備ができるとブラウザで FLAGSHIP が開きます。
3. 初回はセットアップ画面が出ます。セットアップ用コードは自動で入力されるので、管理者アカウントを作るだけです。
4. 次回からも `FLAGSHIP.command` をダブルクリックすればブラウザで開きます。
5. 止めるときは **`FLAGSHIP を停止.command`**。

- アドレス: http://127.0.0.1:8790 （この Mac からのみ接続可能）
- データ: `FLAGSHIP/data/`（`flagship.db`、ログ `core.log`）
- 必要なもの: `uv`（未導入なら `brew install uv`）。Python は uv が自動で用意します。Docker・DBサーバーは不要です。
- macOS が「開発元を確認できない」と表示した場合: ファイルを右クリック →「開く」。

## CLI
```bash
cd FLAGSHIP/cli && uv tool install .
flagship --server http://127.0.0.1:8790 login
```

## 開発者向け
```bash
cd backend && uv run --python 3.12 uvicorn --factory app.main:get_app --port 8790 --reload
cd frontend && npm install && npm run dev
```
