# How the Job Tracker Mac app starts Job Tracker. Read by macos/launcher.sh.
#
# Your data stays in data/job_tracker.db in this folder, as with start.command.
# While it runs, scheduled scans and watchlist checks keep working.

APP_NAME="Job Tracker"
APP_ID="com.github.vmemphis1.job-tracker"
PORT=8000
APP_URL="http://127.0.0.1:8000/"
HEALTH_URL="http://127.0.0.1:8000/api/health"
HEALTH_MATCH='"status":"ok"'

# Settings from your Terminal that install-app.command copies into the app.
SAVE_VARS="JOB_TRACKER_DATA_DIR JOB_TRACKER_DB_PATH EXTRA_ALLOWED_HOSTS"

prepare() {
  if command -v uv >/dev/null 2>&1; then
    step "Checking Job Tracker's Python packages."
    if ! (cd backend && uv sync --locked --inexact); then
      [ -x backend/.venv/bin/uvicorn ] ||
        fail "Couldn't install Job Tracker's Python packages. Check your internet connection, then open Job Tracker again."
      echo "Couldn't update the Python packages, so the ones already installed will be used."
    fi
  else
    [ -x backend/.venv/bin/uvicorn ] ||
      fail "uv isn't installed. Install it from docs.astral.sh/uv, then open Job Tracker again."
    echo "uv isn't installed, so the Python packages already installed will be used."
  fi

  # Rebuild the interface when it is missing or its source files have changed.
  if [ ! -f frontend/dist/index.html ] || newer_than frontend/dist/index.html frontend/src frontend/public \
    frontend/index.html frontend/package.json frontend/package-lock.json frontend/node_modules/.package-lock.json \
    frontend/vite.config.ts frontend/tsconfig.json; then
    build_frontend
  fi
}

build_frontend() {
  if ! command -v npm >/dev/null 2>&1; then
    use_previous_build "Node.js isn't installed. Install Node.js 20 or newer from nodejs.org, then open Job Tracker again."
    return 0
  fi
  if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
    step "Installing Job Tracker's interface. The first start can take a few minutes."
    if ! (cd frontend && npm install --no-audit --no-fund); then
      use_previous_build "Couldn't install Job Tracker's interface. Check your internet connection, then open Job Tracker again."
      return 0
    fi
  fi
  step "Building Job Tracker's interface. This takes a moment after an update."
  (cd frontend && node node_modules/vite/bin/vite.js build) ||
    use_previous_build "Couldn't build Job Tracker's interface. The log has the details."
}

# Carries on with the last build of the interface, or stops with the message if there isn't one.
use_previous_build() {
  [ -f frontend/dist/index.html ] || fail "$1"
  echo "$1 The previous build of the interface will be used."
}

serve() {
  cd backend || fail "Couldn't open the backend folder."
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
}

# On a Raspberry Pi, pi/install.sh installs these first. Poppler is for the PDF resume checks.
PI_NEEDS="node uv"
PI_APT="poppler-utils"
