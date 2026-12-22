from __future__ import annotations

import concurrent.futures as cf
import math
import re
import threading
import time
import urllib.parse
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from functools import lru_cache, partial
from typing import Any

import httpx

from app.database import employer_key, local_today_iso
from app.job_locations import parse_job_locations, read_places, with_country
from app.pages_first import step_aside
from app.schemas import ScanFilters
from app.services.australian_boards import PAGEUP, name_places, pageup, pageup_reference
from app.services.board_http import (
    DisallowedHostError, IncompleteResults, _check_destination, ad_text, fetch_board, in_parallel, strip_html,
)
from app.services.employer_boards import (
    SiteBusy, fetch_amazon, fetch_atlassian, fetch_virgin, fetch_workday, requisition, virgin_description, workday_detail,
    workday_reference,
)
from app.services.detail_cache import DetailCache
from app.services.discovery import board_reference
from app.services.exchange_rates import ScanRates
from app.services.experience import (
    EARLY, PROGRAM_TITLE, experience_level, level_from_title, suits, years_required,
)
from app.services.job_details import detail_url, fetch_page_description
from app.services.job_titles import RoleMatcher, role_phrase
from app.services.occupations import expand_roles, industry_professions, infer_track, profession
from app.services.scan_search import annual_pay_ranges, matches_location, search_phrase
from app.services.site_queue import SiteQueue


def iso_date(ts: Any) -> str | None:
    if ts in (None, ""):
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    s = str(ts).strip()
    if len(s) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    return None


def key_for_link(link: str) -> str:
    cleaned = (link or "").strip()
    m = re.search(r"seek\.com\.au/job/(\d+)", cleaned)
    if m:
        return f"seek:{m.group(1)}"
    u = urllib.parse.urlsplit(cleaned)
    return "url:" + u.netloc.lower() + u.path.rstrip("/")


def seg(value: Any) -> str:
    """Escapes a board token or job ID so it stays one path segment and cannot add a path or query."""
    return urllib.parse.quote(str(value), safe="")


# ------------------------------------------------------------------ ATS Fetchers
def fetch_from_region(host: str, european_host: str, path: str) -> Any:
    """Some employers are only on a provider's European server. The main one answers that it does not know them."""
    try:
        return fetch_board(f"https://{host}{path}")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 404:
            raise
        try:
            return fetch_board(f"https://{european_host}{path}")
        except Exception:  # noqa: BLE001
            raise exc from None


def fetch_greenhouse_api(path: str) -> Any:
    return fetch_from_region("boards-api.greenhouse.io", "boards-api.eu.greenhouse.io", path)


def fetch_lever_api(path: str) -> Any:
    return fetch_from_region("api.lever.co", "api.eu.lever.co", path)


def greenhouse_location(job: dict[str, Any]) -> str:
    """Some employers write how people work instead, such as Hybrid, and name the city in a field of their own."""
    location = (job.get("location") or {}).get("name") or ""
    fields = [field.get("value") for field in job.get("metadata") or [] if "location" in (field.get("name") or "").lower()]
    if not fields or any(place.country or place.city for place in read_places(location)):
        return location
    values = [value for field in fields for value in (field if isinstance(field, list) else [field])]
    places = "; ".join(value for value in values if isinstance(value, str) and read_places(value))
    return f"{places} ({location.replace('; ', ' or ')})" if places and location else places or location


def fetch_greenhouse(company: dict[str, Any]) -> list[dict[str, Any]]:
    content = "" if company.get("without_ads") else "?content=true"
    data = fetch_greenhouse_api(f"/v1/boards/{seg(company['token'])}/jobs{content}")
    out = []
    for j in data["jobs"]:
        out.append({
            "id": str(j["id"]),
            "title": (j.get("title") or "").strip(),
            "location": greenhouse_location(j),
            "url": j.get("absolute_url") or "",
            "closes": iso_date(j.get("application_deadline")),
            "posted": iso_date(j.get("first_published") or j.get("updated_at")),
            "team": " ".join(d.get("name") or "" for d in j.get("departments") or []),
            "comp": "",
            "markup": j.get("content") or "",
        })
    return out


def lever_description(job: dict) -> str:
    sections = [job.get("descriptionPlain") or strip_html(job.get("description"))]
    sections.extend(strip_html(section.get("content")) for section in job.get("lists") or [])
    sections.append(job.get("additionalPlain") or strip_html(job.get("additional")))
    return " ".join(filter(None, sections))


