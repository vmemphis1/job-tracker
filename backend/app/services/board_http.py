import html
import json
import re
import ssl
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any, TypeVar

import httpx
from pydantic_core import from_json

from app.once import once
from app.pages_first import for_page, step_aside

Item = TypeVar("Item")
Query = TypeVar("Query")
Result = TypeVar("Result")

UA_HEADERS = {"User-Agent": "Mozilla/5.0 (personal job tracker)"}
CONNECT_SECONDS = 8
READ_SECONDS = 20

# The only hosts the scanner may contact, including after a redirect.
ALLOWED_ATS_HOSTS = {
    "boards-api.greenhouse.io",
    "boards-api.eu.greenhouse.io",
    "api.lever.co",
    "api.eu.lever.co",
    "api.ashbyhq.com",
    "api.smartrecruiters.com",
    "www.amazon.jobs",
    "careers.pageuppeople.com",
    "smartjobs.qld.gov.au",
    "careers.ey.com",
    "careers.anz.com",
    "api.adzuna.com",
    "www.atlassian.com",
    "careers.virginaustralia.com",
    "kiongroup.wd3.myworkdayjobs.com",
    "cba.wd3.myworkdayjobs.com",
    "leidos.wd5.myworkdayjobs.com",
    "lseg.wd3.myworkdayjobs.com",
    "adobe.wd5.myworkdayjobs.com",
}


class DisallowedHostError(Exception):
    """Raised before any request that would leave the job board APIs or drop HTTPS."""


class IncompleteResults(Exception):
    """A search that failed part of the way. The jobs it had found by then are still worth showing."""

    def __init__(self, jobs: list[dict[str, Any]]):
        super().__init__("Only some of the results could be read")
        self.jobs = jobs


PUBLIC_FEEDS = {
    "/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
    "/workopia/Australia-Graduate-Jobs/main/README.md",
    "/KSaifStack/SearchTern-Listings/main/countries/AU.md",
}


JOB_PATHS = {
    "www.atlassian.com": r"/company/careers/details/[\w-]+",
    "careers.virginaustralia.com": r"/jobs/[\w-]+",
    "careers.pageuppeople.com": r"/\d+/\w+/en/job/\d+/[^/]+",
    "careers.anz.com": r"/job/[^/]+/\d+",
    "careers.ey.com": r"/ey/job/[^/]+/\d+",
    "smartjobs.qld.gov.au": r"/jobs/[\w.-]+",
    "workopia.io": r"/jobs/[a-z0-9-]+",
    "jobs.ashbyhq.com": r"/[\w.-]+/[\w-]+",
    "jobs.jobvite.com": r"/[\w.-]+/job/[\w-]+",
    "jobs.apple.com": r"/[\w-]+/details/[\w-]+(?:/[^/]+)?",
    "www.amazon.jobs": r"/(?:[\w-]+/)?jobs/\d+(?:/[^/]+)?",
    "amazon.jobs": r"/(?:[\w-]+/)?jobs/\d+(?:/[^/]+)?",
    "apply.workable.com": r"/api/v2/accounts/[\w-]+/jobs/[\w-]+",
    "lifeattiktok.com": r"/search/\d+",
    "jobs.bytedance.com": r"/[\w-]+/position/\d+/detail",
    "joinbytedance.com": r"/search/\d+",
}


def workday_board_allowed(host: str, path: str) -> bool:
    """An employer's career site on Workday, and the list of jobs behind it."""
    employer = re.fullmatch(r"([a-z0-9-]+)\.wd\d{1,3}\.myworkdayjobs\.com", host)
    return bool(employer) and bool(re.fullmatch(
        rf"/(?:[a-z]{{2}}-[A-Z]{{2}}/)?[\w-]+/?|/wday/cxs/{re.escape(employer[1])}/[\w-]+/(?:jobs|job/[^?#]+)", path,
    ))


def job_page_allowed(host: str, path: str) -> bool:
    if re.fullmatch(r"[\w-]+\.wd\d+\.myworkdayjobs\.com", host):
        return bool(re.fullmatch(r"/(?:[a-z]{2}-[A-Z]{2}/)?[\w-]+/job/[^?#]+", path))
    if re.fullmatch(r"[\w-]+\.icims\.com", host):
        return bool(re.fullmatch(r"/jobs/\d+/(?:[^/]+/)?job/?", path))
    return host in JOB_PATHS and bool(re.fullmatch(JOB_PATHS[host], path.rstrip("/")))


def _check_destination(request: httpx.Request) -> None:
    personio = re.fullmatch(r"[a-z0-9-]+\.jobs\.personio\.de", request.url.host)
    feed = request.url.host == "raw.githubusercontent.com" and request.url.path in PUBLIC_FEEDS
    page = job_page_allowed(request.url.host, request.url.path)
    workday = workday_board_allowed(request.url.host, request.url.path)
    if (request.url.scheme != "https" or request.url.port not in (None, 443) or request.url.userinfo
            or not (personio or feed or page or workday or request.url.host in ALLOWED_ATS_HOSTS)):
        raise DisallowedHostError(f"Refusing to contact {request.url.scheme}://{request.url.host}")


