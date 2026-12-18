"""Independent discovery and rechecking of graduate intake windows."""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
from datetime import date, datetime, timedelta, timezone
import logging
import re
import threading

from app.database import db_session, employer_key, load_scan_filters, load_setting, save_setting, scan_companies, utc_now_iso
from app.job_locations import parse_job_locations
from app.schemas import ProgramFilters, ScanFilters, SearchScope, WatchlistSuggestion
from app.services.program_matching import location_match, match_kind
from app.services import discovery, program_directories as directories, programs
from app.services.programs import Program, Window
from app.services.scan_search import role_phrase
from app.services.scanner import CompiledScanFilters, FETCHERS, ScanDetails, detail_request

_lock = threading.Lock()
log = logging.getLogger(__name__)
INTERVAL = timedelta(hours=6)


def canonical(link: str) -> str:
    return link.strip().split("?", 1)[0].split("#", 1)[0].rstrip("/")


def identity(company: str, title: str) -> tuple[str, str]:
    return employer_key(company), role_phrase(title)


def posting_terms(program: str) -> set[str]:
    terms = set(role_phrase(program).split()) - {"anz", "au", "australia", "program", "programme", "intake"}
    return terms if "graduate" in terms and terms - {"graduate"} else set()


def organisation(name: str) -> str:
    key = employer_key(name).removesuffix(" australia")
    return {"ato": "australian taxation office", "rba": "reserve bank of australia",
            "commbank": "commonwealth bank", "nbn co": "nbn", "coles": "coles group"}.get(key, key)


def forecast_link(link: str) -> bool:
    return link.startswith(programs.COMPANY_PREFIX)


def matching_posting(row: dict, jobs: list[dict], today: date) -> dict | None:
    """For manually tracked intakes require the same employer, cohort, role and location."""
    words = posting_terms(row["program"])
    forecast = forecast_link(row["link"])
    if forecast:
        words = set(role_phrase(row["program"]).split()) - set(role_phrase(row["company"]).split())
        words -= {"anz", "australia", "au", "the"}
        if "graduate" not in words:
            words.add("graduate")
    if not words:
        return None
    for job in jobs:
        title = job["title"]
        if not words <= set(role_phrase(title).split()):
            continue
        if re.search(r"\b(intern(ship)?|eoi|expressions? of interest|register|talent pool|coming soon|closed)\b", title, re.I):
            continue
        if job.get("closes") and job["closes"] < today.isoformat():
            continue
        if row["location"]:
            location = job.get("location", "")
            if forecast and not (directories.covers(row["location"], location) or (
                row["location"] == "Australia" and any(p.country == "Australia" for p in parse_job_locations(location))
            )):
                continue
            if not forecast and not directories.covers(location, row["location"]):
                continue
        if job.get("url", "").startswith("https://"):
            return job
    return None


def forecast_update(row, board_jobs, feed_jobs, details, today):
    """A directory can drop a still-live ad or retain an expired one. Recheck the actual posting."""
    ad = matching_posting(row, board_jobs, today)
    if ad:
        closes = date.fromisoformat(ad["closes"]) if ad.get("closes") else None
        return row, Window(True, closes=closes), ad["url"]

    previous = row["posting_link"]
    links = {job["url"] for job in feed_jobs if matching_posting(row, [job], today)}
    if previous:
        links.add(previous)
    unavailable = False
    for link in sorted(links):
        request = detail_request("feed", "searchtern", {"url": link}, discovery.board_reference(link))
        if not request:
            unavailable = True
            continue
        detail, error = details.load(request)
        if detail.get("closed"):
            continue
        if error or not detail.get("desc"):
            unavailable = True
            continue
        return row, Window(True), link
    if unavailable:
        return None
    return row, Window(False) if previous else None, None