def fetch_lever(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_lever_api(f"/v0/postings/{seg(company['token'])}?mode=json")
    out = []
    for j in data:
        cat = j.get("categories") or {}
        primary = cat.get("location") or ""
        others = [loc for loc in cat.get("allLocations") or [] if loc and loc != primary]
        locations = [with_country(primary, j.get("country")), *others]
        salary = j.get("salaryRange") or {}
        pay = ""
        if salary.get("interval") in ("per-year", "year", "yearly") and salary.get("currency"):
            pay = salary["currency"] + " " + "–".join(str(salary[k]) for k in ("min", "max") if salary.get(k))
        out.append({
            "id": str(j["id"]),
            "title": (j.get("text") or "").strip(),
            "location": "; ".join(filter(None, locations)),
            "url": j.get("hostedUrl") or "",
            "posted": iso_date(j.get("createdAt")),
            "team": cat.get("team") or "",
            "comp": pay.strip(),
            "desc": lever_description(j),
        })
    return out


def fetch_ashby(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_board(f"https://api.ashbyhq.com/posting-api/job-board/{seg(company['token'])}?includeCompensation=true")
    out = []
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        locations = []
        for place in [j, *(j.get("secondaryLocations") or [])]:
            address = (place.get("address") or {}).get("postalAddress") or {}
            name = place.get("location") or address.get("addressLocality") or ""
            locations.append(with_country(name, address.get("addressCountry")))
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        out.append({
            "id": str(j["id"]),
            "title": (j.get("title") or "").strip(),
            "location": "; ".join(dict.fromkeys(filter(None, locations))),
            "url": j.get("jobUrl") or "",
            "posted": iso_date(j.get("publishedAt")),
            "team": j.get("department") or j.get("team") or "",
            "comp": comp,
            "desc": j.get("descriptionPlain") or strip_html(j.get("descriptionHtml")),
        })
    return out


def fetch_smartrecruiters(company: dict[str, Any]) -> list[dict[str, Any]]:
    token = seg(company["token"])

    def page(offset: int) -> dict[str, Any]:
        return fetch_board(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100&offset={offset}")

    first = page(0)
    total, step = first["totalFound"], len(first["content"])
    rows = list(first["content"])
    if total > 20000 or (total and not step):
        raise ValueError("Incomplete SmartRecruiters results")
    if step < total:
        for data in in_parallel(page, range(step, total, step)):
            rows.extend(data["content"])
    if len(rows) < total:
        raise ValueError("Incomplete SmartRecruiters results")
    return [
        {
            "id": str(j["id"]),
            "title": (j.get("name") or "").strip(),
            "location": ", ".join(filter(None, ((j.get("location") or {}).get(k) for k in ("city", "region", "country")))),
            "url": f"https://jobs.smartrecruiters.com/{token}/{j['id']}",
            "posted": iso_date(j.get("releasedDate")),
            "team": (j.get("department") or {}).get("label", "") or "",
            "experience_label": (j.get("experienceLevel") or {}).get("label", "") or "",
            "comp": "",
            "desc": None,
        }
        for j in {j["id"]: j for j in rows}.values()
    ]


def fetch_personio(company: dict[str, Any]) -> list[dict[str, Any]]:
    slug = company["token"].lower()
    if not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError("Enter the Personio company subdomain")
    base = f"https://{slug}.jobs.personio.de"
    root = fetch_board(f"{base}/xml?language=en", xml=True)
    if root.tag != "workzag-jobs":
        raise ValueError("Unexpected Personio response")
    return [
        {
            "id": job.findtext("id"),
            "title": job.findtext("name", ""),
            "location": job.findtext("office", ""),
            "url": f"{base}/job/{job.findtext('id')}?language=en",
            "posted": iso_date(job.findtext("createdAt")),
            "desc": " ".join(strip_html(v.text) for v in job.findall("./jobDescriptions/jobDescription/value")),
        }
        for job in root.findall("position")
    ]


def fetch_pageup(company: dict[str, Any]) -> list[dict[str, Any]]:
    return pageup(company["token"])


FETCHERS = {
    "amazon": fetch_amazon,
    "atlassian": fetch_atlassian,
    "virgin": fetch_virgin,
    "workday": fetch_workday,
    "pageup": fetch_pageup,
    "personio": fetch_personio,
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
}

ATS_LABELS = {
    "amazon": "Amazon Jobs",
    "atlassian": "Atlassian Careers",
    "virgin": "Virgin Australia Careers",
    "workday": "Workday",
    "pageup": "PageUp",
    "personio": "Personio",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "smartrecruiters": "SmartRecruiters",
}


def fetch_description(company: dict[str, Any], job_id: str) -> str:
    ats = company["ats"]
    token = company["token"]
    if ats == "greenhouse":
        data = fetch_greenhouse_api(f"/v1/boards/{seg(token)}/jobs/{seg(job_id)}")
        return ad_text({"markup": data.get("content") or ""})
    if ats == "smartrecruiters":
        data = fetch_board(f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings/{seg(job_id)}")
        sections = (data.get("jobAd") or {}).get("sections") or {}
        return " ".join(strip_html((v or {}).get("text", "")) for v in sections.values()).strip()
    if ats == "lever":
        return lever_description(fetch_lever_api(f"/v0/postings/{seg(token)}/{seg(job_id)}"))
    if ats == "ashby":
        data = fetch_board(f"https://api.ashbyhq.com/posting-api/job-board/{seg(token)}")
        for job in data["jobs"]:
            if str(job.get("id")) == str(job_id):
                return job.get("descriptionPlain") or strip_html(job.get("descriptionHtml"))
    return ""


def test_company_board(company: dict[str, Any]) -> dict[str, Any]:
    fetcher = FETCHERS.get(company["ats"])
    if not fetcher:
        raise ValueError(f"Unsupported ATS: {company['ats']}")
    jobs = fetcher(company)
    sample = [{"title": j["title"], "location": j["location"], "posted": j["posted"]} for j in jobs[:8]]
    return {"total_jobs": len(jobs), "sample": sample}


# ------------------------------------------------------------------ Rules Engine
LEVELS = {"experienced": "Experienced", "internship": "Internship"}
WHY_FITS = {
    "graduate": "Open to graduates", "entry": "Early-career role", "beginner": "Often a first job",
    "internship": "Internship", "experienced": "Experienced role", "unstated": "No experience level stated",
}


@lru_cache(maxsize=2)
def role_matcher(roles: tuple[str, ...], include_related: bool) -> RoleMatcher:
    """Scans often repeat the same search, so they share what they learn about each title."""
    return RoleMatcher(roles, expand_roles(roles, include_related))


class CompiledScanFilters:
    def __init__(self, filters: ScanFilters, title_query: str = ""):
        self.filters = filters
        self.rates = ScanRates()
        self.title_terms = title_query.casefold().split()
        self.matcher = role_matcher(tuple(filters.roles), filters.include_related_titles)
        self.professions = industry_professions(filters.roles)
        self.locations = [query for term in filters.location.split(";") if (query := term.strip())]
        # Only these filters depend on what the full ad says.
        self.reads_ads = filters.experience != "any" or filters.min_annual_pay is not None
        self._places: dict[str, bool] = {}

    def matches_role(self, job: dict[str, Any]) -> bool:
        title = job.get("title", "")
        if self.title_terms and not all(term in title.casefold() for term in self.title_terms):
            return False
        if not self.filters.roles:
            return True
        if self.matcher.matches(title) or (self.professions and profession(title) in self.professions):
            return True
        # Rotational programs often list their individual streams only in the ad.
        if PROGRAM_TITLE.search(title):
            streams = role_phrase(f"{job.get('team') or ''} {ad_text(job)}")
            return any(phrase in streams for phrase in self.matcher.phrases)
        return False

    def matches_place(self, location: str) -> bool:
        if not self.locations:
            return True
        # Boards repeat the same few places for hundreds of jobs.
        if location not in self._places:
            self._places[location] = any(matches_location(location, query, broad=True) for query in self.locations)
        return self._places[location]

    def matches_posting(self, job: dict[str, Any]) -> bool:
        step_aside()
        return self.matches_place(job.get("location", "")) and self.matches_role(job)

    @property
    def narrow(self) -> bool:
        """Whether the search only fits a small part of what an employer advertises."""
        return bool(self.locations and (self.filters.roles or self.title_terms))

    @staticmethod
    def experience_label(item: dict[str, Any]) -> str:
        label = item.get("experience_label") or ""
        if (item.get("team") or "").casefold() in {"graduates", "graduate program", "new grads"}:
            label += " graduate"
        return label

    def title_rules_out(self, item: dict[str, Any]) -> bool:
        """A senior title settles an entry level search, so there is no need to download the full ad."""
        level = level_from_title(item["title"], self.experience_label(item))
        return level is not None and not suits(self.filters.experience, level, item["title"])

    def assess_posting(self, item: dict[str, Any], desc: str) -> dict[str, Any] | None:
        outcome = self.screen(item, desc)
        return outcome if isinstance(outcome, dict) else None

    def screen(self, item: dict[str, Any], desc: str) -> dict[str, Any] | str:
        title = item["title"]
        sector = item.get("sector", "")
        yrs = years_required(desc.partition(" Preferred qualifications:")[0] if item.get("ats") == "amazon" else desc)
        level = experience_level(title, desc, yrs, self.experience_label(item))
        if not suits(self.filters.experience, level, title, self.filters.include_unknown_experience):
            return "unclear" if level == "unstated" else "experience"

        pay = item.get("comp") or ""
        if not pay and self.filters.min_annual_pay is None:
            advertised = next(annual_pay_ranges(desc, item.get("location", "")), None)
            if advertised:
                pay = advertised.label
        if self.filters.min_annual_pay is not None:
            location = item.get("location", "")
            amounts = list(annual_pay_ranges(pay, location, compensation_field=True))
            amounts = amounts or list(annual_pay_ranges(desc, location))
            comparable = []
            for amount in amounts:
                value = self.rates.convert(amount.upper, amount.currency, self.filters.currency)
                if value is not None:
                    comparable.append((value, amount.label))
            if not comparable:
                if not self.filters.include_unknown_pay:
                    return "pay"
            else:
                upper, label = max(comparable)
                if upper < self.filters.min_annual_pay:
                    return "pay"
                pay = pay or label

        early = level in EARLY
        if self.filters.experience == "experienced":
            score = 2 * (level == "experienced") + (yrs is not None)
        else:
            score = 2 * early + (yrs is not None and yrs <= 1) - (yrs == 2)
        asks = (
            "No minimum years of experience stated" if yrs is None else
            "Asks for less than a year of experience" if yrs == 0 else
            f"Asks for {yrs} year{'s' if yrs > 1 else ''} of experience"
        )
        return {
            "priority": "A" if score >= 3 else "B" if score >= 2 else "C",
            "level": "Early-career" if early else LEVELS.get(level, "Open level"),
            "why_fits": ". ".join(filter(None, [WHY_FITS[level], asks, sector and f"{sector} employer"])) + ".",
            "watch_outs": f"Asks for {yrs}+ years of experience." if yrs else "",
            "years_required": yrs,
            "pay": pay or "Not stated",
            "track": infer_track(title, sector),
        }


class ApplicationIndex:
    """Recognize the same posting even when it was originally saved from another source."""

    def __init__(self, applications: list[dict[str, Any]]):
        self.keys = {row["dedupe_key"] for row in applications if row["dedupe_key"]}
        self.links = {self.link(row["link"]) for row in applications if row["link"]}
        self.cross_posts: dict[tuple[str, str, str, str], str] = {}
        for row in applications:
            # Two different ATS requisitions can have the same title and city.
            # Only infer cross-posts for active, externally saved applications.
            if row["status"] == "Rejected" or (row["dedupe_key"] or "").split(":")[0] in FETCHERS:
                continue
            for identity in self.identities(row["company"], row["role"], row["location"]):
                self.cross_posts[identity] = (row["applied_at"] or "")[:10]

    @staticmethod
    def link(url: str) -> str:
        try:
            parts = urllib.parse.urlsplit(url)
            params = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query)
                      if not k.startswith("utm_") and k not in {"ref", "source", "gh_src"}]
            return parts.netloc.lower() + parts.path.rstrip("/") + "?" + urllib.parse.urlencode(sorted(params))
        except ValueError:
            return url

    @staticmethod
    def identities(company: str, title: str, location: str):
        for place in parse_job_locations(location):
            if place.country and place.city:
                yield (employer_key(company), search_phrase(title), place.country, place.city)

    def match(self, item: dict[str, Any]) -> str | None:
        if item["key"] in self.keys or (item["url"] and self.link(item["url"]) in self.links):
            return "posting"
        for identity in self.identities(item["company"], item["title"], item["location"]):
            applied = self.cross_posts.get(identity)
            if applied and (not item["posted"] or item["posted"] <= applied):
                return "employer_title_city"
        return None


class PostingIndex:
    """Prefer direct advertisements. Keep distinct requisitions and later rounds separate."""

    def __init__(self, saved):
        self.links = {}
        self.by_title = {}
        for row in saved:
            self.add(row)

    @staticmethod
    def link_key(row):
        if not row["link"]:
            return None
        if reference := board_reference(row["link"]):
            return reference
        if reference := workday_reference(row["link"]):
            # An employer can list one job on several of its Workday sites.
            return reference[0].partition(".")[0], reference[1]
        if reference := pageup_reference(row["link"]):
            return reference
        return employer_key(row["company"]), ApplicationIndex.link(row["link"])

    def add(self, row):
        if key := self.link_key(row):
            self.links[key] = row["dedupe_key"]
        for identity in ApplicationIndex.identities(row["company"], row["role"], row["location"]):
            self.by_title.setdefault(identity, []).append((row["dedupe_key"] or "", row["posted_date"]))

    def duplicate(self, row):
        key = self.link_key(row)
        current = row["dedupe_key"]
        if key in self.links and self.links[key] != current:
            return True
        for identity in ApplicationIndex.identities(row["company"], row["role"], row["location"]):
            for previous, date in self.by_title.get(identity, ()):
                if not previous or previous.rpartition(":")[0] == current.rpartition(":")[0]:
                    continue
                if date and row["posted_date"]:
                    if date == row["posted_date"]:
                        return True
                elif any(k.startswith(("feed:workopia:", "feed:searchtern:", "feed:adzuna-", "feed:simplify:"))
                         for k in (previous, current)):
                    return True
        return False


def in_australia(location: str) -> bool:
    return any(place.country == "Australia" for place in parse_job_locations(location))


def employer_board(link: str, location: str) -> tuple[str, str, str] | None:
    """The employer's own board behind a directory ad, with a way to recognise the job on it."""
    if reference := board_reference(link):
        return reference
    # Workday boards are only read for jobs in Australia.
    if in_australia(location) and (reference := workday_reference(link)):
        return "workday", *reference
    return None


# Some job lists are slow to read. They are used again for a short while, which covers trying out different searches.
SLOW_LISTS = timedelta(hours=2)
# Workday limits its visitors, so only a few of its employers are added at a time.
NEW_WORKDAY_BOARDS = 5


def readable(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Leave out the ads without the text that every scan compares. One strange entry must not stop the scan."""
    return [job for job in jobs if job.get("title")
            and all(isinstance(job.get(part), str) for part in ("title", "location", "url"))
            and all(isinstance(job.get(part) or "", str) for part in ("company", "closes"))]


def read_listing(
    board: dict[str, Any], cache: DetailCache | None = None, wanted: Callable[[dict], bool] | None = None,
) -> list[dict[str, Any]]:
    """Every job on a board or in a directory. With a test for the jobs that are wanted, their ads can be left out."""
    if board["ats"] == "greenhouse" and wanted:
        # With all its ads, a board is 12 times larger. Asking for single ads instead only pays off for a few of many.
        jobs = readable(FETCHERS["greenhouse"](board | {"without_ads": True}))
        if sum(map(wanted, jobs)) <= min(25, len(jobs) // 40):
            return jobs
    kept_as = board["token"] if board["ats"] == "workday" else board.get("kept_as")
    request = "listing", board["ats"], kept_as
    if cache and kept_as and (saved := cache.get(request, SLOW_LISTS)):
        return saved["jobs"]
    jobs = readable(board["fetch"]() if board["ats"] == "feed" else FETCHERS[board["ats"]](board))
    if cache and kept_as:
        cache.add(request, {"jobs": jobs})
    return jobs


# How many things to ask a site for at the same time, the same as a browser. Workday only allows one.
AT_ONCE = 6


def board_site(company: dict[str, Any]) -> tuple[tuple[str, str], int]:
    """The site that a job list comes from, and how many of its lists to read at once. PageUp keeps many employers on one."""
    if company["ats"] == "pageup" or (company["ats"] == "feed" and company["token"] in PAGEUP):
        return ("pageup", ""), AT_ONCE
    return (company["ats"], company["token"]), 1


def temporary(exc: Exception) -> bool:
    """Whether the same request could well succeed later."""
    if isinstance(exc, IncompleteResults):
        return temporary(exc.__cause__)
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, (httpx.TransportError, SiteBusy))


def read_board(
    board: dict[str, Any], cache: DetailCache | None = None, wanted: Callable[[dict], bool] | None = None,
) -> tuple[list[dict[str, Any]], Exception | None]:
    """The jobs on a board, and the reason if some or all of them could not be read."""
    try:
        return read_listing(board, cache, wanted), None
    except Exception as exc:  # noqa: BLE001
        return readable(exc.jobs) if isinstance(exc, IncompleteResults) else [], exc


def verified_boards(
    postings, registered, limit=15, cache: DetailCache | None = None, wanted: Callable[[dict], bool] | None = None,
) -> list[tuple[dict, list[dict], bool]]:
    """Find the employers' own boards behind directory ads. Learn one only if it really lists the job that led to it.

    Each comes with its jobs and whether those are all of them.
    """
    registered = {(ats, token.casefold()) for ats, token in registered}
    candidates: dict[tuple, dict[str, Any]] = {}
    for job in postings:
        ref = employer_board(job["link"], job.get("location", ""))
        if not ref or (ref[0], ref[1].casefold()) in registered or not job["company"] or job["company"].endswith(("...", "…")):
            continue
        found = candidates.setdefault((ref[0], ref[1].casefold()), {
            "board": {"ats": ref[0], "token": ref[1], "name": job["company"]}, "jobs": set(), "matches": 0,
        })
        found["jobs"].add(ref[2])
        found["matches"] += job.get("matching", True)

    def check_key(board: dict) -> tuple[str, str, str]:
        return "unlisted", board["ats"], board["token"]

    # Employers with the most matching ads come first. One that failed its check is left alone for a few days.
    chosen: list[dict[str, Any]] = []
    room = {"workday": NEW_WORKDAY_BOARDS}
    for found in sorted(candidates.values(), key=lambda found: -found["matches"]):
        ats = found["board"]["ats"]
        if room.get(ats, limit) and len(chosen) < limit and not (cache and cache.has(check_key(found["board"]))):
            chosen.append(found)
            room[ats] = room.get(ats, limit) - 1

    def verify(found: dict[str, Any]) -> tuple[dict, list[dict], bool] | None:
        board = found["board"]
        jobs, problem = read_board(board, cache, wanted)
        if any((requisition(job["id"]) if board["ats"] == "workday" else str(job["id"])) in found["jobs"] for job in jobs):
            return board, jobs, not problem
        if cache and not (problem and temporary(problem)):
            cache.add(check_key(board), {"unlisted": True})
        return None

    return [found for found in in_parallel(verify, chosen, workers=8) if found]


def detail_request(ats: str, token: str, job: dict, reference) -> tuple | None:
    """Resolve a provider and posting before screening a directory's summary."""
    if ats == "feed":
        if job.get("official_description"):
            return None
        if reference and reference[0] != "ashby":
            return reference
    elif ats == "workday" or (ats == "virgin" and job.get("needs_detail")):
        return ats, token, job["id"]
    elif (job.get("desc") or job.get("markup")) and not job.get("needs_detail"):
        return None
    elif ats in ("greenhouse", "lever", "smartrecruiters"):
        return ats, token, job["id"]
    url = detail_url(job["url"])
    if url:
        return "page", urllib.parse.urlsplit(url).hostname, url
    if ats == "ashby":
        return ats, token, job["id"]
    return None


def request_site(request: tuple | None) -> tuple[tuple[str, str], int]:
    """The site that a detail request goes to, and how many of them it should receive at once."""
    if not request:
        return ("", ""), 2
    ats, token, _ = request
    return (ats, token if ats in ("workday", "page") else ""), 1 if ats == "workday" else AT_ONCE


class ScanDetails:
    """Share a request between duplicate advertisements and stop asking a site that has had enough."""

    # How many ads to download when the search does not depend on them, and for how long after the last job list.
    EXTRA_ADS = 400
    EXTRA_SECONDS = 5

    def __init__(self, cache: DetailCache | None = None):
        self.lock = threading.Lock()
        self.requests: dict[tuple, cf.Future] = {}
        self.unavailable: dict[tuple[str, str], str] = {}
        self.cache = cache
        self.extra = 0
        self.deadline = math.inf

    def all_lists_read(self) -> None:
        """From now on, only the ads are holding up the results."""
        self.deadline = time.monotonic() + self.EXTRA_SECONDS

    def spare(self, request: tuple) -> bool:
        """Whether this scan can still download an ad that the search does not depend on."""
        with self.lock:
            if request in self.requests or (self.cache and self.cache.has(request)):
                return True
            if self.extra >= self.EXTRA_ADS or time.monotonic() > self.deadline:
                return False
            self.extra += 1
            return True

    def load(self, request: tuple) -> tuple[dict, str | None]:
        with self.lock:
            answer = self.requests.get(request)
            first = answer is None
            if first:
                answer = self.requests[request] = cf.Future()
        if first:
            try:
                answer.set_result(self._read(request))
            except Exception as exc:  # noqa: BLE001
                answer.set_exception(exc)  # Another copy of this ad may be waiting for the answer.
        return answer.result()

    def _read(self, request: tuple) -> tuple[dict, str | None]:
        if self.cache and (saved := self.cache.get(request)):
            return saved, None
        detail, error = self._download(request)
        if self.cache and detail.get("desc") and not detail.get("closed"):
            self.cache.add(request, detail)
        return detail, error

    def _download(self, request: tuple) -> tuple[dict, str | None]:
        ats, token, job_id = request
        site, _ = request_site(request)
        if site in self.unavailable:
            return {}, self.unavailable[site]
        error = None
        detail = {}
        try:
            if ats == "workday":
                detail = workday_detail(token, job_id)
            elif ats == "virgin":
                detail = {"desc": virgin_description(job_id)}
            elif ats == "page":
                detail = {"desc": fetch_page_description(job_id)}
            else:
                detail = {"desc": fetch_description({"ats": ats, "token": token}, job_id)}
            if not detail.get("desc") and not detail.get("closed"):
                error = "No full description returned"
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            error = f"Full description unavailable (HTTP {status})"
            if status == 429 or (status == 403 and ats == "page"):
                self.unavailable[site] = error
            if status == 410:
                detail = {"closed": True}
        except Exception as exc:
            # Provider format changes or outages must not discard other results.
            error = f"Full description unavailable ({type(exc).__name__})"
        return detail, error


def ad_details(key: str, ad: dict[str, Any]) -> dict[str, Any]:
    """What an ad says, whatever the search asked for."""
    facts = CompiledScanFilters(ScanFilters()).screen(ad, ad_text(ad))
    return {
        "key": key, "description": ad_text(ad), "pay": facts["pay"], "years": facts["years_required"],
        "level": facts["level"], "closes": ad.get("closes"),
    }


def fetch_saved_ad(key: str, link: str, title: str, location: str) -> dict[str, Any] | None:
    """Read the full ad of a job that was saved with a summary, the way a scan does."""
    parts = key.split(":", 2)
    if len(parts) != 3 or (parts[0] != "feed" and parts[0] not in FETCHERS):
        return None
    ats, token, job_id = parts
    job = {"id": job_id, "url": link, "title": title, "location": location, "ats": ats, "needs_detail": True}
    request = detail_request(ats, token, job, board_reference(link) if ats == "feed" else None)
    detail = ScanDetails().load(request)[0] if request else {}
    return ad_details(key, job | detail) if detail.get("desc") else None


def board_error(company: dict[str, Any], exc: Exception) -> str:
    if isinstance(exc, IncompleteResults):
        return f"{exc}. {board_error(company, exc.__cause__)}"
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code == 429 and company["ats"] == "workday":
            return "Workday rate limit (HTTP 429). Board check deferred until a later scan."
        return f"Board unavailable (HTTP {exc.response.status_code})"
    if isinstance(exc, httpx.TimeoutException):
        return "The site took too long to respond"
    if isinstance(exc, httpx.TransportError):
        return "The site could not be reached"
    if isinstance(exc, (DisallowedHostError, SiteBusy)) or type(exc) is ValueError:
        return str(exc)
    return f"The job list could not be read ({type(exc).__name__})"


def scan_job_boards(
    companies: list[dict[str, Any]],
    known_keys: set[str],
    workers: int = 32,
    mark_seen_only: bool = False,
    title_query: str = "",
    review_keys: set[str] | None = None,
    filters: ScanFilters | None = None,
    applications: list[dict[str, Any]] | None = None,
    saved_jobs: list[dict[str, Any]] | None = None,
    preferences: dict[str, str] | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    registered: set[tuple[str, str]] | None = None,
    cache: DetailCache | None = None,
) -> dict[str, Any]:
    """Read every board and review the matching jobs.

    A job is reviewed as soon as its board has been read. An ad from a directory first
    waits for the employer's own board, which knows whether the job is still open.
    Pass the registered boards to learn new ones and scan them straight away.
    """
    compiled = CompiledScanFilters(filters or ScanFilters(), title_query)
    boards = [c for c in companies if c.get("enabled", True)]
    applied = ApplicationIndex(applications or [])
    preferences = preferences or {}
    review_keys = review_keys or set()
    refresh_keys = {row["dedupe_key"] for row in saved_jobs or [] if row.get("refresh_detail")}
    details = ScanDetails(cache)
    wanted = compiled.matches_posting if compiled.narrow else None
    today = local_today_iso()

    counts = dict(postings=0, role=0, location=0, closed=0, seen=0, experience=0, unclear=0, pay=0, avoided=0,
                  duplicates=0, summary_only=0)
    live_boards: dict[str, set[str]] = {}
    official: dict[str, dict] = {}
    unread = {(c["ats"], c["token"]) for c in boards if c["ats"] != "feed"}
    held: dict[tuple[str, str], list[tuple]] = defaultdict(list)
    board_reports: dict[int, tuple[dict, int | None, str | None]] = {}
    candidates: list[tuple[tuple, dict[str, str]]] = []
    reviews: list[tuple[tuple, dict[str, Any], cf.Future]] = []
    discovered: list[dict[str, Any]] = []
    review_lock = threading.Lock()
    all_read = False
    reviewed = 0

    def report_reviews() -> None:
        if progress and all_read:
            progress("review", reviewed, len(reviews))

    def read(company: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
        if company["ats"] != "feed" and company["ats"] not in FETCHERS:
            return [], f"Unsupported ATS: {company['ats']}"
        postings, problem = read_board(company, cache, wanted)
        return postings, board_error(company, problem)[:240] if problem else None

    def evaluate(r: dict[str, Any]) -> tuple[str | dict, str | None]:
        error = None
        known = r["key"] in known_keys and not (r["key"] in review_keys and r["targeted"])
        needs_detail = r["needs_cities"] or not compiled.matches_posting(r)
        skip = "cache" if mark_seen_only else applied.match(r) or ("seen" if known else None)
        refresh = skip == "seen" and r["key"] in refresh_keys
        if skip and not needs_detail and not refresh:
            return skip, None
        if not skip and compiled.title_rules_out(r):
            return "experience", None
        request = r["detail_request"]
        needed = needs_detail or r["targeted"] or (compiled.reads_ads and not skip)
        if request and not needed and not details.spare(request):
            r["detail_loaded"] = False  # Later scans fill it in, and so does opening the job.
        elif request:
            detail, error = details.load(request)
            r["detail_loaded"] = bool(detail.get("desc"))
            if detail.get("closed") or (detail.get("closes") and detail["closes"] < today):
                return "closed", None
            if detail.get("location") and r["location"] == "Australia":
                r["location"] = name_places(detail["location"].split("; "))
            if detail.get("closes"):
                r["closes"] = detail["closes"]
            if r["detail_loaded"]:
                r.pop("markup", None)
                r["desc"] = detail["desc"]
        else:
            r["detail_loaded"] = bool(r.get("official_description") or (
                r["ats"] != "feed" and ad_text(r) and not r.get("needs_detail")
            ))
        if not compiled.matches_role(r):
            return "role", error
        if not compiled.matches_place(r["location"]):
            return "location", error
        if not skip and r["ats"] == "workday":
            skip = applied.match(r)  # The detail response can resolve a city.
        if skip:
            return skip, error
        return compiled.screen(r, ad_text(r)), error

    def review(r: dict[str, Any]) -> tuple[str | dict | None, str | None]:
        nonlocal reviewed
        try:
            return evaluate(r)
        except Exception as exc:  # noqa: BLE001
            # One unusual ad must not discard the results of the whole scan.
            return None, f"An ad could not be read ({type(exc).__name__})"
        finally:
            with review_lock:
                reviewed += 1
                report_reviews()

    def consider(order: tuple, company: dict[str, Any], job: dict[str, Any], ref: tuple | None) -> None:
        """Review a job if its title and place match the search."""
        feed = company["ats"] == "feed"
        if direct := ref and official.get(":".join(ref)):
            # Retain directory labels, but never let a shorter summary hide
            # an official experience requirement, closing date or salary.
            job = {**job, **{k: direct[k] for k in ("title", "desc", "markup", "closes", "comp", "posted", "location")
                             if direct.get(k)}, "official_description": bool(direct.get("desc") or direct.get("markup"))}
        name = job["company"] if feed else company["name"]
        preference = preferences.get(employer_key(name))
        if preference == "avoid":
            counts["avoided"] += 1
            return
        if job.get("closes") and job["closes"] < today:
            counts["closed"] += 1
            return
        if not compiled.matches_role(job):
            # The streams of a graduate program may only be listed in the full ad.
            if not (PROGRAM_TITLE.search(job["title"]) and detail_request(company["ats"], company["token"], job, ref)):
                counts["role"] += 1
                # The Australian directories are short, and an employer on them hires for many kinds of jobs.
                if feed and in_australia(job["location"]) and compiled.matches_place(job["location"]):
                    candidates.append((order, {"company": name, "link": job["url"], "location": job["location"], "matching": False}))
                return
        # A multi-site Workday ad only names its cities in the detail response.
        needs_cities = company["ats"] == "workday" and job["location"] == "Australia" and bool(compiled.locations)
        if not needs_cities and not compiled.matches_place(job["location"]):
            counts["location"] += 1
            return
        prefix = f"{company['ats']}:{company['token']}:"
        listed = live_boards.get(f"{ref[0]}:{ref[1]}:") if ref else None
        if listed is not None and ":".join(ref) not in listed:
            # The official snapshot controls whether this posting is still open.
            counts["closed"] += 1
            return
        if feed and listed is None:
            candidates.append((order, {"company": name, "link": job["url"], "location": job["location"], "matching": True}))
        request = detail_request(company["ats"], company["token"], job, ref)
        row = {
            **job,
            "detail_request": request,
            "needs_cities": needs_cities,
            "reference": ref,
            "key": prefix + str(job["id"]),
            "company_id": company["id"],
            "ats": company["ats"],
            "token": company["token"],
            "company": name,
            "targeted": preference == "favourite" or company.get("targeted"),
            "source": company["name"] if feed else ATS_LABELS.get(company["ats"], "Job board"),
            "sector": company.get("sector", ""),
        }
        site, limit = request_site(request)
        with review_lock:
            reviews.append((order, row, queue.submit(site, limit, review, row)))

    def receive(rank: tuple, company: dict[str, Any], postings: list[dict[str, Any]], complete: bool) -> None:
        """Take in the jobs on a board. Only a complete list can show that a job is gone."""
        feed = company["ats"] == "feed"
        board = (company["ats"], company["token"])
        prefix = f"{company['ats']}:{company['token']}:"
        counts["postings"] += len(postings)
        if complete:
            live_boards[prefix] = {prefix + str(job["id"]) for job in postings}
        if not feed:
            official.update((prefix + str(job["id"]), job) for job in postings)
        for number, job in enumerate(postings):
            step_aside()
            ref = board_reference(job["url"]) if feed else None
            entry = ((*rank, number), company, job, ref)
            if ref and ref[:2] in unread:
                held[ref[:2]].append(entry)
            else:
                consider(*entry)
        if not feed:
            unread.discard(board)
            for entry in held.pop(board, ()):
                consider(*entry)
            # The text of ads in other places would take up most of the memory, and nothing reads it after this.
            for job in postings:
                if job["location"] and not compiled.matches_place(job["location"]):
                    job.pop("desc", None)
                    job.pop("markup", None)

    with SiteQueue(24) as queue:
        with SiteQueue(workers) as listings:
            # Sources with many pages and sites with many lists take the longest, so they start first.
            slow_first = sorted(range(len(boards)), key=lambda i: boards[i]["ats"] not in ("feed", "workday", "pageup"))
            pending = {listings.submit(*board_site(boards[i]), read, boards[i]): i for i in slow_first}
            directories = sum(company["ats"] == "feed" for company in boards)
            learning: cf.Future | None = None
            if progress:
                progress("boards", 0, len(boards))
            for done, future in enumerate(cf.as_completed(pending), 1):
                position = pending[future]
                company = boards[position]
                postings, error = future.result()
                board_reports[position] = company, len(postings) if postings or not error else None, error
                # Results keep the order of the boards, with the employers' own ahead of the directories.
                complete = not error and (company["ats"] != "feed" or company["complete"])
                receive((2 if company["ats"] == "feed" else 0, position), company, postings, complete)
                directories -= company["ats"] == "feed"
                if registered is not None and candidates and not directories and learning is None:
                    # Every directory has been read. Check the employers behind their ads while the other boards load.
                    candidates.sort(key=lambda pair: pair[0])
                    learn = partial(verified_boards, [c for _, c in candidates], registered, cache=cache, wanted=wanted)
                    learning = listings.submit("learning", 1, learn)
                if progress:
                    progress("boards", done, len(boards))
            if learning and progress:
                progress("learning", 0, 0)
            for position, (board, postings, complete) in enumerate(learning.result() if learning else ()):
                if preferences.get(employer_key(board["name"])) != "avoid":
                    discovered.append(board | {"id": f"{board['ats']}:{board['token']}", "count": len(postings)})
                    receive((1, position), discovered[-1], postings, complete)
        details.all_lists_read()
        with review_lock:
            all_read = True
            report_reviews()

        reviews.sort(key=lambda entry: entry[0])
        outcomes = [(row, *future.result()) for _, row, future in reviews]

    sources = []
    company_stats = []
    errors: list[dict[str, str]] = []
    for _, (company, count, error) in sorted(board_reports.items(), key=lambda item: (item[1][0]["ats"] == "feed", item[0])):
        if company["ats"] == "feed":
            sources.append({"name": company["name"], "count": count, "complete": company["complete"] and not error})
        else:
            company_stats.append({"id": company["id"], "count": count, "error": error})
        if error:
            errors.append({"company": company["name"], "error": error})

    index = PostingIndex(saved_jobs or [])
    flagged: list[dict[str, Any]] = []
    refreshed = []
    applied_matches: list[dict[str, str]] = []
    matched_keys: list[str] = []
    new_count = 0
    merged: set[str] = set()
    reported: set[tuple[str, str]] = set()
    for r, result, error in outcomes:
        if error:
            request = r["detail_request"]
            origin = request[1] if request and request[0] == "page" else r["company"]
            if (origin, error) not in reported:
                reported.add((origin, error))
                errors.append({"company": origin, "error": error})
        if result is None or r["key"] in merged:
            continue
        merged.add(r["key"])
        if ref := r["reference"]:
            # The employer's board may have been learned after this ad was reviewed.
            listed = live_boards.get(f"{ref[0]}:{ref[1]}:")
            if listed is not None and ":".join(ref) not in listed:
                result = "closed"
        if isinstance(result, str) and result in ("role", "location", "closed"):
            counts[result] += 1
            continue
        if r.get("detail_loaded") and r["key"] in refresh_keys:
            # Backfill older summaries even if this scan's filters would exclude the ad.
            refreshed.append(ad_details(r["key"], r))
        matched_keys.append(r["key"])
        if result in ("posting", "employer_title_city"):
            applied_matches.append({
                "company": r["company"], "role": r["title"], "location": r["location"],
                "link": r["url"], "basis": result,
            })
            continue
        if r.get("detail_loaded") is False and result not in ("seen", "cache"):
            counts["summary_only"] += 1
        if r["key"] not in known_keys:
            new_count += 1
        if isinstance(result, str):
            if result != "cache":
                counts[result] += 1
            if result == "unclear":
                counts["experience"] += 1  # The unclear ones are part of the jobs left out over experience.
            continue
        verdict = result
        countries = {place.country for place in parse_job_locations(r["location"])}
        country = next(iter(countries)) if len(countries) == 1 else None
        item = {
            "company_id": r["company_id"],
            "dedupe_key": r["key"],
            "priority": verdict["priority"],
            "fit": None,
            "company": r["company"],
            "role": r["title"],
            "location": r["location"],
            "region": country or "",
            "track": verdict["track"],
            "level": verdict["level"],
            "why_fits": verdict["why_fits"],
            "watch_outs": verdict["watch_outs"],
            "pay": verdict["pay"],
            "posted_date": r.get("posted"),
            "closes_date": r.get("closes"),
            "found_date": today,
            "source": r["source"],
            "link": r["url"],
            "status": "Not started",
            "notes": "",
            "years_required": verdict["years_required"],
            "description": ad_text(r),
            "detail_loaded": r["detail_loaded"],
        }
        if index.duplicate(item):
            counts["duplicates"] += 1
            new_count -= int(r["key"] not in known_keys)
            continue
        index.add(item)
        flagged.append(item)

    return {
        "refreshed": refreshed,
        "exchange_rates": compiled.rates.snapshot,
        "sources": sources,
        "discovered": discovered,
        "live_boards": live_boards,
        "total_matched": len(matched_keys),
        "all_keys": matched_keys,
        "new_count": new_count,
        "counts": counts,
        "applied_matches": applied_matches,
        "flagged": flagged,
        "errors": errors,
        "company_stats": company_stats,
    }
