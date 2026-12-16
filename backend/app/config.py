"""Where the app keeps its files.

Your data (tracked jobs, notes, saved searches, followed companies) lives in a per-user application
data folder *outside* this repository, so it persists between runs but can never be committed or
pushed to GitHub by accident:

- macOS:   ~/Library/Application Support/Job Tracker
- Windows: %APPDATA%\\Job Tracker
- Linux:   $XDG_DATA_HOME/job-tracker (default ~/.local/share/job-tracker)

Set JOB_TRACKER_DATA_DIR to use a different folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"


def default_data_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Job Tracker"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "Job Tracker"
    return Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "job-tracker"


DATA_DIR = Path(os.environ.get("JOB_TRACKER_DATA_DIR") or default_data_dir()).expanduser().resolve()
DB_PATH = DATA_DIR / "jobs.db"
