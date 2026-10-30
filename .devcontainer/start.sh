#!/usr/bin/env bash
# Starts the gold review when the codespace is opened (postAttachCommand) and keeps it in
# this terminal; does nothing if it is already running. The server listens on 127.0.0.1;
# the codespace forwards port 8501 privately.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
if curl -fsS --max-time 2 http://127.0.0.1:8501/_stcore/health > /dev/null 2>&1; then
  echo "Die Gold-Prüfung läuft bereits (Port 8501)."
  exit 0
fi
exec uv run --locked --no-dev --with streamlit==1.50.0 python -m open_intelligence.review \
  --gold eval/gold/v1 --decisions eval/gold-review/decisions.jsonl --review-branch gold-review/owner --codespaces "$@"
