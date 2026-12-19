"""Direct employer sources. Only complete listings can be used to retire old jobs."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.job_locations import with_country
from app.services.board_http import board_client, fetch_board, strip_html
from app.services.job_details import page_description


def fetch_amazon(company: dict[str, Any]) -> list[dict]:
    # The board is scoped by country, independently of the user's filter.
    if company["token"] != "AUS":
        raise ValueError("Unknown Amazon Jobs board")
    jobs: dict[str, dict] = {}
    while True:
        data = fetch_board("https://www.amazon.jobs/en/search.json?normalized_country_code%5B%5D=AUS"
                           f"&offset={len(jobs)}&result_limit=100")
        if data.get("error") or data["hits"] >= 10000:
            raise ValueError(data.get("error") or "Amazon result limit reached")
        start = len(jobs)
        for row in data["jobs"]:
            job_id = str(row["id_icims"])
            locations = []
            for raw in row.get("locations") or []:
                place = json.loads(raw) if isinstance(raw, str) else raw
                locations.append(with_country(place.get("city") or "", place.get("countryIso2a")))
            try:
                posted = datetime.strptime(row.get("posted_date") or "", "%B %d, %Y").date().isoformat()
            except ValueError:
                posted = None
            preferred = strip_html(row.get("preferred_qualifications"))
            jobs[job_id] = {
                "id": job_id, "title": row["title"].strip(),
                "location": "; ".join(dict.fromkeys(filter(None, locations))) or row["normalized_location"],
                "url": "https://www.amazon.jobs" + row["job_path"], "posted": posted,
                "desc": strip_html(f"{row.get('description') or ''} {row.get('basic_qualifications') or ''}")
                        + (f" Preferred qualifications: {preferred}" if preferred else ""),
                "needs_detail": not (row.get("description") and row.get("basic_qualifications")),
            }
        if len(jobs) - start != len(data["jobs"]) or (len(jobs) == start and len(jobs) < data["hits"]):
            raise ValueError("Incomplete Amazon Jobs results")
        if len(jobs) >= data["hits"]:
            return list(jobs.values())


def fetch_atlassian(company: dict[str, Any]) -> list[dict]:
    base = "https://www.atlassian.com/company/careers"
    page = fetch_board(base + "/all-jobs", text=True)
    gallery = re.search(r'"careersGallery","parameters":\{"data":\{"type":"json","value":', page)
    if not gallery:
        raise ValueError("Atlassian jobs gallery unavailable")
    rows, _ = json.JSONDecoder().raw_decode(page, gallery.end())
    jobs = []
    for row in rows:
        item = row["fields"]
        places = []
        for location in item.get("locations") or []:
            city, country, *_ = location.split(" - ") + [""]
            places.append("Remote" if city == "Remote" else with_country(city, country))
        jobs.append({
            "id": item["id"], "title": item["title"], "location": "; ".join(places),
            "url": f"{base}/details/{item['id']}", "posted": None, "desc": "",
            "team": item.get("category", ""),
        })
    if not jobs:
        raise ValueError("Empty Atlassian jobs gallery")
    return jobs


def fetch_virgin(company: dict[str, Any]) -> list[dict]:
    base = "https://careers.virginaustralia.com/jobs/search"
    jobs = []
    for page_number in range(1, 51):
        page = fetch_board(base if page_number == 1 else f"{base}?page={page_number}", text=True)
        cards = re.findall(r'<article [^>]*aria-labelledby="link_job_title_[^>]*>(.*?)</article>', page, re.S)
        if not cards:
            raise ValueError("No Virgin Australia job cards returned")
        for card in cards:
            link = re.search(r'<a id="link_job_title_[^"]+" href="(https://careers\.virginaustralia\.com/jobs/([^"]+))">(.*?)</a>', card, re.S)
            if not link:
                raise ValueError("Incomplete Virgin Australia job card")
            places = re.findall(r'<span id="location_icon_text_[^"]+">(.*?)</span>', card, re.S)
            summary = re.search(r'<p [^>]*id="summary_[^"]+">(.*?)</p>', card, re.S)
            jobs.append({
                "id": link[2], "url": link[1], "title": strip_html(link[3]),
                "location": "; ".join(map(strip_html, places)), "posted": None,
                "desc": strip_html(summary[1]) if summary else "", "needs_detail": True,
            })
        if 'rel="next"' not in page:
            return jobs
    raise ValueError("Incomplete Virgin Australia results")


def virgin_description(slug: str) -> str:
    if not re.fullmatch(r"[\w-]+", slug):
        raise ValueError("Invalid Virgin Australia job identifier")
    page = fetch_board("https://careers.virginaustralia.com/jobs/" + slug, text=True, timeout=10)
    return page_description(page, "careers.virginaustralia.com")


# Only these public job sites are supported. Tokens never supply a host or URL.
WORKDAY_SITES = {
    "kiongroup": ("wd3", "kiongroup"),
    "cba": ("wd3", "CommBank_Careers"),
    "leidos": ("wd5", "External"),
    "lseg": ("wd3", "Careers"),
    "adobe": ("wd5", "external_experienced"),
}
WORKDAY_AU = "d903bb3fedad45039383f6de334ad4db"


def workday_urls(token: str) -> tuple[str, str]:
    cluster, site = WORKDAY_SITES[token]
    base = f"https://{token}.{cluster}.myworkdayjobs.com"
    return f"{base}/{site}", f"{base}/wday/cxs/{token}/{site}"


# Keep public Workday sessions sequential to avoid concurrent bursts on a cluster.
_workday_lock = threading.Lock()


def _retry_delay(value: str, fallback: float) -> float:
    try:
        if value.isdecimal():
            return float(value)
        when = parsedate_to_datetime(value)
        return max(0, (when - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return fallback


class WorkdayRequests:
    """Share each employer's cooldown across listings, details and subsequent scans."""

    def __init__(self):
        self.lock = threading.Lock()
        self.next_request = 0.0

    def run(self, request, *args, **kwargs):
        with self.lock:
            budget = 10.0
            for attempt, fallback in enumerate((2, 5, 30)):
                delay = self.next_request - time.monotonic()
                if delay > budget:
                    raise ValueError("Workday rate limit. Board check deferred until a later scan.")
                if delay > 0:
                    time.sleep(delay)
                    budget -= delay
                self.next_request = time.monotonic() + 0.5
                try:
                    return request(*args, **kwargs)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 429:
                        raise
                    retry = _retry_delay(exc.response.headers.get("Retry-After", "").strip(), fallback)
                    self.next_request = time.monotonic() + max(retry, fallback)
                    if attempt == 2 or retry > budget:
                        raise


