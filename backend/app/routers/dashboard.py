from __future__ import annotations

import json
from collections import Counter
from datetime import date
from typing import Any

from fastapi import APIRouter, Query

from app.database import db_session, get_all_settings, local_today_iso
from app.job_locations import parse_job_locations
from app.routers.watchlist import opening_sort_key
from app.schemas import WatchlistOut
from app.services.lifecycle import AVAILABLE, VISIBLE_NEW_FINDS, LISTING_STATUSES, sync_job_lifecycle
from app.services.scheduler import scan_manager

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

DONE_STATUSES = {"Applied", "Online assessment", "Interviewing", "Offer", "Rejected", "Closed", "Skipped", "Not for me"}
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
        available_count = conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {AVAILABLE}").fetchone()[0]
        recent_count = conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {VISIBLE_NEW_FINDS}").fetchone()[0]
        new_finds_unreviewed = conn.execute(
            f"SELECT COUNT(*) FROM jobs WHERE {VISIBLE_NEW_FINDS} AND substr(COALESCE(found_date, ''), 1, 10) = ?",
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
            "SELECT COUNT(*) FROM watchlist_items WHERE status IN ('Watching', 'Opened') AND (closes_date='' OR closes_date >= date('now','localtime'))"
        ).fetchone()[0]
        companies_enabled = conn.execute("SELECT COUNT(*) FROM companies WHERE enabled=1").fetchone()[0]
        companies_total = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        seen_jobs = conn.execute("SELECT COUNT(*) FROM seen_keys WHERE kind='job'").fetchone()[0]

        status_rows = conn.execute(
            f"SELECT status, COUNT(*) AS cnt FROM jobs WHERE bucket='tracked' AND status NOT IN ({listing_ph}) GROUP BY status",
            LISTING_STATUSES,
        ).fetchall()
        status_breakdown = {r["status"]: r["cnt"] for r in status_rows}

        countries: Counter[str] = Counter()
        for row in conn.execute(f"SELECT location FROM jobs WHERE {AVAILABLE}"):
            places = parse_job_locations(row["location"])
            countries.update({p.country or ("Remote" if p.remote else "Country unspecified") for p in places}
                             or {"Country unspecified"})
        region_breakdown = [{"region": name, "count": count} for name, count in countries.most_common()]

        # Upcoming deadlines (jobs only, non-expired)
        deadlines: list[dict[str, Any]] = []
        job_dl_rows = conn.execute(
            f"""
            SELECT id, bucket, priority, company, role, region, location, closes_date, status, link
            FROM jobs
            WHERE (bucket='tracked' OR ({VISIBLE_NEW_FINDS})) AND closes_date IS NOT NULL AND closes_date != ''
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
                f"SELECT id, company, role, location, found_date FROM jobs WHERE {VISIBLE_NEW_FINDS} ORDER BY COALESCE(found_date, created_at) DESC, id DESC LIMIT 6",
            ).fetchall()
        ]

        watchlist_updated = conn.execute(
            """SELECT max(updated_at) FROM (
                SELECT updated_at FROM watchlist_items
                UNION ALL SELECT updated_at FROM settings WHERE key='program_scan'
            )"""
        ).fetchone()[0]
        watchlist_items = [
            WatchlistOut(**dict(r))
            for r in conn.execute(
                """
                SELECT *
                FROM watchlist_items
                WHERE status IN ('Watching', 'Opened') AND (closes_date='' OR closes_date >= date('now','localtime'))
                """
            ).fetchall()
        ]
        watchlist_highlights = [
            {
                "id": item.id, "company": item.company, "program": item.program,
                "priority": item.priority, "status": item.status, "closes_date": item.closes_date,
                "checked_at": item.checked_at,
                "opening": item.opening,
            }
            for item in sorted(watchlist_items, key=opening_sort_key)[:6]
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
            "available_count": available_count,
            "recent_count": recent_count,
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
        "watchlist_updated": watchlist_updated,
        "has_imported": has_imported,
        "last_scan": last_scan,
        "scan_status": scan_manager.get_status(),
        "schedule_enabled": settings.schedule_config.enabled,
        "llm_enabled": settings.llm_config.enabled,
    }
