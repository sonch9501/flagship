#!/bin/bash
# Stops FLAGSHIP Core started by FLAGSHIP.command.
cd "$(dirname "$0")"
PIDFILE="${FLAGSHIP_DATA_DIR:-$(pwd)/data}/core.pid"
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  kill "$(cat "$PIDFILE")" && echo "FLAGSHIP を停止しました。"
else
  echo "FLAGSHIP は起動していません。"
fi
