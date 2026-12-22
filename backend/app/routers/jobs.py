from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session, get_all_settings, local_today_iso, utc_now_iso
from app.job_locations import parse_job_locations
from app.schemas import (
    BulkJobAction,
    JobCreate,
    JobOut,
    JobPromoteRequest,
    JobUpdate,
    ManualJsonJobItem,
)
from app.services.lifecycle import (
    AVAILABLE, VISIBLE_NEW_FINDS, LISTING_STATUSES, refresh_job_details, sync_job_lifecycle,
)
from app.services.llm_service import assess_job_with_llm
from app.services.occupations import infer_track
from app.services.scanner import fetch_saved_ad, key_for_link

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

APPLIED_STATUSES = {"Applied", "Online assessment", "Interviewing", "Offer"}
# Lists leave out the ad itself, which is most of the data and only shown when a job is opened.
LISTED_COLUMNS = ", ".join(name for name in JobOut.model_fields if name != "description")


def _row_to_job(row: sqlite3.Row) -> JobOut:
    return JobOut(**dict(row))


@router.get("", response_model=list[JobOut])
def list_jobs(
    bucket: str = Query(default="tracked"),
    view: str | None = Query(default=None),
    region: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    track: str | None = None,
    level: str | None = None,
    q: str | None = None,
    sort: str = Query(default="priority"),
) -> list[JobOut]:
    order_map = {
        "priority": "priority ASC, COALESCE(fit, 0) DESC, COALESCE(found_date, posted_date, created_at) DESC, company ASC",
        "fit": "COALESCE(fit, 0) DESC, priority ASC, company ASC",
        "found": "date(COALESCE(found_date, created_at)) DESC, id DESC",
        "posted": "COALESCE(posted_date, '') DESC, priority ASC",
        "closes": "CASE WHEN closes_date IS NULL OR closes_date='' THEN 1 ELSE 0 END, closes_date ASC, priority ASC",
        "updated": "updated_at DESC",
        "company": "lower(company) ASC, priority ASC",
    }
    order_sql = order_map.get(sort, order_map["priority"])

    with db_session() as conn:
        today = local_today_iso()
        sync_job_lifecycle(conn, today_iso=today)

        clauses: list[str] = []
        params: list[Any] = []

        if view == "applications":
            ph = ",".join("?" for _ in LISTING_STATUSES)
            clauses.append(f"bucket = 'tracked' AND status NOT IN ({ph})")
            params.extend(LISTING_STATUSES)
        elif view in ("available", "listings"):
            clauses.append(AVAILABLE)
        elif view in ("recent", "new_finds") or bucket == "new_find":
            clauses.append(VISIBLE_NEW_FINDS)
        elif bucket != "all":
            clauses.append("bucket = ?")
            params.append(bucket)

        if status:
            clauses.append("lower(status) = lower(?)")
            params.append(status)
        if priority:
            clauses.append("upper(priority) = upper(?)")
            params.append(priority)
        if track:
            clauses.append("lower(track) = lower(?)")
            params.append(track)
        if level:
            clauses.append("lower(level) = lower(?)")
            params.append(level)
        if q and q.strip():
            like = f"%{q.strip()}%"
            clauses.append(
                "(company LIKE ? OR role LIKE ? OR location LIKE ? OR why_fits LIKE ? OR watch_outs LIKE ? OR notes LIKE ? OR source LIKE ?)"
            )
            params.extend([like] * 7)

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute(f"SELECT {LISTED_COLUMNS} FROM jobs {where_sql} ORDER BY {order_sql}", params).fetchall()
    jobs = [_row_to_job(r) for r in rows]
    if region:
        key = region.casefold()
        jobs = [
            job for job in jobs
            if job.region.casefold() == key
            or any(place.country and place.country.casefold() == key for place in job.locations)
        ]
    return jobs


@router.get("/facets")
def get_job_facets(bucket: str = Query(default="all")) -> dict[str, list[str]]:
    where = "" if bucket == "all" else "WHERE bucket = ?"
    params = [] if bucket == "all" else [bucket]
    with db_session() as conn:
        sync_job_lifecycle(conn)
        regions = sorted({
            place.country
            for row in conn.execute(f"SELECT DISTINCT location FROM jobs {where}", params)
            for place in parse_job_locations(row["location"])
            if place.country
        })
        tracks = [
            r[0]
            for r in conn.execute(
                f"SELECT DISTINCT track FROM jobs {where} ORDER BY track ASC", params
            ).fetchall()
            if r[0]
        ]
        levels = [
            r[0]
            for r in conn.execute(
                f"SELECT DISTINCT level FROM jobs {where} ORDER BY level ASC", params
            ).fetchall()
            if r[0]
        ]
        statuses = [
            r[0]
            for r in conn.execute(
                f"SELECT DISTINCT status FROM jobs {where} ORDER BY status ASC", params
            ).fetchall()
            if r[0]
        ]
    return {"regions": regions, "tracks": tracks, "levels": levels, "statuses": statuses}


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int) -> JobOut:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        return _row_to_job(row)


