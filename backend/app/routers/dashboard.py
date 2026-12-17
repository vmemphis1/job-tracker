from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Query

from app.database import db_session, get_all_settings, local_today_iso
from app.services.lifecycle import LISTING_STATUSES, sync_job_lifecycle
from app.services.scheduler import scan_manager

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

DONE_STATUSES = {"Applied", "Online assessment", "Interviewing", "Offer", "Rejected", "Skipped", "Not for me"}
ACTIVE_PIPELINE_STATUSES = {"Applied", "Online assessment", "Interviewing", "Offer"}


@router.get("")
def get_dashboard(deadline_days: int = Query(default=21, ge=1, le=90)) -> dict[str, Any]:
    today = date.today()
    today_iso = local_today_iso()
    with db_session() as conn:
        sync_job_lifecycle(conn, today_iso=today_iso)
        settings = get_all_settings(conn)

        listing_ph = ",".join("?" for _ in LISTING_STATUSES)
        tracked_total = conn.execute("SELECT COUNT(*) FROM jobs WHERE bucket='tracked'").fetchone()[0]
        applications_total = conn.execute(
            f"SELECT COUNT(*) FROM jobs WHERE bucket='tracked' AND status NOT IN ({listing_ph}, 'Rejected')",
            LISTING_STATUSES,
        ).fetchone()[0]
        rejected_count = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE bucket='tracked' AND status='Rejected'"
        ).fetchone()[0]
        listings_total = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE bucket='tracked' AND status='Not started'"
        ).fetchone()[0]
        new_finds_unreviewed = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE bucket='new_find' AND status='Not started' AND substr(COALESCE(found_date, ''), 1, 10) = ?",
            (today_iso,),
        ).fetchone()[0]
        new_finds_total = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE bucket='new_find' AND substr(COALESCE(found_date, ''), 1, 10) = ?",
            (today_iso,),
        ).fetchone()[0]

        applied_count = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status IN ('Applied', 'Online assessment', 'Interviewing', 'Offer')"
        ).fetchone()[0]
        interviewing_count = conn.execute("SELECT COUNT(*) FROM jobs WHERE status='Interviewing'").fetchone()[0]
        offer_count = conn.execute("SELECT COUNT(*) FROM jobs WHERE status='Offer'").fetchone()[0]

        watchlist_watching = conn.execute(
            "SELECT COUNT(*) FROM watchlist_items WHERE status IN ('Watching', 'Opened')"
        ).fetchone()[0]
        companies_enabled = conn.execute("SELECT COUNT(*) FROM companies WHERE enabled=1").fetchone()[0]
        companies_total = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        seen_jobs = conn.execute("SELECT COUNT(*) FROM seen_keys WHERE kind='job'").fetchone()[0]

        status_rows = conn.execute(
            f"SELECT status, COUNT(*) AS cnt FROM jobs WHERE bucket='tracked' AND status NOT IN ({listing_ph}) GROUP BY status",
            LISTING_STATUSES,
        ).fetchall()
        status_breakdown = {r["status"]: r["cnt"] for r in status_rows}

        region_rows = conn.execute(
            "SELECT COALESCE(NULLIF(region, ''), 'Other') AS reg, COUNT(*) AS cnt "
            "FROM jobs WHERE bucket='tracked' AND status='Not started' GROUP BY reg ORDER BY cnt DESC"
        ).fetchall()
        region_breakdown = [{"region": r["reg"], "count": r["cnt"]} for r in region_rows]

        # Upcoming deadlines (jobs only, non-expired)
        deadlines: list[dict[str, Any]] = []
        job_dl_rows = conn.execute(
            """
            SELECT id, bucket, priority, company, role, region, location, closes_date, status, link
            FROM jobs
            WHERE bucket IN ('tracked', 'new_find') AND closes_date IS NOT NULL AND closes_date != ''
            """
        ).fetchall()
        for r in job_dl_rows:
            if r["status"] in DONE_STATUSES:
                continue
            try:
                cd = date.fromisoformat(r["closes_date"][:10])
            except ValueError:
                continue
            left = (cd - today).days
            if 0 <= left <= deadline_days:
                deadlines.append({
                    "kind": "job",
                    "id": r["id"],
                    "bucket": r["bucket"],
                    "priority": r["priority"],
                    "org": r["company"],
                    "title": r["role"],
                    "region_or_city": r["region"] or r["location"],
                    "closes_date": cd.isoformat(),
                    "days_left": left,
                    "status": r["status"],
                    "link": r["link"],
                })

        deadlines.sort(key=lambda x: (x["days_left"], x["priority"]))

        recent_finds = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, priority, company, role, location, region, level, pay, posted_date, closes_date, found_date, source, status, link, why_fits
                FROM jobs
                WHERE bucket='new_find' AND status='Not started' AND substr(COALESCE(found_date, ''), 1, 10) = ?
                ORDER BY COALESCE(found_date, created_at) DESC, priority ASC, id DESC
                LIMIT 6
                """,
                (today_iso,),
            ).fetchall()
        ]

        watchlist_highlights = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, priority, company, program, location, expected_open, status, link
                FROM watchlist_items
                WHERE status IN ('Watching', 'Opened')
                ORDER BY priority ASC, id ASC
                LIMIT 6
                """
            ).fetchall()
        ]

        has_imported = bool(
            conn.execute("SELECT 1 FROM settings WHERE key = '_excel_imported'").fetchone()
            or conn.execute("SELECT 1 FROM jobs WHERE source = 'Excel import' LIMIT 1").fetchone()
        )

        last_scan_row = conn.execute("SELECT * FROM scan_runs ORDER BY id DESC LIMIT 1").fetchone()
        last_scan = None
        if last_scan_row:
            d = dict(last_scan_row)
            d["summary"] = json.loads(d.pop("summary_json", "{}") or "{}")
            d["include_jobs"] = bool(d["include_jobs"])
            d["include_phd"] = bool(d["include_phd"])
            last_scan = d

    return {
        "kpis": {
            "tracked_total": tracked_total,
            "applications_total": applications_total,
            "rejected_count": rejected_count,
            "listings_total": listings_total,
            "new_finds_unreviewed": new_finds_unreviewed,
            "new_finds_total": new_finds_total,
            "applied_count": applied_count,
            "interviewing_count": interviewing_count,
            "offer_count": offer_count,
            "watchlist_watching": watchlist_watching,
            "companies_enabled": companies_enabled,
            "companies_total": companies_total,
            "seen_jobs": seen_jobs,
        },
        "status_breakdown": status_breakdown,
        "region_breakdown": region_breakdown,
        "upcoming_deadlines": deadlines,
        "recent_new_finds": recent_finds,
        "watchlist_highlights": watchlist_highlights,
        "has_imported": has_imported,
        "last_scan": last_scan,
        "scan_status": scan_manager.get_status(),
        "schedule_enabled": settings.schedule_config.enabled,
        "llm_enabled": settings.llm_config.enabled,
    }