def collect(rows, companies, filters, avoided, today, options: ProgramFilters | None = None):
    """No database locks while requesting public pages. One failure cannot close other programs."""
    options = options or ProgramFilters()
    active = [row for row in rows if row["status"] in ("Watching", "Opened") and organisation(row["company"]) not in avoided]
    links = {canonical(row["link"]) for row in active}

    def eligible(p: Program, text: str) -> str | None:
        if not filters or organisation(p.company) in avoided or (p.pathway and not options.include_pathways):
            return None
        return match_kind(filters, p, text, options.include_broad_locations)

    pages = {p.link: p for p in programs.PAGES if canonical(p.link) in links or eligible(p, "")}
    directory = programs.DIRECTORY
    if (filters and "australian government" not in avoided and location_match(filters, "Australia")) or any(
        link.startswith(directory + "/") for link in links
    ):
        pages[directory] = None

    supported = {canonical(p.link) for p in programs.PAGES}
    manual = [row for row in active if canonical(row["link"]) not in supported
              and not canonical(row["link"]).startswith((directory + "/", directories.QLD_PREFIX, programs.COMPANY_PREFIX))]
    names = {organisation(row["company"]) for row in manual if posting_terms(row["program"])}
    forecasts = [r for r in active if forecast_link(r["link"])]
    names.update(organisation(row["company"]) for row in forecasts)
    boards = [c for c in companies if organisation(c["name"]) in names and c["ats"] in FETCHERS]
    board_names = {organisation(c["name"]) for c in boards}
    manual_ids = [r["id"] for r in manual if organisation(r["company"]) not in board_names
                  or not posting_terms(r["program"])]
    observations, failures, postings = {}, [], {}
    failed_boards = set()
    directory_urls = []
    if programs.QUEENSLAND in directories.DIRECTORIES and (
        (filters and "queensland government" not in avoided and location_match(filters, "Queensland, Australia"))
        or any(link.startswith(directories.QLD_PREFIX) for link in links)
    ):
        directory_urls.append(programs.QUEENSLAND)
    if (programs.COMMERCE in directories.DIRECTORIES and filters and options.include_forecasts
            and location_match(filters, "Australia")):
        directory_urls.append(programs.COMMERCE)

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        directory_pending = {pool.submit(directories.read, url, today): url for url in directory_urls}
        feed = pool.submit(discovery.searchtern) if forecasts or programs.COMMERCE in directory_urls else None
        pages_pending = {pool.submit(programs.page, url): p for url, p in pages.items()}
        boards_pending = {pool.submit(FETCHERS[c["ats"]], c): c for c in boards}
        for pending, source in pages_pending.items():
            name = source.company if source else "APSJobs"
            try:
                markup = pending.result()
                entries = [(source, programs.notice_text(source, markup))] if source else programs.streams(markup)
                for p, text in entries:
                    window = programs.application_window(text, today)
                    if window:
                        observations[canonical(p.link)] = p, text, window
                    else:
                        failures.append(p.company + " · " + p.program)
            except Exception:
                failures.append(name)
                log.warning("Could not read program notice for %s", name, exc_info=True)
        # A specific employer notice always wins over a broad directory forecast.
        official = {organisation(p.company) for p in pages.values() if p}
        for pending, url in directory_pending.items():
            try:
                for p, text, window in pending.result():
                    if p.forecast and organisation(p.company) in official:
                        continue
                    observations[canonical(p.link)] = p, text, window
            except Exception:
                failures.append(directories.DIRECTORIES[url])
                log.warning("Could not read %s", url, exc_info=True)
        live = {}
        if feed:
            try:
                for job in feed.result():
                    if " graduate " in role_phrase(job["title"]):
                        live.setdefault(organisation(job["company"]), []).append(job)
            except Exception:
                failures.append("SearchTern")
                live = None
        for pending, board in boards_pending.items():
            try:
                jobs = pending.result()
                postings.setdefault(organisation(board["name"]), []).extend(jobs)
            except Exception:
                failed_boards.add(organisation(board["name"]))
                failures.append(board["name"])
                log.warning("Could not check board for %s", board["name"], exc_info=True)

    updates = []
    details = ScanDetails()
    for row in active:
        observation = observations.get(canonical(row["link"]))
        if forecast_link(row["link"]):
            name = organisation(row["company"])
            update = forecast_update(row, postings.get(name, []), (live or {}).get(name, []), details, today)
            if update is None:
                failures.append(row["company"])
            elif update[2] or (live is not None and name not in failed_boards):
                updates.append(update)
        elif observation:
            updates.append((row, observation[2], None))
        elif row in manual and row["id"] not in manual_ids and organisation(row["company"]) in postings:
            match = matching_posting(row, postings[organisation(row["company"])], today)
            if match:
                closes = date.fromisoformat(match["closes"]) if match.get("closes") else None
                updates.append((row, Window(True, closes=closes), match["url"]))
            elif row["posting_link"] and organisation(row["company"]) not in failed_boards:
                updates.append((row, Window(False), None))
            elif row["status"] == "Watching" and organisation(row["company"]) not in failed_boards:
                updates.append((row, None, None))  # An absent posting does not override manual dates.

    candidates = []
    if filters:
        for p, text, window in observations.values():
            if window.opened or organisation(p.company) in avoided:
                continue
            if p.forecast and (live is None or matching_posting(vars(p), live.get(organisation(p.company), []), today)):
                continue
            kind = eligible(p, text)
            if kind:
                candidates.append(WatchlistSuggestion(
                    company=p.company, program=p.program, location=p.location, link=p.link,
                    confirmed_open_date=window.opens, previous_open_date=window.previous,
                    closes_date=window.closes.isoformat() if window.closes else "",
                    previous_open_source=p.link if window.previous else "",
                ).model_dump(mode="json", include={"company", "program", "location", "link", "confirmed_open_date",
                                                   "previous_open_date", "previous_open_source", "closes_date", "opening"})
                    | {"match_kind": kind, "forecast": p.forecast, "pathway": p.pathway})
        candidates.sort(key=lambda item: (item["forecast"], item["match_kind"], not item["opening"],
                                          (item["opening"] or {}).get("date", ""), item["company"]))
    return updates, candidates, sorted(set(failures)), manual_ids


