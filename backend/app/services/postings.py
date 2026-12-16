"""Loading postings with their tracker state, and tracking them."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from fastapi import HTTPException

from app.schemas import (
    APPLIED_OR_LATER,
    ApplicationEvent,
    ApplicationOut,
    AssessmentOut,
    PostingDetail,
)
from app.services import search
from app.services.boards import ATS_TYPES, fetch_description
from app.services.text import enrich, utc_now_iso


def get_posting_row(conn: sqlite3.Connection, posting_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM postings WHERE id = ?", (posting_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return row


def board_token_for(conn: sqlite3.Connection, row: sqlite3.Row) -> str | None:
    if row["company_id"]:
        c = conn.execute("SELECT token FROM companies WHERE id = ?", (row["company_id"],)).fetchone()
        if c:
            return c["token"]
    parts = row["key"].split(":", 2)
    return parts[1] if len(parts) == 3 else None


def fetch_missing_description(posting_id: int) -> None:
    """Some boards only publish descriptions per posting; fetch and store it the first time it is opened."""
    from app.database import db_session

    with db_session() as conn:
        row = get_posting_row(conn, posting_id)
        if row["description_fetched"] or row["source"] not in ATS_TYPES:
            return
        token = board_token_for(conn, row)
    if not token:
        return
    text = fetch_description(row["source"], token, row["ext_id"])
    if not text:
        return
    p = enrich({
        "title": row["title"], "location": row["location"], "description": text, "salary": row["salary"],
        "workplace": "", "employment_type": row["employment_type"],
    })
    workplace = row["workplace"] if row["workplace"] in ("remote", "hybrid") else p["workplace"]
    with db_session() as conn:
        conn.execute(
            """
            UPDATE postings SET description = ?, description_fetched = 1, years_required = ?,
                salary = CASE WHEN salary = '' THEN ? ELSE salary END, workplace = ?
            WHERE id = ?
            """,
            (text, p["years_required"], p["salary"], workplace, posting_id),
        )


def load_detail(conn: sqlite3.Connection, posting_id: int) -> PostingDetail:
    row = conn.execute(
        search.summary_select() + " WHERE p.id = :id", {"id": posting_id, "new_cutoff": search.new_cutoff()}
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    summary = search.row_to_summary(row)
    description = conn.execute("SELECT description FROM postings WHERE id = ?", (posting_id,)).fetchone()[0]
    app_row = conn.execute("SELECT * FROM applications WHERE posting_id = ?", (posting_id,)).fetchone()
    application = ApplicationOut(**dict(app_row)) if app_row else None
    events: list[ApplicationEvent] = []
    if app_row:
        events = [
            ApplicationEvent(**dict(e))
            for e in conn.execute(
                "SELECT id, at, kind, from_status, to_status FROM application_events WHERE application_id = ? ORDER BY at, id",
                (app_row["id"],),
            ).fetchall()
        ]
    a_row = conn.execute("SELECT * FROM assessments WHERE posting_id = ?", (posting_id,)).fetchone()
    assessment = AssessmentOut(**{k: a_row[k] for k in AssessmentOut.model_fields}) if a_row else None
    return PostingDetail(
        **summary.model_dump(), description=description, application=application, events=events, assessment=assessment
    )


def add_event(conn: sqlite3.Connection, app_id: int, kind: str, from_status: str | None, to_status: str | None) -> None:
    conn.execute(
        "INSERT INTO application_events (application_id, at, kind, from_status, to_status) VALUES (?, ?, ?, ?, ?)",
        (app_id, utc_now_iso(), kind, from_status, to_status),
    )


def track_posting(conn: sqlite3.Connection, posting_id: int, status: str, notes: str = "") -> None:
    """Adds a posting to the tracker, or moves it to `status` if it is already there."""
    get_posting_row(conn, posting_id)
    now = utc_now_iso()
    existing = conn.execute("SELECT * FROM applications WHERE posting_id = ?", (posting_id,)).fetchone()
    if existing:
        if existing["status"] != status:
            set_status(conn, existing, status)
        return
    applied_at = now if status in APPLIED_OR_LATER else None
    app_id = conn.execute(
        """
        INSERT INTO applications (posting_id, status, notes, applied_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (posting_id, status, notes, applied_at, now, now),
    ).lastrowid
    add_event(conn, app_id, "created", None, status)
    conn.execute("UPDATE postings SET viewed_at = COALESCE(viewed_at, ?) WHERE id = ?", (now, posting_id))


def set_status(conn: sqlite3.Connection, app_row: sqlite3.Row, status: str) -> None:
    now = utc_now_iso()
    applied_at = app_row["applied_at"] or (now if status in APPLIED_OR_LATER else None)
    conn.execute(
        "UPDATE applications SET status = ?, applied_at = ?, updated_at = ? WHERE id = ?",
        (status, applied_at, now, app_row["id"]),
    )
    add_event(conn, app_row["id"], "status", app_row["status"], status)


def insert_posting(conn: sqlite3.Connection, data: dict[str, Any], source: str, key: str | None = None,
                   company_id: int | None = None) -> int:
    """Inserts a posting that did not come from a sync (pasted link or manual entry)."""
    now = utc_now_iso()
    p = enrich({
        "title": data["title"].strip(),
        "location": (data.get("location") or "").strip(),
        "description": data.get("description") or "",
        "salary": data.get("salary") or "",
        "workplace": data.get("workplace") or "",
        "employment_type": data.get("employment_type") or "",
        "seniority_hint": data.get("seniority_hint") or "",
    })
    return conn.execute(
        """
        INSERT INTO postings (
            key, company_id, source, ext_id, company, title, location, department, url, posted_at, seniority,
            workplace, employment_type, salary, years_required, description, description_fetched, baseline,
            first_seen_at, last_seen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
        """,
        (
            key or f"manual:{uuid.uuid4().hex}", company_id, source, data.get("ext_id") or "",
            data["company"].strip(), p["title"], p["location"], data.get("department") or "",
            (data.get("url") or "").strip(), data.get("posted_at"), p["seniority"], p["workplace"],
            p["employment_type"], p["salary"], p["years_required"], p["description"], now, now,
        ),
    ).lastrowid
