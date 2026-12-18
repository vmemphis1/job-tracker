from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.database import db_session, local_today_iso
from app.job_locations import suggest_locations
from app.schemas import ScanRunOut, ScanTriggerRequest
from app.services.scheduler import scan_manager
from app.services.occupations import suggest_roles

router = APIRouter(prefix="/api/scans", tags=["scans"])


@router.get("/occupations")
def occupations(q: str = Query(default="", max_length=100)) -> list[str]:
    return suggest_roles(q)


@router.get("/locations")
def locations(q: str = Query(default="", max_length=160)) -> list[str]:
    return suggest_locations(q)


@router.get("/status")
def get_scan_status() -> dict[str, Any]:
    return scan_manager.get_status()


@router.get("", response_model=list[ScanRunOut])
def list_scan_runs(limit: int = Query(default=25, ge=1, le=100)) -> list[ScanRunOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["include_jobs"] = bool(d["include_jobs"])
        d["include_phd"] = bool(d["include_phd"])
        d["summary"] = json.loads(d.pop("summary_json", "{}") or "{}")
        out.append(ScanRunOut(**d))
    return out


@router.post("/trigger")
def trigger_scan(req: ScanTriggerRequest) -> dict[str, Any]:
    try:
        run_id = scan_manager.start_scan(req, trigger="manual")
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"run_id": run_id, "status": scan_manager.get_status()}


@router.get("/seen-stats")
def get_seen_stats() -> dict[str, int]:
    with db_session() as conn:
        jobs = conn.execute("SELECT COUNT(*) FROM seen_keys WHERE kind='job'").fetchone()[0]
    return {"job": jobs}


@router.post("/import-seen")
async def import_seen_json(
    kind: str = Query(default="job", pattern="^job$"),
    file: UploadFile = File(...),
) -> dict[str, int]:
    raw = await file.read()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Invalid JSON file: {exc}") from exc

    keys_obj = payload.get("keys") if isinstance(payload, dict) and "keys" in payload else payload
    today = local_today_iso()
    pairs: list[tuple[str, str, str]] = []
    if isinstance(keys_obj, dict):
        for k, v in keys_obj.items():
            pairs.append((kind, str(k), str(v or today)[:10]))
    elif isinstance(keys_obj, list):
        for k in keys_obj:
            pairs.append((kind, str(k), today))
    else:
        raise HTTPException(status_code=400, detail="Expected JSON with a 'keys' object or list of keys.")

    added = 0
    with db_session() as conn:
        for row in pairs:
            cur = conn.execute(
                "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES (?, ?, ?)",
                row,
            )
            added += cur.rowcount
    return {"imported": added, "total_in_file": len(pairs)}


@router.delete("/seen/{kind}")
def clear_seen_keys(kind: str) -> dict[str, int]:
    if kind != "job":
        raise HTTPException(status_code=400, detail="kind must be 'job'")
    with db_session() as conn:
        cur = conn.execute("DELETE FROM seen_keys WHERE kind = 'job'")
    return {"deleted": cur.rowcount}
