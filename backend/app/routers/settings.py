from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.database import (
    db_session,
    get_all_settings,
    load_llm_config,
    public_llm_config,
    save_llm_config,
    save_setting,
)
from app.schemas import AllSettings, LlmConfig, Profile, SearchParams, SyncConfig
from app.services.llm import test_connection
from app.services.postings import add_event
from app.services.sync import sync_manager
from app.services.text import utc_now_iso

router = APIRouter(prefix="/api", tags=["settings"])

MAX_IMPORT_BYTES = 100 * 1024 * 1024


@router.get("/settings", response_model=AllSettings)
def read_settings() -> AllSettings:
    with db_session() as conn:
        s = get_all_settings(conn)
    return s.model_copy(update={"llm": public_llm_config(s.llm)})


@router.put("/settings/profile", response_model=Profile)
def update_profile(profile: Profile) -> Profile:
    with db_session() as conn:
        save_setting(conn, "profile", profile.model_dump())
    return profile


@router.put("/settings/sync", response_model=SyncConfig)
def update_sync(cfg: SyncConfig) -> SyncConfig:
    with db_session() as conn:
        save_setting(conn, "sync", cfg.model_dump())
    return cfg


def _with_saved_key(conn: sqlite3.Connection, cfg: LlmConfig) -> LlmConfig:
    """A blank key in a request means "keep the saved key", unless the request asks to clear it."""
    if cfg.api_key.strip():
        return cfg.model_copy(update={"api_key": cfg.api_key.strip()})
    if cfg.clear_api_key:
        return cfg.model_copy(update={"api_key": ""})
    return cfg.model_copy(update={"api_key": load_llm_config(conn).api_key})


@router.put("/settings/llm", response_model=LlmConfig)
def update_llm(cfg: LlmConfig) -> LlmConfig:
    with db_session() as conn:
        saved = _with_saved_key(conn, cfg)
        save_llm_config(conn, saved)
    return public_llm_config(saved)


@router.post("/settings/llm/test")
def test_llm(cfg: LlmConfig) -> dict[str, Any]:
    with db_session() as conn:
        cfg = _with_saved_key(conn, cfg)
    try:
        return {"ok": True, "message": test_connection(cfg)}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Connection failed: {exc}") from exc


# ------------------------------------------------------------------ backup


@router.get("/data/export")
def export_data() -> Response:
    """Everything that is yours (tracker, notes, searches, companies, settings) as one JSON file."""
    with db_session() as conn:
        settings = get_all_settings(conn)
        tracked = []
        for a in conn.execute("SELECT * FROM applications ORDER BY id").fetchall():
            p = conn.execute("SELECT * FROM postings WHERE id = ?", (a["posting_id"],)).fetchone()
            events = conn.execute(
                "SELECT at, kind, from_status, to_status FROM application_events WHERE application_id = ? ORDER BY id",
                (a["id"],),
            ).fetchall()
            tracked.append({
                "posting": {k: p[k] for k in (
                    "key", "source", "ext_id", "company", "title", "location", "department", "url", "posted_at",
                    "seniority", "workplace", "employment_type", "salary", "description", "first_seen_at", "closed_at",
                )},
                "application": {k: a[k] for k in (
                    "status", "notes", "next_step", "follow_up_on", "closes_on", "applied_at", "created_at", "updated_at",
                )},
                "events": [dict(e) for e in events],
            })
        payload = {
            "app": "job-tracker",
            "version": 1,
            "exported_at": utc_now_iso(),
            "settings": {
                "profile": settings.profile.model_dump(),
                "sync": settings.sync.model_dump(),
                "llm": settings.llm.model_dump(exclude={"api_key", "has_api_key", "clear_api_key"}),
            },
            "companies": [dict(r) for r in conn.execute("SELECT name, ats, token, enabled FROM companies ORDER BY name")],
            "saved_searches": [
                {"name": r["name"], "params": json.loads(r["params_json"])}
                for r in conn.execute("SELECT name, params_json FROM saved_searches ORDER BY name")
            ],
            "hidden": [dict(r) for r in conn.execute("SELECT key, hidden_at FROM hidden")],
            "tracked": tracked,
        }
    filename = f"job-tracker-backup-{date.today().isoformat()}.json"
    return Response(
        content=json.dumps(payload, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/data/import")
async def import_data(request: Request) -> dict[str, int]:
    """Merges a backup into this app. Nothing already here is overwritten."""
    raw = await request.body()
    if len(raw) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="That backup is too large.")
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("app") != "job-tracker":
            raise ValueError("not a Job Tracker backup")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"That file isn't a Job Tracker backup ({exc}).") from exc

    counts = {"companies": 0, "saved_searches": 0, "tracked": 0, "hidden": 0}
    now = utc_now_iso()
    try:
        with db_session() as conn:
            s = data.get("settings") or {}
            if s.get("profile"):
                save_setting(conn, "profile", Profile.model_validate(s["profile"]).model_dump())
            if s.get("sync"):
                save_setting(conn, "sync", SyncConfig.model_validate(s["sync"]).model_dump())
            if s.get("llm"):
                current = load_llm_config(conn)
                save_llm_config(conn, LlmConfig.model_validate({**s["llm"], "api_key": current.api_key}))

            for c in data.get("companies") or []:
                if c.get("ats") not in ("greenhouse", "lever", "ashby", "smartrecruiters") or not c.get("token"):
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO companies (name, ats, token, enabled, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (c.get("name") or c["token"], c["ats"], c["token"], 1 if c.get("enabled", True) else 0, now, now),
                )
                counts["companies"] += cur.rowcount

            names = {r[0].lower() for r in conn.execute("SELECT name FROM saved_searches")}
            for ss in data.get("saved_searches") or []:
                name = str(ss.get("name") or "").strip()
                if not name or name.lower() in names:
                    continue
                params = SearchParams.model_validate(ss.get("params") or {})
                conn.execute(
                    "INSERT INTO saved_searches (name, params_json, last_viewed_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (name, params.model_dump_json(), now, now, now),
                )
                names.add(name.lower())
                counts["saved_searches"] += 1

            for h in data.get("hidden") or []:
                if h.get("key"):
                    cur = conn.execute("INSERT OR IGNORE INTO hidden (key, hidden_at) VALUES (?, ?)",
                                       (h["key"], h.get("hidden_at") or now))
                    counts["hidden"] += cur.rowcount

            for t in data.get("tracked") or []:
                if _import_tracked(conn, t, now):
                    counts["tracked"] += 1
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Couldn't read that backup: {exc}") from exc

    if counts["companies"]:
        sync_manager.request(None, trigger="manual")
    return counts


