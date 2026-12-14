#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.local/bin:$PATH"

URL="http://127.0.0.1:8000"

echo "========================================"
echo "  Job Tracker"
echo "========================================"
echo ""

# If already running on port 8000, just open the browser
if curl -fsS "$URL/api/health" >/dev/null 2>&1; then
  echo "Job Tracker is already running at $URL"
  open "$URL"
  exit 0
fi

# Ensure backend venv exists
if [[ ! -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]]; then
  echo "Setting up backend Python environment..."
  (cd "$ROOT_DIR/backend" && uv sync)
fi

# Ensure frontend production bundle exists
if [[ ! -f "$ROOT_DIR/frontend/dist/index.html" ]]; then
  echo "Building frontend bundle..."
  (cd "$ROOT_DIR/frontend" && npm install && npm run build)
fi

# Open browser automatically once the server responds
(
  for _ in $(seq 1 30); do
    if curl -fsS "$URL/api/health" >/dev/null 2>&1; then
      open "$URL"
      break
    fi
    sleep 0.5
  done
) &

echo "Starting server at $URL"
echo "Close this window or press Ctrl+C to stop."
echo ""

cd "$ROOT_DIR/backend"
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
