from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session, employer_key, utc_now_iso
from app.schemas import CompanyCreate, CompanyOut, CompanyUpdate, EmployerPreference, EmployerPreferenceUpdate
from app.services.discovery import board_from_link
from app.services.scanner import board_error, test_company_board

router = APIRouter(prefix="/api/companies", tags=["companies"])


def _row_to_company(row: sqlite3.Row) -> CompanyOut:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    return CompanyOut(**d)


@router.get("/preferences", response_model=list[EmployerPreference])
def list_preferences() -> list[EmployerPreference]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT name, preference FROM employer_preferences ORDER BY name_key"
        ).fetchall()
    return [EmployerPreference(**dict(row)) for row in rows]


@router.put("/preferences", status_code=204)
def update_preference(payload: EmployerPreferenceUpdate) -> None:
    name = " ".join(payload.name.split())
    key = employer_key(name)
    if not key:
        raise HTTPException(status_code=422, detail="Enter an employer name.")
    board = payload.board and (payload.board.ats, payload.board.token.strip())
    if payload.board_link.strip():
        board = board_from_link(payload.board_link)
        if not board:
            raise HTTPException(
                status_code=422,
                detail="Enter a link to a job board on Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Workday or PageUp.",
            )
    now = utc_now_iso()
    with db_session() as conn:
        # The board and preference change together, including when two requests overlap.
        conn.execute("BEGIN IMMEDIATE")
        if board:
            ats, token = board
            if not token or payload.preference != "favourite":
                raise HTTPException(status_code=422, detail="Enter a board token for the favourite employer.")
            existing = conn.execute("SELECT name FROM companies WHERE ats=? AND token=?", board).fetchone()
            if existing and employer_key(existing["name"]) != key:
                raise HTTPException(status_code=409, detail="This job board belongs to another employer.")
            conn.execute(
                """INSERT OR IGNORE INTO companies (name, ats, token, sector, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, ats, token, payload.board.sector.strip() if payload.board else "", now, now),
            )
        if payload.preference:
            conn.execute(
                """INSERT INTO employer_preferences (name_key, name, preference) VALUES (?, ?, ?)
                   ON CONFLICT(name_key) DO UPDATE SET name=excluded.name, preference=excluded.preference""",
                (key, name, payload.preference),
            )
        else:
            conn.execute("DELETE FROM employer_preferences WHERE name_key=?", (key,))
        conn.execute(
            "UPDATE companies SET enabled=?, targeted=?, updated_at=? WHERE employer_key(name)=?",
            (int(payload.preference != "avoid"), int(payload.preference == "favourite"), now, key),
        )


@router.get("", response_model=list[CompanyOut])
def list_companies(
    ats: str | None = None,
    sector: str | None = None,
    enabled: bool | None = None,
    q: str | None = None,
) -> list[CompanyOut]:
    clauses: list[str] = []
    params: list[Any] = []
    if ats:
        clauses.append("lower(ats) = lower(?)")
        params.append(ats)
    if sector:
        clauses.append("lower(sector) = lower(?)")
        params.append(sector)
    if enabled is not None:
        clauses.append("enabled = ?")
        params.append(1 if enabled else 0)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(name LIKE ? OR token LIKE ? OR sector LIKE ?)")
        params.extend([like, like, like])
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM companies {where_sql} ORDER BY lower(name) ASC",
            params,
        ).fetchall()
    return [_row_to_company(r) for r in rows]


@router.post("", response_model=CompanyOut, status_code=201)
def create_company(payload: CompanyCreate) -> CompanyOut:
    now = utc_now_iso()
    with db_session() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO companies (name, ats, token, sector, enabled, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.name.strip(),
                    payload.ats,
                    payload.token.strip(),
                    payload.sector.strip(),
                    1 if payload.enabled else 0,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=409, detail="A company with that ATS and board token already exists."
            ) from exc
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_company(row)


@router.post("/import-json")
def import_companies_json(items: list[CompanyCreate]) -> dict[str, int]:
    now = utc_now_iso()
    added = 0
    skipped = 0
    with db_session() as conn:
        for c in items:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO companies (name, ats, token, sector, enabled, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    c.name.strip(),
                    c.ats,
                    c.token.strip(),
                    c.sector.strip(),
                    1 if c.enabled else 0,
                    now,
                    now,
                ),
            )
            if cur.rowcount:
                added += 1
            else:
                skipped += 1
    return {"added": added, "skipped": skipped}


@router.patch("/{company_id}", response_model=CompanyOut)
def update_company(company_id: int, payload: CompanyUpdate) -> CompanyOut:
    data = payload.model_dump(exclude_unset=True)
    if not data:
        with db_session() as conn:
            row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Company not found")
            return _row_to_company(row)

    if "enabled" in data:
        data["enabled"] = 1 if data["enabled"] else 0
    data["updated_at"] = utc_now_iso()

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM companies WHERE id = ?", (company_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Company not found")
        sets = ", ".join(f"{k} = ?" for k in data.keys())
        try:
            conn.execute(f"UPDATE companies SET {sets} WHERE id = ?", (*data.values(), company_id))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Duplicate ATS + token combination.") from exc
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return _row_to_company(row)


@router.post("/{company_id}/test")
def test_company(company_id: int) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Company not found")
        company = dict(row)

    now = utc_now_iso()
    try:
        res = test_company_board(company)
        with db_session() as conn:
            conn.execute(
                "UPDATE companies SET last_scanned_at=?, last_job_count=?, last_error=NULL, updated_at=? WHERE id=?",
                (now, res["total_jobs"], now, company_id),
            )
        return {"ok": True, **res}
    except Exception as exc:  # noqa: BLE001
        err_msg = board_error(company, exc)[:240]
        with db_session() as conn:
            conn.execute(
                "UPDATE companies SET last_scanned_at=?, last_error=?, updated_at=? WHERE id=?",
                (now, err_msg, now, company_id),
            )
        return {"ok": False, "error": err_msg, "total_jobs": 0, "sample": []}


@router.delete("/{company_id}", status_code=204)
def delete_company(company_id: int) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM companies WHERE id = ?", (company_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Company not found")