def _import_tracked(conn: sqlite3.Connection, t: dict[str, Any], now: str) -> bool:
    p, a = t["posting"], t["application"]
    row = conn.execute("SELECT id FROM postings WHERE key = ?", (p["key"],)).fetchone()
    if row:
        posting_id = row["id"]
        if conn.execute("SELECT 1 FROM applications WHERE posting_id = ?", (posting_id,)).fetchone():
            return False
    else:
        company_id = None
        parts = p["key"].split(":", 2)
        if p["source"] != "manual" and len(parts) == 3:
            c = conn.execute("SELECT id FROM companies WHERE ats = ? AND token = ?", (parts[0], parts[1])).fetchone()
            company_id = c["id"] if c else None
        posting_id = conn.execute(
            """
            INSERT INTO postings (key, company_id, source, ext_id, company, title, location, department, url, posted_at,
                seniority, workplace, employment_type, salary, description, description_fetched, baseline,
                first_seen_at, last_seen_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
            """,
            (p["key"], company_id, p["source"], p.get("ext_id") or "", p["company"], p["title"], p.get("location") or "",
             p.get("department") or "", p.get("url") or "", p.get("posted_at"), p.get("seniority") or "mid",
             p.get("workplace") or "onsite", p.get("employment_type") or "full_time", p.get("salary") or "",
             p.get("description") or "", p.get("first_seen_at") or now, now, p.get("closed_at")),
        ).lastrowid
    app_id = conn.execute(
        """
        INSERT INTO applications (posting_id, status, notes, next_step, follow_up_on, closes_on, applied_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (posting_id, a.get("status") or "saved", a.get("notes") or "", a.get("next_step") or "", a.get("follow_up_on"),
         a.get("closes_on"), a.get("applied_at"), a.get("created_at") or now, a.get("updated_at") or now),
    ).lastrowid
    events = t.get("events") or []
    for e in events:
        conn.execute(
            "INSERT INTO application_events (application_id, at, kind, from_status, to_status) VALUES (?, ?, ?, ?, ?)",
            (app_id, e.get("at") or now, e.get("kind") or "status", e.get("from_status"), e.get("to_status")),
        )
    if not events:
        add_event(conn, app_id, "created", None, a.get("status") or "saved")
    return True


@router.delete("/data/hidden")
def unhide_all() -> dict[str, int]:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM hidden")
    return {"unhidden": cur.rowcount}
