from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

# Never touch the real system keychain from tests; keys fall back to the test database.
os.environ["JOB_TRACKER_DISABLE_KEYRING"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

import app.config as config  # noqa: E402
import app.database as db  # noqa: E402
from app.services import sync as sync_module  # noqa: E402


def gh_job(job_id: int, title: str, location: str, content: str = "", posted: str = "2026-01-10T09:00:00Z",
           department: str = "Engineering") -> dict[str, Any]:
    """A posting in the normalised shape the board fetchers return."""
    from app.services.text import html_to_text, to_utc_iso

    return {
        "ext_id": str(job_id),
        "title": title,
        "location": location,
        "department": department,
        "url": f"https://job-boards.greenhouse.io/acme/jobs/{job_id}",
        "posted_at": to_utc_iso(posted),
        "description": html_to_text(content),
        "workplace": "",
        "employment_type": "",
        "seniority_hint": "",
        "salary": "",
    }


class FakeBoards:
    """Stands in for the job board APIs: maps (ats, token) to a list of postings."""

    def __init__(self) -> None:
        self.boards: dict[tuple[str, str], list[dict[str, Any]] | Exception] = {}

    def __call__(self, ats: str, token: str) -> list[dict[str, Any]]:
        value = self.boards.get((ats, token.lower()))
        if isinstance(value, Exception):
            raise value
        if value is None:
            from app.services.boards import BoardNotFound

            raise BoardNotFound(token)
        return [dict(p) for p in value]


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    db.init_db()
    return tmp_path


@pytest.fixture()
def boards(monkeypatch: pytest.MonkeyPatch) -> FakeBoards:
    fake = FakeBoards()
    monkeypatch.setattr(sync_module, "fetch_board", fake)
    # Run syncs on the calling thread so tests can assert on the result straight away.
    manager = sync_module.sync_manager
    monkeypatch.setattr(manager, "request", lambda ids=None, trigger="manual": bool(manager.run_blocking(ids, trigger)) or True)
    return fake


@pytest.fixture()
def client(data_dir: Path, boards: FakeBoards) -> TestClient:
    from app.main import app

    # Requests must be addressed to this machine, so use a local base URL rather than "testserver".
    return TestClient(app, base_url="http://127.0.0.1")
