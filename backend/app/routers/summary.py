from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter

from app.database import db_session
from app.routers.searches import _out as saved_search_out
from app.routers.sync import sync_status

router = APIRouter(prefix="/api", tags=["summary"])

ACTIVE = ("saved", "applied", "interviewing", "offer")


@router.get("/summary")
def summary() -> dict[str, Any]:
    """Everything the sidebar needs in one request."""
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=3)).isoformat()
    with db_session() as conn:
        by_status = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM applications GROUP BY status")}
        due = conn.execute(
            f"""
            SELECT COUNT(*) FROM applications
            WHERE status IN ({','.join('?' * len(ACTIVE))})
              AND ((follow_up_on IS NOT NULL AND follow_up_on <= ?)
                   OR (status = 'saved' AND closes_on IS NOT NULL AND closes_on BETWEEN ? AND ?))
            """,
            (*ACTIVE, today, today, soon),
        ).fetchone()[0]
        companies = conn.execute(
            "SELECT COUNT(*) AS total, SUM(enabled) AS followed, SUM(last_error IS NOT NULL) AS errors FROM companies"
        ).fetchone()
        open_jobs = conn.execute(
            "SELECT COUNT(*) FROM postings p JOIN companies c ON c.id = p.company_id "
            "WHERE p.closed_at IS NULL AND c.enabled = 1"
        ).fetchone()[0]
        searches = [saved_search_out(conn, r) for r in conn.execute("SELECT * FROM saved_searches ORDER BY lower(name)")]
    return {
        "tracker": {"by_status": by_status, "active": sum(by_status.get(s, 0) for s in ACTIVE), "due": due},
        "companies": {
            "total": companies["total"] or 0,
            "followed": companies["followed"] or 0,
            "errors": companies["errors"] or 0,
        },
        "open_jobs": open_jobs,
        "saved_searches": [s.model_dump() for s in searches],
        "sync": sync_status(),
    }
