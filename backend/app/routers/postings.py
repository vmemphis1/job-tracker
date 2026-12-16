from __future__ import annotations

import re
from collections import Counter

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session, load_llm_config, load_profile
from app.schemas import AssessmentOut, ManualPostingUpdate, PostingDetail, SearchParams, SearchRequest, SearchResponse
from app.services import search
from app.services.llm import assess_fit
from app.services.locations import suggestion_names
from app.services.postings import fetch_missing_description, get_posting_row, load_detail
from app.services.sync import sync_manager
from app.services.text import enrich, utc_now_iso

router = APIRouter(prefix="/api/postings", tags=["postings"])

_location_cache: dict[str, object] = {"version": -1, "counts": Counter()}


@router.post("/search", response_model=SearchResponse)
def search_postings(req: SearchRequest) -> SearchResponse:
    with db_session() as conn:
        total, items = search.search(conn, req.params, req.offset, req.limit)
    return SearchResponse(total=total, items=items)


@router.post("/mark-seen")
def mark_all_seen(params: SearchParams) -> dict[str, int]:
    """Marks every job matching a search as seen."""
    with db_session() as conn:
        built = search.build(params, ["p.viewed_at IS NULL"])
        cur = conn.execute(
            f"UPDATE postings SET viewed_at = :now WHERE id IN "
            f"(SELECT p.id FROM {built.from_sql} WHERE {' AND '.join(built.where)})",
            {**built.args, "now": utc_now_iso()},
        )
    return {"updated": cur.rowcount}


@router.get("/locations", response_model=list[str])
def location_suggestions(prefix: str = Query(default="", max_length=80)) -> list[str]:
    """Place names for the "Where" box, built from the locations of open jobs."""
    if _location_cache["version"] != sync_manager.version:
        counts: Counter[str] = Counter()
        with db_session() as conn:
            for (loc,) in conn.execute("SELECT location FROM postings WHERE closed_at IS NULL AND location != ''"):
                for part in re.split(r"[;,|/()]| - | – ", loc):
                    part = part.strip()
                    if 2 < len(part) <= 40 and not part.isupper() and not re.search(r"\d", part):
                        counts[part] += 1
        _location_cache.update(version=sync_manager.version, counts=counts)
    counts = _location_cache["counts"]  # type: ignore[assignment]
    needle = prefix.strip().lower()
    names = {n: 10_000 for n in suggestion_names()}
    names.update({k: v for k, v in counts.items() if k not in names})  # type: ignore[union-attr]
    matches = [n for n in names if not needle or n.lower().startswith(needle)]
    if needle:
        matches += [n for n in names if needle in n.lower() and n not in matches]
    matches.sort(key=lambda n: (not n.lower().startswith(needle), -names[n]))
    return matches[:8]


@router.get("/{posting_id}", response_model=PostingDetail)
def get_posting(posting_id: int) -> PostingDetail:
    fetch_missing_description(posting_id)
    with db_session() as conn:
        return load_detail(conn, posting_id)


@router.post("/{posting_id}/seen", status_code=204)
def mark_seen(posting_id: int) -> None:
    with db_session() as conn:
        get_posting_row(conn, posting_id)
        conn.execute("UPDATE postings SET viewed_at = COALESCE(viewed_at, ?) WHERE id = ?", (utc_now_iso(), posting_id))


@router.post("/{posting_id}/unseen", status_code=204)
def mark_unseen(posting_id: int) -> None:
    with db_session() as conn:
        get_posting_row(conn, posting_id)
        conn.execute("UPDATE postings SET viewed_at = NULL WHERE id = ?", (posting_id,))


@router.post("/{posting_id}/hide", status_code=204)
def hide_posting(posting_id: int) -> None:
    with db_session() as conn:
        row = get_posting_row(conn, posting_id)
        conn.execute("INSERT OR IGNORE INTO hidden (key, hidden_at) VALUES (?, ?)", (row["key"], utc_now_iso()))


@router.delete("/{posting_id}/hide", status_code=204)
def unhide_posting(posting_id: int) -> None:
    with db_session() as conn:
        row = get_posting_row(conn, posting_id)
        conn.execute("DELETE FROM hidden WHERE key = ?", (row["key"],))


@router.patch("/{posting_id}", response_model=PostingDetail)
def update_manual_posting(posting_id: int, payload: ManualPostingUpdate) -> PostingDetail:
    """Edits a job you added by hand. Jobs from a board are kept as the board lists them."""
    data = {k: v.strip() for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    with db_session() as conn:
        row = get_posting_row(conn, posting_id)
        if row["source"] != "manual":
            raise HTTPException(status_code=400, detail="Only jobs you added by hand can be edited.")
        if not data:
            return load_detail(conn, posting_id)
        if data.get("title") == "" or data.get("company") == "":
            raise HTTPException(status_code=422, detail="Title and company cannot be empty.")
        merged = {**dict(row), **data}
        p = enrich({**merged, "workplace": "", "employment_type": "", "salary": ""})
        data.update({k: p[k] for k in ("seniority", "workplace", "employment_type", "salary", "years_required")})
        sets = ", ".join(f"{k} = ?" for k in data)
        conn.execute(f"UPDATE postings SET {sets} WHERE id = ?", (*data.values(), posting_id))
        return load_detail(conn, posting_id)


@router.post("/{posting_id}/assess", response_model=AssessmentOut)
def assess_posting(posting_id: int) -> AssessmentOut:
    fetch_missing_description(posting_id)
    with db_session() as conn:
        cfg = load_llm_config(conn)
        if not cfg.enabled:
            raise HTTPException(status_code=400, detail="Turn on the AI fit check in Settings first.")
        profile = load_profile(conn)
        posting = dict(get_posting_row(conn, posting_id))
    try:
        result = assess_fit(posting, profile, cfg)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"The AI request failed: {exc}") from exc
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO assessments (posting_id, fit, summary, why_fits, watch_outs, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (posting_id, result["fit"], result["summary"], result["why_fits"], result["watch_outs"], result["model"], now),
        )
    return AssessmentOut(**result, created_at=now)
