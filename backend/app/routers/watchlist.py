from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session, local_today_iso, save_setting, utc_now_iso
from app.schemas import JobOut, ProgramFilters, WatchlistCreate, WatchlistOut, WatchlistPromoteRequest, WatchlistUpdate
from app.services import program_scan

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
            f"SELECT * FROM watchlist_items {where_sql}",
            params,
        ).fetchall()
    items = [_row_to_item(row) for row in rows]
    return sorted(items, key=opening_sort_key)


def opening_sort_key(item: WatchlistOut) -> tuple[bool, date, str]:
    opening = item.opening
    today = local_today_iso()
    live = (item.status in ("Watching", "Opened") and
            (not item.closes_date or item.closes_date >= today) and
            (not item.confirmed_open_date or item.confirmed_open_date <= date.today()) and
            (item.status == "Opened" or bool(item.confirmed_open_date and item.closes_date)))
    return (not live, opening.date if opening else date.max, item.company.casefold())


@router.get("/scan")
def last_program_scan():
    with db_session() as conn:
        return program_scan.latest(conn)


@router.put("/scan/filters")
def update_program_filters(filters: ProgramFilters):
    with db_session() as conn:
        save_setting(conn, "program_filters", filters.model_dump())
        return program_scan.latest(conn)


@router.post("/scan")
def scan_programs():
    result = program_scan.scan()
    if result is None:
        raise HTTPException(status_code=409, detail="A Watchlist check is already running.")
    return result


@router.post("", response_model=WatchlistOut, status_code=201)
def create_watchlist_item(payload: WatchlistCreate) -> WatchlistOut:
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        saved = conn.execute(
            "SELECT * FROM watchlist_items WHERE employer_key(company)=employer_key(?) AND employer_key(program)=employer_key(?) AND link=?",
            (payload.company, payload.program, payload.link.strip()),
        ).fetchone()
        if saved:
            return _row_to_item(saved)
        cur = conn.execute(
            """
            INSERT INTO watchlist_items (
                priority, company, program, location, track, expected_open, closes_date,
                confirmed_open_date, previous_open_date, previous_open_source,
                why_watch, eligibility_notes, link, status, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.priority, payload.company.strip(), payload.program.strip(),
                payload.location.strip(), payload.track.strip(), payload.expected_open.strip(), payload.closes_date,
                payload.confirmed_open_date.isoformat() if payload.confirmed_open_date else None,
                payload.previous_open_date.isoformat() if payload.previous_open_date else None,
                payload.previous_open_source.strip(),
                payload.why_watch.strip(), payload.eligibility_notes.strip(), payload.link.strip(),
                payload.status.strip() or "Watching", payload.notes.strip(), now, now,
            ),
        )
        row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (cur.lastrowid,)).fetchone()
        if row["status"] == "Applied":
            _track_program(conn, row, WatchlistPromoteRequest(status="Applied", level=""))
        return _row_to_item(row)


@router.patch("/{item_id}", response_model=WatchlistOut)
def update_watchlist_item(item_id: int, payload: WatchlistUpdate) -> WatchlistOut:
    data = payload.model_dump(mode="json", exclude_unset=True)
    if "previous_open_source" in data:
        data["previous_open_source"] = (data["previous_open_source"] or "").strip()
    if not data:
        with db_session() as conn:
            row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Watchlist item not found")
            return _row_to_item(row)

    data["updated_at"] = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Watchlist item not found")
        if any(data[k] != existing[k] for k in ("link", "company", "program", "status") if k in data):
            data.update(checked_at=None, posting_link=None)
        sets = ", ".join(f"{k} = ?" for k in data.keys())
        conn.execute(f"UPDATE watchlist_items SET {sets} WHERE id = ?", (*data.values(), item_id))
        row = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        if "closes_date" in data:
            key = f"watchlist:{item_id}"
            conn.execute(
                "UPDATE jobs SET closes_date=? WHERE dedupe_key=? OR dedupe_key LIKE ?",
                (row["closes_date"] or None, key, key + ":%"),
            )
        if data.get("status") == "Applied":
            _track_program(conn, row, WatchlistPromoteRequest(status="Applied", level=""))
        return _row_to_item(row)


@router.post("/{item_id}/promote", response_model=JobOut)
def promote_watchlist_to_job(item_id: int, req: WatchlistPromoteRequest) -> JobOut:
    """Create a tracked Job from an opened Watchlist program and mark the watchlist item as Opened."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        w = conn.execute("SELECT * FROM watchlist_items WHERE id = ?", (item_id,)).fetchone()
        if not w:
            raise HTTPException(status_code=404, detail="Watchlist item not found")
        return _track_program(conn, w, req)


def _track_program(conn: sqlite3.Connection, w: sqlite3.Row, req: WatchlistPromoteRequest) -> JobOut:
    now = utc_now_iso()
    item_id = w["id"]
    key = f"watchlist:{item_id}"
    existing = conn.execute(
        "SELECT * FROM jobs WHERE dedupe_key=? OR dedupe_key LIKE ?", (key, key + ":%")
    ).fetchone()
    applied = req.status == "Applied"
    if existing:
        if applied and existing["status"] in ("Not started", "Shortlisted", "In progress"):
            conn.execute(
                "UPDATE jobs SET status='Applied', applied_at=?, updated_at=? WHERE id=?",
                (now, now, existing["id"]),
            )
        job_id = existing["id"]
    else:
        cur = conn.execute(
            """
            INSERT INTO jobs (
                bucket, dedupe_key, priority, company, role, location, region, track, level,
                why_fits, watch_outs, pay, closes_date, found_date, source, link, status, notes,
                applied_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Not stated', ?, ?, 'Watchlist', ?, ?, ?, ?, ?, ?)
            """,
            (
                "new_find" if req.status == "Not started" else "tracked",
                key, w["priority"], w["company"], w["program"], w["location"],
                req.region, w["track"], req.level, w["why_watch"], w["eligibility_notes"],
                w["closes_date"] or None, local_today_iso(), w["link"], req.status, w["notes"],
                now if applied else None, now, now,
            ),
        )
        job_id = cur.lastrowid
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    status = "Applied" if row["applied_at"] else "Opened"
    conn.execute("UPDATE watchlist_items SET status=?, updated_at=? WHERE id=?", (status, now, item_id))
    return JobOut(**dict(row))


@router.delete("/{item_id}", status_code=204)
def delete_watchlist_item(item_id: int) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM watchlist_items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Watchlist item not found")