def _load_ad(job_id: int) -> dict[str, Any]:
    """A job with its full ad, which is fetched now if the scan only saved a summary."""
    with db_session() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    if row["detail_loaded"] or not row["dedupe_key"]:
        return dict(row)
    ad = fetch_saved_ad(row["dedupe_key"], row["link"], row["role"], row["location"])
    if not ad:
        return dict(row)
    with db_session() as conn:
        # Looking at a job is no change to it, so the time of the last change stays.
        if not refresh_job_details(conn, [ad], row["updated_at"]):
            # An application keeps the details it was saved with.
            conn.execute(
                "UPDATE jobs SET description=?, detail_loaded=1 WHERE id=? AND detail_loaded=0", (ad["description"], job_id),
            )
        return dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone() or row)


@router.post("/{job_id}/open", response_model=JobOut)
def open_job(job_id: int) -> JobOut:
    return JobOut(**_load_ad(job_id))


@router.post("", response_model=JobOut, status_code=201)
def create_job(payload: JobCreate) -> JobOut:
    now = utc_now_iso()
    today = local_today_iso()
    status_val = payload.status.strip() or "Not started"
    bucket_val = payload.bucket
    if status_val == "Not started" and bucket_val == "tracked":
        bucket_val = "new_find"
    elif status_val not in LISTING_STATUSES and bucket_val == "new_find":
        bucket_val = "tracked"
    dedupe_key = payload.dedupe_key or (key_for_link(payload.link) if payload.link else None)
    applied_at = now if status_val in APPLIED_STATUSES else None
    found_date = payload.found_date or (today if bucket_val == "new_find" else None)
    track = payload.track or infer_track(payload.role)

    with db_session() as conn:
        if dedupe_key:
            exists = conn.execute("SELECT id FROM jobs WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
            if exists:
                raise HTTPException(status_code=409, detail="A listing with this link/key already exists.")
        cur = conn.execute(
            """
            INSERT INTO jobs (
                bucket, dedupe_key, priority, fit, company, role, location, region, track, level,
                why_fits, watch_outs, pay, posted_date, closes_date, found_date, source, link,
                status, notes, years_required, description, applied_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bucket_val, dedupe_key, payload.priority, payload.fit, payload.company.strip(),
                payload.role.strip(), payload.location.strip(), payload.region.strip(), track,
                payload.level.strip(), payload.why_fits.strip(), payload.watch_outs.strip(),
                payload.pay.strip() or "Not stated", payload.posted_date, payload.closes_date,
                found_date, payload.source.strip() or "Manual", payload.link.strip(),
                status_val, payload.notes.strip(),
                payload.years_required, payload.description, applied_at, now, now,
            ),
        )
        if dedupe_key:
            conn.execute(
                "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                (dedupe_key, today),
            )
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_job(row)


@router.post("/import-json")
def import_jobs_json(items: list[ManualJsonJobItem]) -> dict[str, int]:
    now = utc_now_iso()
    today = local_today_iso()
    added = 0
    skipped = 0

    with db_session() as conn:
        for item in items:
            dk = key_for_link(item.link) if item.link else None
            if dk:
                exists = conn.execute("SELECT 1 FROM jobs WHERE dedupe_key = ?", (dk,)).fetchone()
                if exists:
                    skipped += 1
                    continue
            status_val = item.status.strip() or "Not started"
            bucket_val = item.bucket
            if status_val == "Not started" and bucket_val == "tracked":
                bucket_val = "new_find"
            elif status_val not in LISTING_STATUSES and bucket_val == "new_find":
                bucket_val = "tracked"
            applied_at = now if status_val in APPLIED_STATUSES else None
            track = item.track or infer_track(item.role)
            conn.execute(
                """
                INSERT INTO jobs (
                    bucket, dedupe_key, priority, fit, company, role, location, region, track, level,
                    why_fits, watch_outs, pay, posted_date, closes_date, found_date, source, link,
                    status, notes, applied_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bucket_val, dk, item.priority, item.fit, item.company.strip(), item.role.strip(),
                    item.location.strip(), item.region.strip(), track, item.level.strip(),
                    item.why.strip(), item.watch.strip(), item.pay.strip() or "Not stated",
                    item.posted, item.closes, today, item.source.strip() or "Manual JSON",
                    item.link.strip(), status_val, item.notes.strip(),
                    applied_at, now, now,
                ),
            )
            if dk:
                conn.execute(
                    "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                    (dk, today),
                )
            added += 1
        sync_job_lifecycle(conn, today_iso=today)
    return {"added": added, "skipped": skipped}


@router.patch("/{job_id}", response_model=JobOut)
def update_job(job_id: int, payload: JobUpdate) -> JobOut:
    data = payload.model_dump(exclude_unset=True)
    if not data:
        return get_job(job_id)

    now = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Job not found")

        if "description" in data and data["description"] != existing["description"]:
            data["detail_loaded"] = bool(data["description"])
        if "status" in data:
            if data["status"] in APPLIED_STATUSES and not existing["applied_at"]:
                data["applied_at"] = now
            if data["status"] == "Not started" and existing["status"] not in LISTING_STATUSES:
                data["bucket"] = "new_find"
            elif (
                data["status"] not in LISTING_STATUSES
                and existing["bucket"] == "new_find"
                and "bucket" not in data
            ):
                data["bucket"] = "tracked"
        data["updated_at"] = now

        sets = ", ".join(f"{k} = ?" for k in data.keys())
        conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", (*data.values(), job_id))
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(row)


@router.post("/{job_id}/add-to-listings", response_model=JobOut)
def add_to_listings(job_id: int) -> JobOut:
    with db_session() as conn:
        sync_job_lifecycle(conn)
        updated = conn.execute(
            f"UPDATE jobs SET bucket='tracked', updated_at=? WHERE id=? AND {VISIBLE_NEW_FINDS} RETURNING *",
            (utc_now_iso(), job_id),
        ).fetchone()
        if not updated:
            raise HTTPException(status_code=409, detail="This role is no longer in New Finds.")
        return _row_to_job(updated)


@router.post("/{job_id}/promote", response_model=JobOut)
def promote_job(job_id: int, req: JobPromoteRequest) -> JobOut:
    now = utc_now_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Job not found")

        new_region = req.region if req.region is not None else existing["region"]
        new_track = req.track if req.track is not None else (existing["track"] or infer_track(existing["role"]))
        new_status = req.status if req.status is not None else existing["status"]
        new_pri = req.priority if req.priority is not None else existing["priority"]
        new_fit = req.fit if req.fit is not None else existing["fit"]
        applied_at = existing["applied_at"] or (now if new_status in APPLIED_STATUSES else None)

        conn.execute(
            """
            UPDATE jobs
            SET bucket='tracked', region=?, track=?, status=?, priority=?, fit=?, applied_at=?, updated_at=?
            WHERE id=?
            """,
            (new_region, new_track, new_status, new_pri, new_fit, applied_at, now, job_id),
        )
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(row)


@router.post("/{job_id}/ai-assess", response_model=JobOut)
def ai_assess_job(job_id: int) -> JobOut:
    with db_session() as conn:
        settings = get_all_settings(conn)
    if not settings.llm_config.enabled:
        raise HTTPException(
            status_code=400,
            detail="AI assessment is disabled. Enable and configure an LLM provider in Settings first.",
        )
    job_dict = _load_ad(job_id)
    try:
        result = assess_job_with_llm(job_dict, settings.search_profile, settings.llm_config)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"AI assessment failed: {exc}") from exc

    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            UPDATE jobs
            SET priority=?, fit=?, why_fits=?, watch_outs=?, track=?, updated_at=?
            WHERE id=?
            """,
            (
                result.priority,
                result.fit,
                result.why_fits or job_dict["why_fits"],
                result.watch_outs or job_dict["watch_outs"],
                result.track_or_theme or job_dict["track"],
                now,
                job_id,
            ),
        )
        updated = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(updated)


@router.post("/bulk")
def bulk_job_action(req: BulkJobAction) -> dict[str, int]:
    now = utc_now_iso()
    placeholders = ",".join("?" for _ in req.ids)
    with db_session() as conn:
        if req.action == "delete":
            cur = conn.execute(f"DELETE FROM jobs WHERE id IN ({placeholders})", req.ids)
            return {"affected": cur.rowcount}
        if req.action == "archive":
            cur = conn.execute(
                f"UPDATE jobs SET bucket='archived', updated_at=? WHERE id IN ({placeholders})",
                (now, *req.ids),
            )
            return {"affected": cur.rowcount}
        if req.action == "promote":
            if req.region:
                cur = conn.execute(
                    f"UPDATE jobs SET bucket='tracked', region=?, updated_at=? WHERE id IN ({placeholders})",
                    (req.region, now, *req.ids),
                )
            else:
                cur = conn.execute(
                    f"UPDATE jobs SET bucket='tracked', updated_at=? WHERE id IN ({placeholders})",
                    (now, *req.ids),
                )
            return {"affected": cur.rowcount}
        if req.action == "set_status":
            if not req.status:
                raise HTTPException(status_code=400, detail="status is required for set_status")
            bucket_sql = ", bucket = CASE WHEN bucket='new_find' THEN 'tracked' ELSE bucket END" if req.status not in LISTING_STATUSES else ""
            if req.status in APPLIED_STATUSES:
                cur = conn.execute(
                    f"UPDATE jobs SET status=?, applied_at=COALESCE(applied_at, ?), updated_at=?{bucket_sql} WHERE id IN ({placeholders})",
                    (req.status, now, now, *req.ids),
                )
            else:
                cur = conn.execute(
                    f"UPDATE jobs SET status=?, updated_at=?{bucket_sql} WHERE id IN ({placeholders})",
                    (req.status, now, *req.ids),
                )
            return {"affected": cur.rowcount}
        if req.action == "set_priority":
            if not req.priority:
                raise HTTPException(status_code=400, detail="priority is required for set_priority")
            cur = conn.execute(
                f"UPDATE jobs SET priority=?, updated_at=? WHERE id IN ({placeholders})",
                (req.priority, now, *req.ids),
            )
            return {"affected": cur.rowcount}
    return {"affected": 0}


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int) -> None:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Job not found")