def suggestions(conn, result):
    saved = conn.execute("SELECT company, program, link FROM watchlist_items").fetchall()
    links = {canonical(r["link"]) for r in saved}
    names = {identity(r["company"], r["program"]) for r in saved}
    avoided = {r[0] for r in conn.execute("SELECT name_key FROM employer_preferences WHERE preference='avoid'")}
    saved_companies = {organisation(r["company"]) for r in saved}
    avoided = {organisation(n) for n in avoided}
    return [p for p in result.get("suggestions", []) if canonical(p["link"]) not in links
            and identity(p["company"], p["program"]) not in names and organisation(p["company"]) not in avoided
            and not (p.get("forecast") and organisation(p["company"]) in saved_companies)]


def filter_settings(conn):
    jobs = SearchScope.model_validate(load_scan_filters(conn).model_dump())
    options = ProgramFilters.model_validate(load_setting(conn, "program_filters"))
    if options.follow_job_scan:
        options = options.model_copy(update=jobs.model_dump())
    return options, jobs


def latest(conn):
    result = load_setting(conn, "program_scan")
    options, jobs = filter_settings(conn)
    changed = bool(result and result.get("search") != options.model_dump())
    if changed or (result and datetime.now(timezone.utc) - datetime.fromisoformat(result["scanned_at"]) >= INTERVAL):
        result["suggestions"] = []
    return {**result, "suggestions": suggestions(conn, result), "filters": options.model_dump(),
            "job_filters": jobs.model_dump(), "filters_changed": changed}


def scan(discover=True):
    if not _lock.acquire(blocking=False):
        return None
    try:
        with db_session() as conn:
            previous = load_setting(conn, "program_scan")
            if not discover:
                last = previous.get("checked_at")
                if not last or datetime.now(timezone.utc) - datetime.fromisoformat(last) < INTERVAL:
                    return None
            rows = [dict(row) for row in conn.execute("SELECT * FROM watchlist_items")]
            avoided = {row[0] for row in conn.execute("SELECT name_key FROM employer_preferences WHERE preference='avoid'")}
            companies = scan_companies(conn)
            options, _ = filter_settings(conn)
            filters = CompiledScanFilters(ScanFilters.model_validate(options.model_dump())) if discover else None

        avoided = {organisation(n) for n in avoided}
        today = date.today()
        updates, candidates, failures, manual_ids = collect(rows, companies, filters, avoided, today, options)
        now = utc_now_iso()
        with db_session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            checked = opened = 0
            for row, window, posting in updates:
                if window is None:
                    checked += conn.execute(
                        "UPDATE watchlist_items SET checked_at=? WHERE id=? AND status='Watching' AND updated_at=?",
                        (now, row["id"], row["updated_at"]),
                    ).rowcount
                    continue
                status = "Opened" if window.opened else "Watching"
                past = window.previous
                # Keep a manually supplied date when a notice has no new date for this round.
                upcoming = row["confirmed_open_date"]
                if upcoming and (upcoming <= today.isoformat()) != window.opened:
                    upcoming = None
                deadline = window.closes
                if not deadline and row["closes_date"] >= today.isoformat() and (window.opened or upcoming):
                    deadline = row["closes_date"]
                changed = conn.execute(
                    """UPDATE watchlist_items SET status=?, confirmed_open_date=?, closes_date=?,
                       previous_open_date=coalesce(?,previous_open_date),
                       previous_open_source=CASE WHEN ? IS NULL THEN previous_open_source ELSE link END,
                       posting_link=?, checked_at=?, updated_at=?
                       WHERE id=? AND status=? AND updated_at=? AND link=?""",
                    (status, window.opens or upcoming, deadline or "", past, past, posting, now, now,
                     row["id"], row["status"], row["updated_at"], row["link"]),
                ).rowcount
                checked += changed
                opened += int(changed and window.opened and row["status"] != "Opened")
            result = {"checked_at": now, "checked": checked, "opened": opened, "failures": failures,
                      "suggestions": candidates, "manual_ids": manual_ids,
                      "search": options.model_dump() if discover else previous.get("search"),
                      "scanned_at": now if discover else previous["scanned_at"]}
            result["suggestions"] = suggestions(conn, result)
            save_setting(conn, "program_scan", result)
            return latest(conn)
    finally:
        _lock.release()


async def monitor():
    while True:
        try:
            await asyncio.to_thread(scan, discover=False)
        except Exception:
            log.exception("Could not refresh Watchlist programs")
        await asyncio.sleep(300)

