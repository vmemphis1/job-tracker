from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query

from app.database import db_session
from app.schemas import SyncRunOut
from app.services.sync import sync_manager

router = APIRouter(prefix="/api/sync", tags=["sync"])


def _run_out(row) -> SyncRunOut:
    d = dict(row)
    d["errors"] = json.loads(d.pop("errors_json") or "[]")
    return SyncRunOut(**d)


@router.get("/status")
def sync_status() -> dict[str, Any]:
    with db_session() as conn:
        last = conn.execute("SELECT * FROM sync_runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return {**sync_manager.status(), "last_run": _run_out(last).model_dump() if last else None}


@router.post("")
def start_sync() -> dict[str, Any]:
    started = sync_manager.request(None, trigger="manual")
    return {"started": started, **sync_manager.status()}


@router.get("/runs", response_model=list[SyncRunOut])
def list_runs(limit: int = Query(default=20, ge=1, le=100)) -> list[SyncRunOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_run_out(r) for r in rows]
