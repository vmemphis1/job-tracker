from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import datetime
from statistics import median
from typing import Any

from app.database import (
    adzuna_credentials, db_session, employer_key, get_all_settings, load_scan_filters,
    load_setting, local_today_iso, save_setting, scan_companies, utc_now_iso,
)
from app.schemas import ScanFilters, ScanTriggerRequest
from app.services.lifecycle import (
    APPLIED_DEADLINE_PROTECTED_STATUSES, NEW_FINDS, OPEN_POSTINGS, archive_withdrawn,
    refresh_job_details, sync_job_lifecycle,
)
from app.services.llm_service import assess_job_with_llm
from app.services.scanner import scan_job_boards, verified_boards
from app.services.discovery import sources


class ScanManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: dict[str, Any] = {
            "is_running": False,
            "run_id": None,
            "phase": "idle",
            "message": "Ready",
            "started_at": None,
        }
        self._last_scheduled_slot: str | None = None

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            status = dict(self.state)
            if status["is_running"]:
                now = time.monotonic()
                elapsed = int(now - self._started)
                status["elapsed_seconds"] = elapsed
                if self._duration > elapsed:
                    status["remaining_seconds"] = self._duration - elapsed
                elif 0 < status["completed"] < status["total"]:
                    phase_elapsed = now - self._phase_started
                    if phase_elapsed >= 3:
                        remaining = status["total"] - status["completed"]
                        status["phase_seconds"] = max(1, round(phase_elapsed * remaining / status["completed"]))
            return status

    def start_scan(self, req: ScanTriggerRequest, trigger: str = "manual") -> int:
        with self._lock:
            if self.state["is_running"]:
                raise RuntimeError("A scan is already running.")
            now = utc_now_iso()
            with db_session() as conn:
                durations = [row[0] for row in conn.execute(
                    """SELECT unixepoch(finished_at) - unixepoch(started_at) AS duration
                       FROM scan_runs WHERE status='completed' AND include_jobs=1
                       AND trigger!='dry_run' AND duration > 0 ORDER BY id DESC LIMIT 5"""
                )]
                self._duration = round(median(durations)) if durations else 0
                cur = conn.execute(
                    """
                    INSERT INTO scan_runs (
                        started_at, status, trigger, include_jobs, include_phd,
                        total_scanned, new_seen, flagged_jobs, flagged_phd, error_count, summary_json, log_text
                    ) VALUES (?, 'running', ?, ?, 0, 0, 0, 0, 0, 0, '{}', '')
                    """,
                    (
                        now,
                        "dry_run" if req.dry_run else trigger,
                        1 if req.include_jobs else 0,
                    ),
                )
                run_id = int(cur.lastrowid)
                filters = req.filters if req.filters is not None else load_scan_filters(conn)
                if req.save_filters and req.filters is not None and not req.dry_run and not req.mark_seen_only:
                    save_setting(conn, "scan_filters", filters.model_dump())
                req = req.model_copy(update={"filters": filters})

            self._started = self._phase_started = time.monotonic()
            self.state.update({
                "is_running": True,
                "completed": 0,
                "total": 0,
                "run_id": run_id,
                "phase": "starting",
                "message": "Preparing scan...",
                "started_at": now,
            })

        thread = threading.Thread(
            target=self._run_scan_worker,
            args=(run_id, req),
            daemon=True,
        )
        thread.start()
        return run_id

    def _set_phase(self, phase: str, message: str, completed: int = 0, total: int = 0) -> None:
        with self._lock:
            if self.state["phase"] != phase:
                self._phase_started = time.monotonic()
            self.state.update(phase=phase, message=message, completed=completed, total=total)

    def _progress(self, phase: str, completed: int, total: int) -> None:
        labels = {"boards": "Checking sources", "review": "Reviewing jobs", "ai": "Assessing jobs"}
        self._set_phase(phase, labels[phase], completed, total)

    def _run_scan_worker(self, run_id: int, req: ScanTriggerRequest) -> None:
        log_lines: list[str] = []
        summary: dict[str, Any] = {
            "dry_run": req.dry_run,
            "mark_seen_only": req.mark_seen_only,
            "flagged_job_items": [],
            "job_errors": [],
            "ai_assessed": 0,
            "ai_errors": [],
        }
        total_scanned = 0
        new_seen = 0
        flagged_jobs_count = 0
        error_count = 0
        status = "completed"
        discovered = []

        try:
            with db_session() as conn:
                settings = get_all_settings(conn)
                companies = scan_companies(conn)
                preferences = dict(conn.execute("SELECT name_key, preference FROM employer_preferences"))
                registered = {tuple(row) for row in conn.execute("SELECT ats, token FROM companies")}
                config = load_setting(conn, "sources")
                credentials = adzuna_credentials(conn) if config.get("enabled", True) else None
                saved_jobs = [dict(r) for r in conn.execute(
                    f"""SELECT dedupe_key, link, company, role, location, posted_date,
                        ({OPEN_POSTINGS} AND detail_loaded=0) AS refresh_detail
                        FROM jobs WHERE bucket!='archived'"""
                )]
                known_job_keys = {r["key"] for r in conn.execute("SELECT key FROM seen_keys WHERE kind='job'").fetchall()}
                known_job_keys |= {
                    r["dedupe_key"] for r in conn.execute("SELECT dedupe_key FROM jobs WHERE dedupe_key IS NOT NULL").fetchall()
                }
                applications = [
                    dict(row) for row in conn.execute(
                        "SELECT dedupe_key, link, status, applied_at, company, role, location FROM jobs "
                        "WHERE bucket='tracked' AND status IN ({})".format(
                            ",".join("?" for _ in APPLIED_DEADLINE_PROTECTED_STATUSES)
                        ), APPLIED_DEADLINE_PROTECTED_STATUSES,
                    )
                ]
                review_keys = {
                    r["dedupe_key"] for r in conn.execute(
                        f"SELECT dedupe_key FROM jobs WHERE {NEW_FINDS} AND dedupe_key IS NOT NULL"
                    )
                }

            # ---- Job boards scan
            job_result: dict[str, Any] | None = None
            if req.include_jobs:
                filters = req.filters or settings.scan_filters
                feeds = sources(filters, credentials) if config.get("enabled", True) else []
                job_result = scan_job_boards(
                    progress=self._progress,
                    companies=[*companies, *feeds],
                    preferences=preferences,
                    saved_jobs=saved_jobs,
                    known_keys=known_job_keys,
                    mark_seen_only=req.mark_seen_only,
                    title_query=req.title_query,
                    review_keys=review_keys,
                    applications=applications,
                    filters=filters,
                )
                if filters != ScanFilters():
                    summary["filters"] = filters.model_dump()
                total_scanned += job_result["total_matched"]
                new_seen += job_result["new_count"]
                flagged_jobs_count = len(job_result["flagged"])
                error_count += len(job_result["errors"])
                summary["job_errors"] = job_result["errors"]
                counts = job_result["counts"]
                summary["counts"] = counts
                summary["applied_matches"] = job_result["applied_matches"]
                summary["boards"] = sum(stat["error"] is None for stat in job_result["company_stats"])
                summary["sources"] = job_result["sources"]
                if job_result["exchange_rates"] is not None:
                    summary["exchange_rate_date"] = job_result["exchange_rates"].get("date")
                if config.get("learn_boards", True) and not (req.dry_run or req.mark_seen_only) and job_result["candidates_to_verify"]:
                    self._set_phase("verify", "Verifying new employer boards")
                    discovered = verified_boards(job_result["candidates_to_verify"], registered)
                log_lines.append(
                    f"{counts['postings']:,} postings from {summary['boards']} boards. "
                    f"{total_scanned} matched role and location. "
                    f"{counts['seen']} previously seen, {len(summary['applied_matches'])} in Applications, "
                    f"{counts['experience']} excluded by experience, {counts['pay']} excluded by pay. "
                    f"{flagged_jobs_count} selected."
                )

                # Optional AI enrichment on newly flagged jobs
                use_ai = (req.auto_assess_ai or settings.llm_config.auto_assess_new_finds) and settings.llm_config.enabled
                if use_ai and job_result["flagged"] and not req.mark_seen_only:
                    total = len(job_result["flagged"])
                    self._progress("ai", 0, total)
                    for index, item in enumerate(job_result["flagged"], 1):
                        try:
                            res = assess_job_with_llm(item, settings.search_profile, settings.llm_config)
                            item["priority"] = res.priority
                            item["fit"] = res.fit
                            if res.why_fits:
                                item["why_fits"] = res.why_fits
                            if res.watch_outs:
                                item["watch_outs"] = res.watch_outs
                            if res.track_or_theme:
                                item["track"] = res.track_or_theme
                            summary["ai_assessed"] += 1
                        except Exception as exc:  # noqa: BLE001
                            summary["ai_errors"].append(f"{item['company']} — {item['role']}: {exc}")
                        self._progress("ai", index, total)

                for item in job_result["flagged"]:
                    summary["flagged_job_items"].append({
                        "priority": item["priority"],
                        "company": item["company"],
                        "role": item["role"],
                        "location": item["location"],
                        "region": item["region"],
                        "link": item["link"],
                        "source": item["source"],
                    })
                    log_lines.append(f"  [{item['priority']}] {item['company']}: {item['role']} ({item['location']})")

            # ---- Persist results (unless dry run)
            if not req.dry_run:
                self._set_phase("saving", "Saving results")
                now = utc_now_iso()
                today = local_today_iso()
                with db_session() as conn:
                    if job_result:
                        if not req.mark_seen_only:
                            archive_withdrawn(conn, job_result["live_boards"], now)
                            refresh_job_details(conn, job_result["refreshed"], now)
                        for stat in job_result["company_stats"]:
                            conn.execute(
                                "UPDATE companies SET last_scanned_at=?, last_job_count=?, last_error=?, updated_at=? WHERE id=?",
                                (now, stat["count"], stat["error"], now, stat["id"]),
                            )
                        if req.mark_seen_only:
                            conn.executemany(
                                "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                                ((key, today) for key in job_result["all_keys"]),
                            )
                        enabled = {company["id"]: company["targeted"] for company in scan_companies(conn)}
                        preferences = dict(conn.execute("SELECT name_key, preference FROM employer_preferences"))
                        summary["discovered"] = []
                        for board in discovered:
                            if preferences.get(employer_key(board["name"])) == "avoid":
                                continue
                            inserted = conn.execute(
                                """INSERT OR IGNORE INTO companies (name, ats, token, sector, enabled, created_at, updated_at)
                                   VALUES (?, ?, ?, '', 1, ?, ?)""",
                                (board["name"], board["ats"], board["token"], now, now),
                            )
                            if inserted.rowcount:
                                summary["discovered"].append(board["name"])
                        for item in job_result["flagged"]:
                            preference = preferences.get(employer_key(item["company"]))
                            from_feed = isinstance(item["company_id"], str)
                            if preference == "avoid" or (not from_feed and item["company_id"] not in enabled):
                                continue
                            targeted = preference == "favourite" if from_feed else enabled[item["company_id"]]
                            bucket = "tracked" if targeted else "new_find"
                            conn.execute(
                                """
                                INSERT INTO jobs (
                                    bucket, dedupe_key, priority, fit, company, role, location, region, track,
                                    level, why_fits, watch_outs, pay, posted_date, closes_date, found_date,
                                    source, link, status, notes, years_required, description, detail_loaded, created_at, updated_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                ON CONFLICT(dedupe_key) DO UPDATE SET bucket='tracked', updated_at=excluded.updated_at
                                WHERE jobs.bucket='new_find' AND jobs.status='Not started' AND excluded.bucket='tracked'
                                """,
                                (
                                    bucket, item["dedupe_key"], item["priority"], item["fit"],
                                    item["company"], item["role"], item["location"], item["region"],
                                    item["track"], item["level"], item["why_fits"], item["watch_outs"],
                                    item["pay"], item["posted_date"], item["closes_date"], item["found_date"],
                                    item["source"], item["link"], item["status"], item["notes"],
                                    item["years_required"], item["description"], item["detail_loaded"], now, now,
                                ),
                            )
                            conn.execute(
                                "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                                (item["dedupe_key"], today),
                            )
                    sync_job_lifecycle(conn, today_iso=today)
            else:
                log_lines.insert(0, "DRY RUN — no database changes were saved.")

        except Exception as exc:  # noqa: BLE001
            status = "failed"
            error_count += 1
            log_lines.append(f"FATAL SCAN ERROR: {exc!r}")
            summary["fatal_error"] = repr(exc)
        finally:
            finished_at = utc_now_iso()
            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE scan_runs
                    SET finished_at=?, status=?, total_scanned=?, new_seen=?, flagged_jobs=?,
                        flagged_phd=0, error_count=?, summary_json=?, log_text=?
                    WHERE id=?
                    """,
                    (
                        finished_at, status, total_scanned, new_seen, flagged_jobs_count,
                        error_count, json.dumps(summary), "\n".join(log_lines), run_id,
                    ),
                )
            with self._lock:
                self.state.update({
                    "is_running": False,
                    "phase": "idle",
                    "completed": 0,
                    "total": 0,
                    "message": "Scan completed" if status == "completed" else "Scan failed",
                })

    async def scheduler_loop(self) -> None:
        """Background ticker checking whether a scheduled scan should trigger."""
        while True:
            try:
                await asyncio.sleep(60)
                with db_session() as conn:
                    sync_job_lifecycle(conn)
                    cfg = get_all_settings(conn).schedule_config
                if not cfg.enabled:
                    continue
                now = datetime.now()
                slot = f"{now.date().isoformat()}-{now.hour:02d}:{now.minute:02d}"
                if (
                    now.weekday() in cfg.days_of_week
                    and now.hour == cfg.hour
                    and abs(now.minute - cfg.minute) <= 1
                    and self._last_scheduled_slot != slot
                    and not self.get_status()["is_running"]
                ):
                    self._last_scheduled_slot = slot
                    self.start_scan(
                        ScanTriggerRequest(
                            include_jobs=cfg.include_jobs,
                            include_phd=False,
                            dry_run=False,
                            auto_assess_ai=cfg.auto_assess_ai,
                        ),
                        trigger="scheduled",
                    )
            except asyncio.CancelledError:
                break
            except Exception:  # noqa: BLE001
                continue


scan_manager = ScanManager()