_workday_requests = {token: WorkdayRequests() for token in WORKDAY_SITES}


def _workday_page(client, method, url, **kwargs):
    return client.request(method, url, **kwargs).raise_for_status()


def fetch_workday(company: dict[str, Any]) -> list[dict]:
    site, api = workday_urls(company["token"])
    requests = _workday_requests[company["token"]]
    jobs: dict[str, dict] = {}
    with _workday_lock, board_client() as client:
        client.headers["Accept"] = "application/json"
        requests.run(_workday_page, client, "GET", site)
        total = None
        while total is None or len(jobs) < total:
            response = requests.run(_workday_page, client, "POST", api + "/jobs", headers={"Referer": site}, json={
                "appliedFacets": {"locationCountry": [WORKDAY_AU]},
                "offset": len(jobs), "limit": 20, "searchText": "",
            })
            data = response.json()
            if total is None:  # Subsequent pages may return zero for total.
                total = int(data["total"])
            if total > 0 and not data["jobPostings"]:
                raise ValueError("Incomplete Workday results")
            for row in data["jobPostings"]:
                path = row["externalPath"]
                if not path.startswith("/job/") or path in jobs:
                    raise ValueError("Invalid or repeated Workday posting")
                location = row.get("locationsText") or ""
                if re.fullmatch(r"\d+ Locations?", location, re.I):
                    location = ""
                jobs[path] = {
                    "id": path, "url": site + path, "title": row["title"],
                    "location": with_country(location.replace(" CBD Area", ""), "AU"),
                    "posted": None, "desc": None,
                }
    return list(jobs.values())


def workday_detail(token: str, path: str) -> dict:
    if not path.startswith("/job/") or ".." in path.split("/") or any(c in path for c in "?#\\"):
        raise ValueError("Invalid Workday posting path")
    _, api = workday_urls(token)
    info = _workday_requests[token].run(fetch_board, api + path)["jobPostingInfo"]
    locations = [info.get("location"), *(info.get("additionalLocations") or [])]
    return {
        "desc": strip_html(info.get("jobDescription")),
        "location": "; ".join(loc for loc in locations if loc),
        "closes": (info.get("endDate") or "")[:10] or None,
        "closed": info.get("canApply") is False,
    }
