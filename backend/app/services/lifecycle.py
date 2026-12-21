from __future__ import annotations

import sqlite3

from app.database import local_today_iso, utc_now_iso
from app.services.discovery import board_reference

AVAILABLE = "bucket='tracked' AND status='Not started'"
NEW_FINDS = "bucket='new_find' AND status='Not started'"
OPEN_POSTINGS = f"({AVAILABLE} OR {NEW_FINDS})"
VISIBLE_NEW_FINDS = f"""{NEW_FINDS} AND NOT EXISTS (
    SELECT 1 FROM employer_preferences p
    WHERE p.name_key=employer_key(jobs.company) AND p.preference='avoid'
)"""

LISTING_STATUSES = ("Not started", "Closed", "Skipped", "Not for me")
APPLIED_DEADLINE_PROTECTED_STATUSES = ("Applied", "Online assessment", "Interviewing", "Offer", "Rejected")


def clear_new_finds(conn: sqlite3.Connection) -> None:
    """Preserve application history and let the next scan rediscover unreviewed jobs."""
    conn.execute(
        f"UPDATE jobs SET bucket='archived', updated_at=? WHERE {NEW_FINDS} AND applied_at IS NOT NULL",
        (utc_now_iso(),),
    )
    conn.execute(
        f"DELETE FROM seen_keys WHERE kind='job' AND key IN (SELECT dedupe_key FROM jobs WHERE {NEW_FINDS})"
    )
    conn.execute(f"DELETE FROM jobs WHERE {NEW_FINDS}")


def refresh_job_details(conn: sqlite3.Connection, items: list[dict], now: str) -> int:
    """Fill gaps in open listings, leaving applications and manually entered facts alone."""
    return conn.executemany(
        f"""UPDATE jobs SET years_required=coalesce(years_required, :years),
            description=:description, detail_loaded=1, updated_at=:now,
            pay=CASE WHEN pay IN ('', 'Not stated') THEN :pay ELSE pay END,
            level=CASE WHEN level IN ('', 'Open level') THEN :level ELSE level END,
            closes_date=coalesce(closes_date, :closes)
            WHERE dedupe_key=:key AND detail_loaded=0 AND {OPEN_POSTINGS}""",
        (details | {"now": now} for details in items if details.get("description")),
    ).rowcount


def sync_job_lifecycle(conn: sqlite3.Connection, today_iso: str | None = None) -> dict[str, int]:
    """Enforce automatic job lifecycle transitions:
    1. Any new_find given an application status moves into tracked Applications.
    2. Any job whose closes_date is before today and is not applied/protected is deleted
       (preserving its dedupe_key in seen_keys so future scans do not re-add it).
    """
    today = today_iso or local_today_iso()
    now = utc_now_iso()

    conn.execute(
        """UPDATE watchlist_items AS w SET status='Applied', updated_at=?
           WHERE status IN ('Watching','Opened') AND EXISTS (
             SELECT 1 FROM jobs j WHERE j.applied_at IS NOT NULL
             AND (j.dedupe_key='watchlist:' || w.id OR j.dedupe_key LIKE 'watchlist:' || w.id || ':%')
           )""", (now,)
    )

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

    # Remove expired unapplied jobs while recording their dedupe_key in seen_keys.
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
        "expired_removed": len(expired_rows),
    }


def archive_withdrawn(conn: sqlite3.Connection, boards: dict[str, set[str]], now: str) -> None:
    """Only reconcile boards that returned a complete snapshot, before search filters."""
    missing = []
    for row in conn.execute(f"SELECT id, dedupe_key, link FROM jobs WHERE {OPEN_POSTINGS}"):
        key = row["dedupe_key"] or ""
        if key.startswith("feed:") and (reference := board_reference(row["link"])):
            # A directory can omit a live job, but its verified employer board
            # can confirm the same requisition has been withdrawn.
            key = ":".join(reference)
        prefix = key.rpartition(":")[0] + ":"
        if prefix in boards and key not in boards[prefix]:
            missing.append((now, row["id"]))
    conn.executemany(
        f"UPDATE jobs SET bucket='archived', updated_at=? WHERE id=? AND {OPEN_POSTINGS}", missing
    )
