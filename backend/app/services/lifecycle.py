from __future__ import annotations

import sqlite3

from app.database import local_today_iso, utc_now_iso

LISTING_STATUSES = ("Not started", "Skipped", "Not for me")
APPLIED_DEADLINE_PROTECTED_STATUSES = ("Applied", "Online assessment", "Interviewing", "Offer", "Rejected")


def sync_job_lifecycle(conn: sqlite3.Connection, today_iso: str | None = None) -> dict[str, int]:
    """Enforce automatic job lifecycle transitions:
    1. Any new_find given an application status moves into tracked Applications.
    2. Any new_find whose found_date is before today rolls over into tracked (Job Listings).
    3. Any job whose closes_date is before today and is not applied/protected is deleted
       (preserving its dedupe_key in seen_keys so future scans do not re-add it).
    """
    today = today_iso or local_today_iso()
    now = utc_now_iso()

    # Step A: promote active new_finds (e.g. Shortlisted / In progress / Applied / etc.)
    listing_placeholders = ",".join("?" for _ in LISTING_STATUSES)
    active_rows = conn.execute(
        f"SELECT id FROM jobs WHERE bucket='new_find' AND status NOT IN ({listing_placeholders})",
        LISTING_STATUSES,
    ).fetchall()
    active_ids = [r["id"] for r in active_rows]
    if active_ids:
        ph = ",".join("?" for _ in active_ids)
        conn.execute(
            f"UPDATE jobs SET bucket='tracked', updated_at=? WHERE id IN ({ph})",
            (now, *active_ids),
        )

    # Step B: roll over lapsed new_finds (found before today or missing found_date) into Job Listings
    rollover_rows = conn.execute(
        "SELECT id FROM jobs WHERE bucket='new_find' AND (found_date IS NULL OR found_date = '' OR substr(found_date, 1, 10) < ?)",
        (today,),
    ).fetchall()
    rollover_ids = [r["id"] for r in rollover_rows]
    if rollover_ids:
        ph = ",".join("?" for _ in rollover_ids)
        conn.execute(
            f"UPDATE jobs SET bucket='tracked', updated_at=? WHERE id IN ({ph})",
            (now, *rollover_ids),
        )

    # Step C: remove expired unapplied jobs while recording their dedupe_key in seen_keys
    prot_placeholders = ",".join("?" for _ in APPLIED_DEADLINE_PROTECTED_STATUSES)
    expired_rows = conn.execute(
        f"""
        SELECT id, dedupe_key FROM jobs
        WHERE closes_date IS NOT NULL
          AND closes_date != ''
          AND closes_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
          AND substr(closes_date, 1, 10) < ?
          AND status NOT IN ({prot_placeholders})
        """,
        (today, *APPLIED_DEADLINE_PROTECTED_STATUSES),
    ).fetchall()

    if expired_rows:
        for row in expired_rows:
            dk = row["dedupe_key"]
            if dk:
                conn.execute(
                    "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                    (dk, today),
                )
        expired_ids = [r["id"] for r in expired_rows]
        ph = ",".join("?" for _ in expired_ids)
        conn.execute(f"DELETE FROM jobs WHERE id IN ({ph})", expired_ids)

    return {
        "promoted_active": len(active_ids),
        "rolled_over": len(rollover_ids),
        "expired_removed": len(expired_rows),
    }
