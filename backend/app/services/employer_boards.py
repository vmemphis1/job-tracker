"""Direct employer sources. Only complete listings can be used to retire old jobs."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, NamedTuple

import httpx

from app.job_locations import with_country
from app.services.australian_boards import name_places
from app.services.board_http import IncompleteResults, board_client, fetch_board, strip_html, unpack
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
                place = unpack(raw) if isinstance(raw, str) else raw
                locations.append(with_country(place.get("city") or "", place.get("countryIso2a")))
            try:
                posted = datetime.strptime(row.get("posted_date") or "", "%B %d, %Y").date().isoformat()
            except ValueError:
                posted = None
            preferred = strip_html(row.get("preferred_qualifications"))
            jobs[job_id] = {
                "id": job_id, "title": row["title"].strip(),
                "location": "; ".join(dict.fromkeys(filter(None, locations))) or row.get("normalized_location") or "Australia",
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


# Career sites in the starter list, with the Workday server that each one is on.
WORKDAY_SITES = {
    "kiongroup": ("wd3", "kiongroup"),
    "cba": ("wd3", "CommBank_Careers"),
    "leidos": ("wd5", "External"),
    "lseg": ("wd3", "Careers"),
    "adobe": ("wd5", "external_experienced"),
}
# The token of a site that was learned from an ad names all three parts, as in usyd.wd105/USYD_Careers.
WORKDAY_TOKEN = re.compile(r"([a-z0-9][a-z0-9-]*)\.(wd\d{1,3})/([\w-]+)")
WORKDAY_AU = "d903bb3fedad45039383f6de334ad4db"
WORKDAY_PAGE = 20


class WorkdaySite(NamedTuple):
    employer: str
    server: str
    name: str

    @property
    def page(self) -> str:
        return f"https://{self.employer}.{self.server}.myworkdayjobs.com/{self.name}"

    @property
    def api(self) -> str:
        return f"https://{self.employer}.{self.server}.myworkdayjobs.com/wday/cxs/{self.employer}/{self.name}"


def workday_site(token: str) -> WorkdaySite:
    if token in WORKDAY_SITES:
        return WorkdaySite(token, *WORKDAY_SITES[token])
    learned = WORKDAY_TOKEN.fullmatch(token)
    if not learned:
        raise ValueError("Unknown Workday board")
    return WorkdaySite(*learned.groups())


def requisition(address: str) -> str:
    """The job number at the end of a Workday address. Every site of an employer adds its own ending, as in JR-0099412-1."""
    number = address.partition("?")[0].rstrip("/").rpartition("/")[2].rpartition("_")[2]
    return re.sub(r"(?<=\d{3})-\d{1,2}$", "", number)


WORKDAY_LINK = re.compile(
    r"https://([a-z0-9][a-z0-9-]*)\.(wd\d{1,3})\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?(?![a-z]{2}-[A-Z]{2}/?$)([\w-]+)"
    r"(?:(/job/[^?#]+)|(?=[/?#]|$))"
)


def workday_board(link: str) -> str | None:
    """The board behind a link to a Workday career site or to one of its ads."""
    found = WORKDAY_LINK.match(link)
    if not found:
        return None
    employer, server, name = found.groups()[:3]
    for token, (known_server, known_name) in WORKDAY_SITES.items():
        if (token, known_server, known_name.casefold()) == (employer, server, name.casefold()):
            return token
    return f"{employer}.{server}/{name}"


def workday_reference(link: str) -> tuple[str, str] | None:
    """The board that a Workday ad belongs to and its job number."""
    found = WORKDAY_LINK.match(link)
    return (workday_board(link), requisition(link)) if found and found[4] else None


def _retry_delay(value: str, fallback: float) -> float:
    try:
        if value.isdecimal():
            return float(value)
        when = parsedate_to_datetime(value)
        return max(0, (when - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return fallback


class SiteBusy(ValueError):
    """The site has asked for a pause that is longer than a scan can wait."""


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
                    raise SiteBusy("Workday rate limit. Board check deferred until a later scan.")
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


# Read one employer at a time on each Workday server to avoid concurrent bursts.
_server_locks: dict[str, threading.Lock] = {}
_workday_requests: dict[str, WorkdayRequests] = {}
_workday_setup = threading.Lock()


def _server_lock(site: WorkdaySite) -> threading.Lock:
    with _workday_setup:
        return _server_locks.setdefault(site.server, threading.Lock())


def _requests_to(site: WorkdaySite) -> WorkdayRequests:
    with _workday_setup:
        return _workday_requests.setdefault(site.employer, WorkdayRequests())


def _workday_page(client, method, url, **kwargs):
    return client.request(method, url, **kwargs).raise_for_status()


def _australian_filter(facets: list[dict]) -> dict[str, list[str]] | None:
    """Find the site's own filter for Australia. Filters can be nested in groups."""
    for facet in facets:
        for value in facet.get("values") or []:
            if value.get("id") == WORKDAY_AU or value.get("descriptor") == "Australia":
                return {facet["facetParameter"]: [value["id"]]}
            if value.get("values") and (found := _australian_filter([value])):
                return found
    return None


