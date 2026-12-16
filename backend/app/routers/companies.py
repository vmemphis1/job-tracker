from __future__ import annotations

import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import db_session
from app.schemas import BoardCandidate, CompanyCreate, CompanyOut, CompanyUpdate
from app.services.boards import LookupFailed, board_display_url, board_name, lookup_boards
from app.services.sync import sync_manager
from app.services.text import utc_now_iso

router = APIRouter(prefix="/api/companies", tags=["companies"])


class LookupRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)


def _out(row: sqlite3.Row) -> CompanyOut:
    d = dict(row)
    return CompanyOut(
        id=d["id"],
        name=d["name"],
        ats=d["ats"],
        token=d["token"],
        enabled=bool(d["enabled"]),
        board_url=board_display_url(d["ats"], d["token"]),
        open_jobs=d.get("open_jobs") or 0,
        last_synced_at=d["last_synced_at"],
        last_error=d["last_error"],
        created_at=d["created_at"],
    )


_SELECT = """
SELECT c.*, (SELECT COUNT(*) FROM postings p WHERE p.company_id = c.id AND p.closed_at IS NULL) AS open_jobs
FROM companies c
"""


def _get(conn: sqlite3.Connection, company_id: int) -> sqlite3.Row:
    row = conn.execute(_SELECT + " WHERE c.id = ?", (company_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Company not found")
    return row


@router.get("", response_model=list[CompanyOut])
def list_companies() -> list[CompanyOut]:
    with db_session() as conn:
        return [_out(r) for r in conn.execute(_SELECT + " ORDER BY lower(c.name)").fetchall()]


@router.post("/lookup", response_model=list[BoardCandidate])
def lookup(req: LookupRequest) -> list[BoardCandidate]:
    """Finds a company's job board from a careers link or its name."""
    try:
        found = lookup_boards(req.query)
    except LookupFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    with db_session() as conn:
        following = {
            (r["ats"], r["token"].lower()): r["id"] for r in conn.execute("SELECT id, ats, token FROM companies")
        }
    return [BoardCandidate(**f, company_id=following.get((f["ats"], f["token"].lower()))) for f in found]


@router.post("", response_model=CompanyOut, status_code=201)
def follow_company(payload: CompanyCreate) -> CompanyOut:
    token = payload.token.strip()
    name = payload.name.strip() or board_name(payload.ats, token)
    now = utc_now_iso()
    with db_session() as conn:
        try:
            new_id = conn.execute(
                "INSERT INTO companies (name, ats, token, enabled, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
                (name, payload.ats, token, now, now),
            ).lastrowid
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"You already follow that {payload.ats} board.") from exc
        row = _get(conn, new_id)
    sync_manager.request([new_id], trigger="company")
    return _out(row)


@router.patch("/{company_id}", response_model=CompanyOut)
def update_company(company_id: int, payload: CompanyUpdate) -> CompanyOut:
    data = payload.model_dump(exclude_unset=True)
    with db_session() as conn:
        before = _get(conn, company_id)
        if "name" in data:
            data["name"] = data["name"].strip()
            conn.execute("UPDATE postings SET company = ? WHERE company_id = ?", (data["name"], company_id))
        if "enabled" in data:
            data["enabled"] = 1 if data["enabled"] else 0
        if data:
            data["updated_at"] = utc_now_iso()
            sets = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE companies SET {sets} WHERE id = ?", (*data.values(), company_id))
        row = _get(conn, company_id)
    if data.get("enabled") == 1 and not before["enabled"]:
        sync_manager.request([company_id], trigger="company")
    return _out(row)


@router.delete("/{company_id}", status_code=204)
def unfollow_company(company_id: int) -> None:
    """Stops following a company. Jobs you tracked from it stay in your tracker."""
    with db_session() as conn:
        _get(conn, company_id)
        conn.execute(
            """
            DELETE FROM postings WHERE company_id = ?
              AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.posting_id = postings.id)
            """,
            (company_id,),
        )
        conn.execute("DELETE FROM companies WHERE id = ?", (company_id,))
