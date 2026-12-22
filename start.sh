#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="/usr/local/bin:/opt/homebrew/bin:$HOME/.local/bin:$PATH"

MODE="${1:-prod}"

if [[ "$MODE" == "--dev" || "$MODE" == "dev" ]]; then
  echo "Starting Job Tracker in development mode..."
  echo "  Backend API : http://127.0.0.1:8000"
  echo "  Frontend UI : http://localhost:5173"
  echo ""
  (
    cd "$ROOT_DIR/backend"
    .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ) &
  BACK_PID=$!
  trap 'kill "$BACK_PID" 2>/dev/null || true' EXIT

  cd "$ROOT_DIR/frontend"
  npm run dev
else
  # Build the interface when it is missing or an update has changed it.
  BUILD="$ROOT_DIR/frontend/dist/index.html"
  if [[ ! -f "$BUILD" || -n "$(cd "$ROOT_DIR/frontend" && find src public index.html package-lock.json vite.config.ts -newer "$BUILD" | head -n 1)" ]]; then
    echo "Building frontend bundle..."
    if ! (cd "$ROOT_DIR/frontend" && npm install && npm run build); then
      [[ -f "$BUILD" ]] || exit 1
      echo "The build did not work, so the previous interface will be used."
    fi
  fi
  echo "Starting Job Tracker at http://127.0.0.1:8000"
  cd "$ROOT_DIR/backend"
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
fi
