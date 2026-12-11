#!/bin/bash
# FLAGSHIP — macOS launcher. Double-click in Finder.
# Starts FLAGSHIP Core on this Mac (127.0.0.1 only) and opens FLAGSHIP Liquid in your browser.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
PORT="${FLAGSHIP_PORT:-8790}"
URL="http://127.0.0.1:${PORT}"
export FLAGSHIP_DATA_DIR="${FLAGSHIP_DATA_DIR:-$ROOT/data}"
mkdir -p "$FLAGSHIP_DATA_DIR"
chmod 700 "$FLAGSHIP_DATA_DIR"   # notes, database and keys are readable only by you
PIDFILE="$FLAGSHIP_DATA_DIR/core.pid"
LOG="$FLAGSHIP_DATA_DIR/core.log"

alert() { osascript -e "display dialog \"$1\" with title \"FLAGSHIP\" buttons {\"OK\"} default button 1 with icon caution" >/dev/null 2>&1 || echo "$1"; }

if curl -fsS "$URL/api/v1/system/health" >/dev/null 2>&1; then
  open "$URL"; exit 0
fi

if ! command -v uv >/dev/null 2>&1; then
  alert "FLAGSHIP の起動には uv が必要です。ターミナルで  brew install uv  を実行してから、もう一度開いてください。"
  exit 1
fi
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  alert "画面ファイル（frontend/dist）が見つかりません。配布物が不完全な可能性があります。"
  exit 1
fi

echo "FLAGSHIP を起動しています…（初回は必要な部品の準備に1〜2分かかります）"
nohup uv run --project "$ROOT/backend" --python 3.12 --quiet \
  uvicorn --app-dir "$ROOT/backend" --factory app.main:get_app --host 127.0.0.1 --port "$PORT" \
  >"$LOG" 2>&1 &
echo $! >"$PIDFILE"

for _ in $(seq 1 180); do
  if curl -fsS "$URL/api/v1/system/health" >/dev/null 2>&1; then break; fi
  if ! kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    alert "FLAGSHIP を起動できませんでした。詳しくは data/core.log を確認してください。"
    exit 1
  fi
  sleep 1
done

if [ -f "$FLAGSHIP_DATA_DIR/setup-token" ]; then
  # First run: pass the one-time setup code in the URL fragment (never sent to any server) so nobody has to type it.
  open "$URL/#setup=$(tr -d '[:space:]' <"$FLAGSHIP_DATA_DIR/setup-token")"
else
  open "$URL"
fi
echo "FLAGSHIP は $URL で動作しています。このウィンドウは閉じて構いません。停止は「FLAGSHIP を停止.command」。"
