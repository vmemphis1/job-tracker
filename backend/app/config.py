from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("JOB_TRACKER_DATA_DIR", str(ROOT_DIR / "data"))).expanduser().resolve()
DB_PATH = Path(os.environ.get("JOB_TRACKER_DB_PATH", str(DATA_DIR / "job_tracker.db"))).expanduser().resolve()
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
STARTER_COMPANIES_PATH = Path(__file__).resolve().parent / "starter_companies.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
