"""Keeps the local job index in step with the boards of the companies you follow."""

from __future__ import annotations

import asyncio
import concurrent.futures as cf
import hashlib
import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from app.database import db_session, load_sync_config
from app.services.boards import describe_error, fetch_board
from app.services.text import enrich, utc_now_iso

log = logging.getLogger(__name__)

PURGE_CLOSED_AFTER_DAYS = 30
FULL_SYNC_TRIGGERS = ("manual", "scheduled")


def posting_key(ats: str, token: str, ext_id: str) -> str:
    return f"{ats}:{token.lower()}:{ext_id}"


def _content_hash(p: dict[str, Any]) -> str:
    fields = [p["title"], p["location"], p["department"], p["url"], p["posted_at"], p.get("description") or "",
              p["salary"], p["workplace"], p["employment_type"], p["seniority"]]
    return hashlib.sha1(json.dumps(fields).encode("utf-8")).hexdigest()


_UPSERT_SQL = """
INSERT INTO postings (
    key, company_id, source, ext_id, company, title, location, department, url, posted_at,
    seniority, workplace, employment_type, salary, years_required, description, description_fetched,
    content_hash, baseline, first_seen_at, last_seen_at, closed_at
) VALUES (
    :key, :company_id, :source, :ext_id, :company, :title, :location, :department, :url, :posted_at,
    :seniority, :workplace, :employment_type, :salary, :years_required, :description, :description_fetched,
    :content_hash, :baseline, :now, :now, NULL
)
ON CONFLICT(key) DO UPDATE SET
    company_id = excluded.company_id,
    company = excluded.company,
    title = excluded.title,
    location = excluded.location,
    department = excluded.department,
    url = excluded.url,
    posted_at = COALESCE(excluded.posted_at, postings.posted_at),
    seniority = excluded.seniority,
    workplace = CASE WHEN excluded.description_fetched = 1 OR postings.description_fetched = 0
                     THEN excluded.workplace ELSE postings.workplace END,
    employment_type = excluded.employment_type,
    salary = CASE WHEN excluded.salary != '' THEN excluded.salary ELSE postings.salary END,
    years_required = CASE WHEN excluded.description_fetched = 1 THEN excluded.years_required
                          ELSE postings.years_required END,
    description = CASE WHEN excluded.description_fetched = 1 THEN excluded.description ELSE postings.description END,
    description_fetched = MAX(excluded.description_fetched, postings.description_fetched),
    content_hash = excluded.content_hash,
    last_seen_at = excluded.last_seen_at,
    closed_at = NULL
"""


def store_company_postings(
    conn: sqlite3.Connection, company: dict[str, Any], postings: list[dict[str, Any]], now: str
) -> dict[str, int]:
    """Upserts one board's postings and closes the ones that are no longer listed."""
    first_sync = company.get("last_synced_at") is None
    existing = {
        r["key"]: r
        for r in conn.execute(
            "SELECT id, key, content_hash, closed_at FROM postings WHERE company_id = ?", (company["id"],)
        ).fetchall()
    }
    seen: set[str] = set()
    new_count = 0
    for p in postings:
        if not p.get("title") or not p.get("ext_id"):
            continue
        key = posting_key(company["ats"], company["token"], p["ext_id"])
        if key in seen:
            continue
        seen.add(key)
        enrich(p)
        digest = _content_hash(p)
        row = existing.get(key)
        if row is not None and row["content_hash"] == digest:
            if row["closed_at"] is None:
                continue  # unchanged and still open; last_seen_at is bumped in bulk below
            conn.execute("UPDATE postings SET closed_at = NULL, last_seen_at = ? WHERE id = ?", (now, row["id"]))
            continue
        cur = conn.execute(
            _UPSERT_SQL,
            {
                **{k: p[k] for k in ("ext_id", "title", "location", "department", "url", "posted_at", "seniority",
                                     "workplace", "employment_type", "salary", "years_required")},
                "key": key,
                "company_id": company["id"],
                "source": company["ats"],
                "company": company["name"],
                "description": p.get("description") or "",
                "description_fetched": 1 if p.get("description") is not None else 0,
                "content_hash": digest,
                "baseline": 1 if first_sync else 0,
                "now": now,
            },
        )
        if row is None and cur.rowcount and not first_sync:
            new_count += 1

    conn.execute(
        "UPDATE postings SET last_seen_at = ? WHERE company_id = ? AND closed_at IS NULL", (now, company["id"])
    )
    gone = [r["id"] for k, r in existing.items() if k not in seen and r["closed_at"] is None]
    for i in range(0, len(gone), 500):
        chunk = gone[i: i + 500]
        conn.execute(
            f"UPDATE postings SET closed_at = ? WHERE id IN ({','.join('?' * len(chunk))})", (now, *chunk)
        )
    conn.execute(
        "UPDATE companies SET last_synced_at = ?, last_error = NULL, updated_at = ? WHERE id = ?",
        (now, now, company["id"]),
    )
    return {"postings": len(seen), "new": new_count, "closed": len(gone)}


