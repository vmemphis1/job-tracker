import html
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

UA_HEADERS = {"User-Agent": "Mozilla/5.0 (personal job tracker)"}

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
    if (request.url.scheme != "https" or request.url.port not in (None, 443) or request.url.userinfo
            or not (personio or feed or page or request.url.host in ALLOWED_ATS_HOSTS)):
        raise DisallowedHostError(f"Refusing to contact {request.url.scheme}://{request.url.host}")


def board_client(timeout: float = 35.0) -> httpx.Client:
    return httpx.Client(
        headers=UA_HEADERS, timeout=timeout, follow_redirects=True, max_redirects=3,
        event_hooks={"request": [_check_destination]},
    )


def fetch_board(url: str, timeout: float = 35.0, *, xml: bool = False, text: bool = False) -> Any:
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with board_client(timeout) as client:
                resp = client.get(url)
                resp.raise_for_status()
                if text:
                    return resp.text
                return ET.fromstring(resp.content) if xml else resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise
            last_err = exc
        except DisallowedHostError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(1.2 * (attempt + 1))
    assert last_err is not None
    raise last_err


def strip_html(s: str | None) -> str:
    text = html.unescape(s or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()
