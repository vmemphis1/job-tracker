from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import db_session
from app.schemas import (
    AppStatus,
    ApplicationUpdate,
    LinkPreview,
    ManualJobCreate,
    PostingDetail,
    TrackerItem,
    TrackRequest,
)
from app.services import search
from app.services.boards import board_name, fetch_single_posting, parse_board_link
from app.services.postings import insert_posting, load_detail, set_status, track_posting
from app.services.sync import posting_key
from app.services.text import utc_now_iso

router = APIRouter(prefix="/api/tracker", tags=["tracker"])


class LinkRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    status: AppStatus = "saved"


@router.get("", response_model=list[TrackerItem])
def list_tracked() -> list[TrackerItem]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM applications ORDER BY updated_at DESC, id DESC"
        ).fetchall()
        if not rows:
            return []
        summaries = {
            s.id: s
            for s in (
                search.row_to_summary(r)
                for r in conn.execute(
                    search.summary_select() + " WHERE a.id IS NOT NULL", {"new_cutoff": search.new_cutoff()}
                ).fetchall()
            )
        }
    return [TrackerItem(**dict(r), posting=summaries[r["posting_id"]]) for r in rows if r["posting_id"] in summaries]


@router.post("", response_model=PostingDetail)
def track(req: TrackRequest) -> PostingDetail:
    with db_session() as conn:
        track_posting(conn, req.posting_id, req.status)
        return load_detail(conn, req.posting_id)


@router.post("/manual", response_model=PostingDetail, status_code=201)
def add_manual_job(payload: ManualJobCreate) -> PostingDetail:
    """Tracks a job you found somewhere else (another job site, a referral, an email)."""
    with db_session() as conn:
        posting_id = insert_posting(conn, payload.model_dump(), source="manual")
        track_posting(conn, posting_id, payload.status, notes=payload.notes.strip())
        return load_detail(conn, posting_id)


def _existing_for_link(conn, url: str) -> tuple[dict | None, int | None]:
    parsed = parse_board_link(url)
    if not parsed or not parsed["job_id"]:
        return parsed, None
    key = posting_key(parsed["ats"], parsed["token"], parsed["job_id"])
    row = conn.execute("SELECT id FROM postings WHERE key = ?", (key,)).fetchone()
    return parsed, row["id"] if row else None


@router.post("/preview-link", response_model=LinkPreview)
def preview_link(req: LinkRequest) -> LinkPreview:
    """Looks up a pasted job link so the form can fill itself in."""
    with db_session() as conn:
        parsed, posting_id = _existing_for_link(conn, req.url)
        if posting_id:
            d = load_detail(conn, posting_id)
            return LinkPreview(supported=True, posting_id=posting_id, title=d.title, company=d.company,
                               location=d.location, description=d.description[:600],
                               application_status=d.application_status)
    if not parsed or not parsed["job_id"]:
        return LinkPreview(supported=False)
    fetched = fetch_single_posting(parsed["ats"], parsed["token"], parsed["job_id"])
    if not fetched:
        return LinkPreview(supported=False)
    return LinkPreview(supported=True, title=fetched["title"], company=board_name(parsed["ats"], parsed["token"]),
                       location=fetched["location"], description=(fetched["description"] or "")[:600])


@router.post("/from-link", response_model=PostingDetail, status_code=201)
def track_from_link(req: LinkRequest) -> PostingDetail:
    """Tracks a job from a Greenhouse, Lever, Ashby or SmartRecruiters link, with its full details."""
    with db_session() as conn:
        parsed, posting_id = _existing_for_link(conn, req.url)
        if posting_id:
            track_posting(conn, posting_id, req.status)
            return load_detail(conn, posting_id)
    if not parsed or not parsed["job_id"]:
        raise HTTPException(status_code=400, detail="That link isn't a job on a supported board. Add it by hand instead.")
    fetched = fetch_single_posting(parsed["ats"], parsed["token"], parsed["job_id"])
    if not fetched:
        raise HTTPException(status_code=404, detail="Couldn't find that job. It may have closed.")
    with db_session() as conn:
        company = conn.execute(
            "SELECT id, name FROM companies WHERE ats = ? AND token = ?", (parsed["ats"], parsed["token"])
        ).fetchone()
        name = company["name"] if company else board_name(parsed["ats"], parsed["token"])
        posting_id = insert_posting(
            conn,
            {**fetched, "company": name},
            source=parsed["ats"],
            key=posting_key(parsed["ats"], parsed["token"], parsed["job_id"]),
            company_id=company["id"] if company else None,
        )
        track_posting(conn, posting_id, req.status)
        return load_detail(conn, posting_id)


@router.patch("/{app_id}", response_model=PostingDetail)
def update_application(app_id: int, payload: ApplicationUpdate) -> PostingDetail:
    data = payload.model_dump(exclude_unset=True)
    with db_session() as conn:
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Not in your tracker")
        status = data.pop("status", None)
        if status and status != row["status"]:
            set_status(conn, row, status)
        for date_field in ("follow_up_on", "closes_on", "applied_at"):
            if date_field in data and data[date_field] == "":
                data[date_field] = None
        if data:
            data["updated_at"] = utc_now_iso()
            sets = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE applications SET {sets} WHERE id = ?", (*data.values(), app_id))
        return load_detail(conn, row["posting_id"])


@router.delete("/{app_id}", status_code=204)
def untrack(app_id: int) -> None:
    with db_session() as conn:
        row = conn.execute(
            "SELECT a.posting_id, p.source, p.company_id FROM applications a JOIN postings p ON p.id = a.posting_id "
            "WHERE a.id = ?",
            (app_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Not in your tracker")
        conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
        # Jobs that only exist because you tracked them (added by hand or from a link) go with it.
        if row["source"] == "manual" or row["company_id"] is None:
            conn.execute("DELETE FROM postings WHERE id = ?", (row["posting_id"],))
