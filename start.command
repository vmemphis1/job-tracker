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

# Keep the backend environment in sync with the checkout.
echo "Checking backend Python dependencies..."
(cd "$ROOT_DIR/backend" && uv sync --locked --inexact)

# Build the interface when it is missing or an update has changed it.
BUILD="$ROOT_DIR/frontend/dist/index.html"
if [[ ! -f "$BUILD" || -n "$(cd "$ROOT_DIR/frontend" && find src index.html package-lock.json vite.config.ts -newer "$BUILD" | head -n 1)" ]]; then
  echo "Building frontend bundle..."
  if ! (cd "$ROOT_DIR/frontend" && npm install && npm run build); then
    [[ -f "$BUILD" ]] || exit 1
    echo "The build did not work, so the previous interface will be used."
  fi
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