def fetch_workday(company: dict[str, Any]) -> list[dict]:
    """Read an employer's jobs in Australia."""
    jobs: dict[str, dict] = {}
    try:
        _read_workday(company["token"], jobs)
    except Exception as exc:
        if jobs:
            raise IncompleteResults(list(jobs.values())) from exc
        raise
    return list(jobs.values())


def _read_workday(token: str, jobs: dict[str, dict]) -> None:
    """Add an employer's jobs in Australia page by page, so that a failure keeps the ones before it."""
    site = workday_site(token)
    requests = _requests_to(site)
    with _server_lock(site), board_client() as client:
        client.headers["Accept"] = "application/json"
        requests.run(_workday_page, client, "GET", site.page)

        def search(filters: dict[str, list[str]], offset: int) -> dict[str, Any]:
            return unpack(requests.run(_workday_page, client, "POST", site.api + "/jobs", headers={"Referer": site.page}, json={
                "appliedFacets": filters, "offset": offset, "limit": WORKDAY_PAGE, "searchText": "",
            }).content)

        filters = {"locationCountry": [WORKDAY_AU]}
        learned = token not in WORKDAY_SITES
        data = None
        if learned:
            data = search({}, 0)
            if australian := _australian_filter(data.get("facets") or []):
                filters, data = australian, None
            elif int(data["total"]) > 1000:
                raise ValueError("Too many jobs in other countries to read this Workday site")
            else:
                filters = {}  # Without a choice of country, an employer usually hires in only one.
        total, received = None, 0
        while total is None or len(jobs) < total:
            data = data or search(filters, received)
            if total is None:  # Subsequent pages may return zero for total.
                total = int(data["total"])
            known = len(jobs)
            for row in data["jobPostings"]:
                received += 1
                path = row.get("externalPath") or ""
                if not path.startswith("/job/") or not row.get("title"):
                    continue
                location = row.get("locationsText") or ""
                if re.fullmatch(r"\d+ Locations?", location, re.I):
                    location = ""
                jobs[path] = {
                    "id": path, "url": site.page + path, "title": row["title"], "posted": None, "desc": None,
                    "location": name_places([location]) if learned else with_country(location.replace(" CBD Area", ""), "AU"),
                }
            # A list that changes between two pages can repeat an ad, but every page must add something.
            if total > 0 and len(jobs) == known:
                raise ValueError("Workday did not list every job")
            data = None


def workday_detail(token: str, path: str) -> dict:
    if not path.startswith("/job/") or ".." in path.split("/") or any(c in path for c in "?#\\"):
        raise ValueError("Invalid Workday posting path")
    site = workday_site(token)
    info = _requests_to(site).run(fetch_board, site.api + path)["jobPostingInfo"]
    locations = [info.get("location"), *(info.get("additionalLocations") or [])]
    return {
        "desc": strip_html(info.get("jobDescription")),
        "location": "; ".join(loc for loc in locations if loc),
        "closes": (info.get("endDate") or "")[:10] or None,
        "closed": info.get("canApply") is False,
    }