def purge_closed(conn: sqlite3.Connection) -> int:
    """Forgets closed postings you never tracked, once they have been gone a while."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=PURGE_CLOSED_AFTER_DAYS)).replace(microsecond=0).isoformat()
    cur = conn.execute(
        """
        DELETE FROM postings
        WHERE source != 'manual' AND closed_at IS NOT NULL AND closed_at < ?
          AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.posting_id = postings.id)
        """,
        (cutoff,),
    )
    return cur.rowcount


class SyncManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._pending_all = False
        self._pending_ids: set[int] = set()
        self.version = 0
        self.state: dict[str, Any] = {"running": False, "message": "", "done": 0, "total": 0, "started_at": None}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.state)

    def request(self, company_ids: list[int] | None = None, trigger: str = "manual") -> bool:
        """Starts a sync in the background, or queues it if one is running. Returns True if it started now."""
        with self._lock:
            if self._running:
                if company_ids is None:
                    self._pending_all = True
                else:
                    self._pending_ids.update(company_ids)
                return False
            self._running = True
            self.state.update({"running": True, "message": "Starting sync…", "done": 0, "total": 0,
                               "started_at": utc_now_iso()})
        threading.Thread(target=self._worker, args=(company_ids, trigger), daemon=True).start()
        return True

    def run_blocking(self, company_ids: list[int] | None = None, trigger: str = "manual") -> dict[str, Any]:
        """Runs a sync on the calling thread (used by tests)."""
        return self._run(company_ids, trigger)

    def _worker(self, company_ids: list[int] | None, trigger: str) -> None:
        while True:
            try:
                self._run(company_ids, trigger)
            except Exception:  # noqa: BLE001
                log.exception("Sync failed")
            with self._lock:
                if self._pending_all or self._pending_ids:
                    company_ids = None if self._pending_all else sorted(self._pending_ids)
                    trigger = "manual" if self._pending_all else "company"
                    self._pending_all, self._pending_ids = False, set()
                    continue
                self._running = False
                self.state.update({"running": False, "message": "", "done": 0, "total": 0})
                return

    def _progress(self, **kw: Any) -> None:
        with self._lock:
            self.state.update(kw)

    def _run(self, company_ids: list[int] | None, trigger: str) -> dict[str, Any]:
        now = utc_now_iso()
        with db_session() as conn:
            sql = "SELECT * FROM companies WHERE enabled = 1"
            args: list[Any] = []
            if company_ids is not None:
                if not company_ids:
                    return {}
                sql += f" AND id IN ({','.join('?' * len(company_ids))})"
                args = list(company_ids)
            companies = [dict(r) for r in conn.execute(sql, args).fetchall()]
            if not companies:
                return {}
            run_id = conn.execute(
                "INSERT INTO sync_runs (started_at, trigger, status, companies) VALUES (?, ?, 'running', ?)",
                (now, trigger, len(companies)),
            ).lastrowid

        totals = {"postings": 0, "new": 0, "closed": 0}
        errors: list[dict[str, str]] = []
        status = "failed"
        self._progress(total=len(companies), done=0, message=f"Checking {len(companies)} job boards…")
        try:
            with cf.ThreadPoolExecutor(max_workers=8) as pool:
                futures = {pool.submit(fetch_board, c["ats"], c["token"]): c for c in companies}
                for done, fut in enumerate(cf.as_completed(futures), start=1):
                    company = futures[fut]
                    try:
                        postings = fut.result()
                        with db_session() as conn:
                            stats = store_company_postings(conn, company, postings, now)
                        for k in totals:
                            totals[k] += stats[k]
                    except Exception as exc:  # noqa: BLE001
                        message = describe_error(exc)
                        errors.append({"company": company["name"], "error": message})
                        with db_session() as conn:
                            conn.execute(
                                "UPDATE companies SET last_error = ?, updated_at = ? WHERE id = ?",
                                (message, utc_now_iso(), company["id"]),
                            )
                    self._progress(done=done, message=f"Checked {done} of {len(companies)} boards")
            with db_session() as conn:
                purge_closed(conn)
            status = "completed" if not errors else ("failed" if len(errors) == len(companies) else "partial")
        except Exception as exc:  # noqa: BLE001
            errors.append({"company": "", "error": describe_error(exc)})
            status = "failed"
        finally:
            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE sync_runs SET finished_at = ?, status = ?, postings = ?, new_postings = ?,
                        closed_postings = ?, errors_json = ? WHERE id = ?
                    """,
                    (utc_now_iso(), status, totals["postings"], totals["new"],
                     totals["closed"], json.dumps(errors), run_id),
                )
            self.version += 1
        return {"run_id": run_id, **totals, "errors": errors}

    def due_for_scheduled_sync(self) -> bool:
        with db_session() as conn:
            cfg = load_sync_config(conn)
            if not cfg.enabled:
                return False
            if not conn.execute("SELECT 1 FROM companies WHERE enabled = 1 LIMIT 1").fetchone():
                return False
            row = conn.execute(
                f"SELECT MAX(started_at) FROM sync_runs WHERE trigger IN ({','.join('?' * len(FULL_SYNC_TRIGGERS))})",
                FULL_SYNC_TRIGGERS,
            ).fetchone()
        last = row[0] if row else None
        if not last:
            return True
        last_dt = datetime.fromisoformat(last)
        return datetime.now(timezone.utc) - last_dt >= timedelta(hours=cfg.interval_hours)

    async def scheduler_loop(self) -> None:
        """Runs a full sync whenever the configured interval has passed (and once at start-up if overdue)."""
        await asyncio.sleep(5)
        while True:
            try:
                if not self.status()["running"] and await asyncio.to_thread(self.due_for_scheduled_sync):
                    self.request(None, trigger="scheduled")
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("Scheduler check failed")
            await asyncio.sleep(60)


sync_manager = SyncManager()
