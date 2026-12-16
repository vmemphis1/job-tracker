from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.schemas import SavedSearchCreate, SavedSearchOut, SavedSearchUpdate, SearchParams
from app.services import search
from app.services.text import utc_now_iso

router = APIRouter(prefix="/api/searches", tags=["saved searches"])


def _out(conn: sqlite3.Connection, row: sqlite3.Row) -> SavedSearchOut:
    params = SearchParams.model_validate(json.loads(row["params_json"]))
    return SavedSearchOut(
        id=row["id"],
        name=row["name"],
        params=params,
        new_count=search.count_new_since(conn, params, row["last_viewed_at"]),
        last_viewed_at=row["last_viewed_at"],
        created_at=row["created_at"],
    )


def _get(conn: sqlite3.Connection, search_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM saved_searches WHERE id = ?", (search_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return row


@router.get("", response_model=list[SavedSearchOut])
def list_saved() -> list[SavedSearchOut]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM saved_searches ORDER BY lower(name)").fetchall()
        return [_out(conn, r) for r in rows]


@router.post("", response_model=SavedSearchOut, status_code=201)
def create_saved(payload: SavedSearchCreate) -> SavedSearchOut:
    now = utc_now_iso()
    with db_session() as conn:
        new_id = conn.execute(
            "INSERT INTO saved_searches (name, params_json, last_viewed_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), payload.params.model_dump_json(), now, now, now),
        ).lastrowid
        return _out(conn, _get(conn, new_id))


@router.patch("/{search_id}", response_model=SavedSearchOut)
def update_saved(search_id: int, payload: SavedSearchUpdate) -> SavedSearchOut:
    with db_session() as conn:
        row = _get(conn, search_id)
        name = payload.name.strip() if payload.name else row["name"]
        params_json = payload.params.model_dump_json() if payload.params else row["params_json"]
        conn.execute(
            "UPDATE saved_searches SET name = ?, params_json = ?, updated_at = ? WHERE id = ?",
            (name, params_json, utc_now_iso(), search_id),
        )
        return _out(conn, _get(conn, search_id))


@router.post("/{search_id}/opened", response_model=SavedSearchOut)
def mark_opened(search_id: int) -> SavedSearchOut:
    """Resets the "new" count once you have looked at a saved search."""
    with db_session() as conn:
        _get(conn, search_id)
        conn.execute("UPDATE saved_searches SET last_viewed_at = ? WHERE id = ?", (utc_now_iso(), search_id))
        return _out(conn, _get(conn, search_id))


@router.delete("/{search_id}", status_code=204)
def delete_saved(search_id: int) -> None:
    with db_session() as conn:
        _get(conn, search_id)
        conn.execute("DELETE FROM saved_searches WHERE id = ?", (search_id,))
