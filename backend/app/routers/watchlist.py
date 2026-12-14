from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session, local_today_iso, utc_now_iso
from app.schemas import JobOut, WatchlistCreate, WatchlistOut, WatchlistPromoteRequest, WatchlistUpdate
from app.services.scanner import key_for_link

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


def _row_to_item(row: sqlite3.Row) -> WatchlistOut:
    return WatchlistOut(**dict(row))


@router.get("", response_model=list[WatchlistOut])
def list_watchlist(status: str | None = None, priority: str | None = None, q: str | None = None) -> list[WatchlistOut]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("lower(status) = lower(?)")
        params.append(status)
    if priority:
        clauses.append("upper(priority) = upper(?)")
        params.append(priority)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(company LIKE ? OR program LIKE ? OR location LIKE ? OR why_watch LIKE ? OR notes LIKE ?)")
        params.extend([like] * 5)
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM watchlist_items {where_sql} ORDER BY priority ASC, lower(company) ASC",
            params,
        ).fetchall()
    return [_row_to_item(r) for r in rows]


@router.post("", response_model=WatchlistOut, status_code=201)
def create_watchlist_item(payload: WatchlistCreate) -> WatchlistOut:
    now = utc_now_iso()
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO watchlist_items (
                priority, company, program, location, track, expected_open,
                why_watch, eligibility_notes, link, status, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.priority, payload.company.strip(), payload.program.strip(),
                payload.location.strip(), payload.track.strip(), payload.expected_open.strip(),
                payload.why_watch.strip(), payload.eligibility_notes.strip(), payload.link.strip(),
                payload.status.strip() or "Watching", payload.notes.strip(), now, now,
            ),
        )
        row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_item(row)


@router.patch("/{item_id}", response_model=WatchlistOut)
def update_watchlist_item(item_id: int, payload: WatchlistUpdate) -> WatchlistOut:
    data = payload.model_dump(exclude_unset=True)
    if not data:
        with db_session() as conn:
            row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Watchlist item not found")
            return _row_to_item(row)

    data["updated_at"] = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Watchlist item not found")
        sets = ", ".join(f"{k} = ?" for k in data.keys())
        conn.execute(f"UPDATE watchlist_items SET {sets} WHERE id = ?", (*data.values(), item_id))
        row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        return _row_to_item(row)


@router.post("/{item_id}/promote", response_model=JobOut)
def promote_watchlist_to_job(item_id: int, req: WatchlistPromoteRequest) -> JobOut:
    """Create a tracked Job from an opened Watchlist program and mark the watchlist item as Opened."""
    now = utc_now_iso()
    today = local_today_iso()
    with db_session() as conn:
        w = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        if not w:
            raise HTTPException(status_code=404, detail="Watchlist item not found")

        dk = f"watchlist:{item_id}:{key_for_link(w['link'])}" if w["link"] else f"watchlist:{item_id}"
        existing_job = conn.execute("SELECT * FROM jobs WHERE dedupe_key = ?", (dk,)).fetchone()
        if existing_job:
            return JobOut(**dict(existing_job))

        cur = conn.execute(
            """
            INSERT INTO jobs (
                bucket, dedupe_key, priority, company, role, location, region, track, level,
                why_fits, watch_outs, pay, found_date, source, link, status, notes, created_at, updated_at
            ) VALUES ('tracked', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Not stated', ?, 'Watchlist', ?, ?, ?, ?, ?)
            """,
            (
                dk, w["priority"], w["company"], w["program"], w["location"],
                req.region or w["location"], w["track"], req.level, w["why_watch"],
                w["eligibility_notes"], today, w["link"], req.status, w["notes"], now, now,
            ),
        )
        conn.execute("UPDATE watchlist_items SET status='Opened', updated_at=? WHERE id=?", (now, item_id))
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return JobOut(**dict(row))


@router.delete("/{item_id}", status_code=204)
def delete_watchlist_item(item_id: int) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM watchlist_items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Watchlist item not found")