@once
def certificates() -> ssl.SSLContext:
    """The certificates to trust. Loading them takes a while on a small computer, so every client shares them."""
    return httpx.create_ssl_context()


def board_client(**options: Any) -> httpx.Client:
    return httpx.Client(
        headers=UA_HEADERS, timeout=httpx.Timeout(READ_SECONDS, connect=CONNECT_SECONDS), verify=certificates(),
        follow_redirects=True, max_redirects=3, event_hooks={"request": [_check_destination]}, **options,
    )


_shared: dict[str, httpx.Client] = {}
_shared_lock = threading.Lock()


def shared_client(url: str) -> httpx.Client:
    """Keep connections open between requests. Setting up a new one can take longer than the request itself.

    Every site has its own client, because each request checks all the connections of the client it uses.
    """
    site = ".".join((urllib.parse.urlsplit(url).hostname or "").split(".")[-2:])
    with _shared_lock:
        if site not in _shared:
            _shared[site] = board_client(
                limits=httpx.Limits(max_connections=60, max_keepalive_connections=12, keepalive_expiry=30),
                # Requests stay unrelated to each other, so no site can recognise a later one by its cookies.
                cookies=CookieJar(DefaultCookiePolicy(allowed_domains=())),
            )
        return _shared[site]


def unpack(text: bytes | str) -> Any:
    """Read JSON with the parser that Pydantic brings along, which only needs half the time."""
    try:
        return from_json(text)
    except ValueError:
        # Some sites cut a text off in the middle of an emoji. The database cannot store the half that is left.
        return json.loads(json.dumps(json.loads(text), ensure_ascii=False).encode(errors="ignore"))


def fetch_board(url: str, timeout: float = READ_SECONDS, *, xml: bool = False, text: bool = False) -> Any:
    attempts = 3
    for attempt in range(1, attempts + 1):
        try:
            resp = shared_client(url).get(url, timeout=httpx.Timeout(timeout, connect=min(timeout, CONNECT_SECONDS)))
            # The answer has been read. Its stream refers back to it, which would keep every list in memory for longer.
            resp.stream = httpx.ByteStream(b"")
            step_aside()
            resp.raise_for_status()
            if text:
                return resp.text
            return ET.fromstring(resp.content) if xml else unpack(resp.content)
        except DisallowedHostError:
            raise
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500 or attempt == attempts:
                raise
        except Exception as exc:  # noqa: BLE001
            # A site that stayed silent twice rarely answers the third time, and waiting for it holds up the scan.
            if attempt == attempts or (attempt == 2 and isinstance(exc, httpx.TimeoutException)):
                raise
        time.sleep(1.2 * attempt)


def in_parallel(task: Callable[[Item], Result], items: Sequence[Item], workers: int = 6) -> list[Result]:
    """Make a few requests to one site at the same time and return the results in order."""
    size = max(1, min(workers, len(items)))
    with ThreadPoolExecutor(size, initializer=for_page.set, initargs=(for_page.get(),)) as pool:
        return list(pool.map(task, items))


def search_in_rounds(
    search: Callable[[Query], tuple[list[dict[str, Any]], Sequence[Query]]], queries: Sequence[Query], requests: int,
) -> list[dict[str, Any]]:
    """Collect the results of several queries within a number of requests. The first queries matter most.

    The search function returns the jobs on a page and the queries for the pages after it.
    First pages get up to 60% of the requests, so that a long list of queries leaves room for deeper pages.
    The first failure ends the search.
    """
    jobs: dict[str, dict[str, Any]] = {}
    failures: list[Exception] = []

    def attempt(query: Query) -> tuple[list[dict[str, Any]], Sequence[Query]]:
        if failures:
            return [], []
        try:
            return search(query)
        except Exception as exc:  # noqa: BLE001
            failures.append(exc)
            return [], []

    batch, waiting = queries[:max(1, requests * 3 // 5)], list(queries[max(1, requests * 3 // 5):])
    while batch and not failures:
        requests -= len(batch)
        deeper = []
        for found, following in in_parallel(attempt, batch):
            jobs.update((job["id"], job) for job in found)
            deeper.extend(following)
        waiting = deeper + waiting
        batch = waiting[:max(0, requests)]
        waiting = waiting[len(batch):]
    if failures and jobs:
        raise IncompleteResults(list(jobs.values())) from failures[0]
    if failures:
        raise failures[0]
    return list(jobs.values())


TAG = re.compile(r"<[^>]+>")
GAP = re.compile(r"\s{3,}")


def strip_html(s: str | None) -> str:
    return " ".join(TAG.sub(" ", html.unescape(s or "")).split())


def ad_text(job: dict[str, Any]) -> str:
    """An ad in plain text. Most jobs on a board never match a search, so this only cleans up the ones that do."""
    if "markup" in job:
        # Greenhouse escapes its markup, so the text inside can still hold escaped characters after one pass.
        job["desc"] = strip_html(strip_html(job.pop("markup")))
    elif job.get("desc"):
        # Long gaps slow down the search for pay and experience.
        job["desc"] = GAP.sub(lambda gap: "\n\n"[:gap[0].count("\n")] or " ", job["desc"])
    return job.get("desc") or ""
