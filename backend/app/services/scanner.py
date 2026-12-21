from __future__ import annotations

import concurrent.futures as cf
import html
import re
import threading
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import httpx

from app.database import employer_key, local_today_iso
from app.job_locations import parse_job_locations, with_country
from app.schemas import ScanFilters
from app.services.board_http import DisallowedHostError, _check_destination, fetch_board, strip_html
from app.services.employer_boards import (
    fetch_amazon, fetch_atlassian, fetch_virgin, fetch_workday, virgin_description, workday_detail,
)
from app.services.discovery import board_reference
from app.services.exchange_rates import ScanRates
from app.services.job_details import detail_url, fetch_page_description
from app.services.occupations import expand_roles
from app.services.scan_search import (
    PROGRAM_TITLE,
    SENIOR_TITLE,
    annual_pay_ranges,
    matches_location,
    matching_experience,
    role_phrase,
    search_phrase,
    title_phrases,
)


RE_YEARS = re.compile(
    r"\b(\d{1,2})\s*\+?\s*(?:(?:[-–—]|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b[’']?s?", re.I,
)
RE_YEARS_AFTER = re.compile(
    r"^\+?\s*(of\s+)?([\w/&-]+\s+){0,3}?(experience|building|working|developing|designing|"
    r"shipping|writing|programming|coding|engineering|professional|industry|hands-on|"
    r"in\b|with\b|as\b|at\b)",
    re.I,
)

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
def fetch_greenhouse(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_board(f"https://boards-api.greenhouse.io/v1/boards/{seg(company['token'])}/jobs?content=true")
    out = []
    for j in data["jobs"]:
        out.append({
            "id": str(j["id"]),
            "title": (j.get("title") or "").strip(),
            "location": (j.get("location") or {}).get("name", "") or "",
            "url": j.get("absolute_url") or "",
            "closes": iso_date(j.get("close_date") or j.get("closes_at")),
            "posted": iso_date(j.get("first_published") or j.get("updated_at")),
            "team": " ".join(d.get("name") or "" for d in j.get("departments") or []),
            "comp": "",
            "desc": strip_html(html.unescape(j.get("content") or "")),
        })
    return out


def lever_description(job: dict) -> str:
    sections = [job.get("descriptionPlain") or strip_html(job.get("description"))]
    sections.extend(strip_html(section.get("content")) for section in job.get("lists") or [])
    sections.append(job.get("additionalPlain") or strip_html(job.get("additional")))
    return " ".join(filter(None, sections))


def fetch_lever(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_board(f"https://api.lever.co/v0/postings/{seg(company['token'])}?mode=json")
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
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        data = fetch_board(
            f"https://api.smartrecruiters.com/v1/companies/{seg(company['token'])}/postings?limit=100&offset={offset}"
        )
        for j in data["content"]:
            loc = j.get("location") or {}
            loc_str = ", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x)
            out.append({
                "id": str(j["id"]),
                "title": (j.get("name") or "").strip(),
                "location": loc_str,
                "url": f"https://jobs.smartrecruiters.com/{seg(company['token'])}/{j['id']}",
                "posted": iso_date(j.get("releasedDate")),
                "team": (j.get("department") or {}).get("label", "") or "",
                "experience_label": (j.get("experienceLevel") or {}).get("label", "") or "",
                "comp": "",
                "desc": None,
            })
        offset += len(data["content"])
        if offset >= data["totalFound"]:
            break
        if not data["content"] or offset > 20000:
            raise ValueError("Incomplete SmartRecruiters results")
    return out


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


FETCHERS = {
    "amazon": fetch_amazon,
    "atlassian": fetch_atlassian,
    "virgin": fetch_virgin,
    "workday": fetch_workday,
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
        path = f"/v1/boards/{seg(token)}/jobs/{seg(job_id)}"
        try:
            data = fetch_board("https://boards-api.greenhouse.io" + path)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                raise
            data = fetch_board("https://boards-api.eu.greenhouse.io" + path)
        return strip_html(html.unescape(data.get("content") or ""))
    if ats == "smartrecruiters":
        data = fetch_board(f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings/{seg(job_id)}")
        sections = (data.get("jobAd") or {}).get("sections") or {}
        return " ".join(strip_html((v or {}).get("text", "")) for v in sections.values()).strip()
    if ats == "lever":
        data = fetch_board(f"https://api.lever.co/v0/postings/{seg(token)}/{seg(job_id)}")
        return lever_description(data)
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
def years_required(desc: str | None) -> int | None:
    if not desc:
        return None
    best: int | None = None
    numbers = "zero one two three four five six seven eight nine ten".split()
    desc = re.sub(
        r"\b(" + "|".join(numbers) + r")\b(?=\s*\+?\s*years?)",
        lambda match: str(numbers.index(match.group().lower())), desc, flags=re.I,
    )
    for m in RE_YEARS.finditer(desc):
        tail = desc[m.end(): m.end() + 60]
        if re.match(r"^\s*ago\b", tail, re.I):
            continue
        before = desc[max(0, m.start() - 50):m.start()]
        if re.search(r"\b(?:last|past|within|over the|during the|more than a)\s*$", before, re.I):
            continue
        if re.search(r"(preferred|desirable|bonus|optional|nice to have|up to|at most|less than|maximum|no more than)[\s:,-]*$", before, re.I):
            continue
        if re.search(r"\b(preferred|optional|desirable|a plus|not required|nice to have|bonus)\b", re.split(r"[.;\n]", tail)[0], re.I):
            continue
        if re.search(r"\b(?:degree|university|study|education|business|school|college)\b", tail[:30], re.I) and "experience" not in tail[:30].lower():
            continue
        if not RE_YEARS_AFTER.match(tail) and not re.search(r"experience.{0,16}$", before, re.I):
            continue
        n = int(m.group(1))
        if 0 <= n <= 20:
            best = n if best is None else min(best, n)
    return best


class CompiledScanFilters:
    def __init__(self, filters: ScanFilters, title_query: str = ""):
        self.filters = filters
        self.rates = ScanRates()
        self.title_terms = title_query.casefold().split()
        self.role_phrases = {
            phrase for role in expand_roles(filters.roles, filters.include_related_titles) if search_phrase(role)
            for phrase in (role_phrase(role), f" {search_phrase(role)} ")
        }
        self.locations = [query for term in filters.location.split(";") if (query := term.strip())]

    def matches_role(self, job: dict[str, Any]) -> bool:
        title = job.get("title", "")
        if self.title_terms and not all(term in title.casefold() for term in self.title_terms):
            return False
        if not self.filters.roles:
            return True
        variants = title_phrases(title)
        if any(phrase in variant for variant in variants for phrase in self.role_phrases):
            return True
        # Rotational programs often list their individual streams only in the ad.
        if PROGRAM_TITLE.search(title):
            streams = role_phrase(f"{job.get('team') or ''} {job.get('desc') or ''}")
            return any(phrase in streams for phrase in self.role_phrases)
        return False

    def matches_place(self, location: str) -> bool:
        return not self.locations or any(matches_location(location, query) for query in self.locations)

    def matches_posting(self, job: dict[str, Any]) -> bool:
        return self.matches_role(job) and self.matches_place(job.get("location", ""))

    def assess_posting(self, item: dict[str, Any], desc: str) -> dict[str, Any] | None:
        outcome = self.screen(item, desc)
        return outcome if isinstance(outcome, dict) else None

    def screen(self, item: dict[str, Any], desc: str) -> dict[str, Any] | str:
        title = item["title"]
        sector = item.get("sector", "")
        yrs = years_required(desc.partition(" Preferred qualifications:")[0] if item.get("ats") == "amazon" else desc)
        senior = bool(SENIOR_TITLE.search(title))
        label = item.get("experience_label") or ""
        if (item.get("team") or "").casefold() in {"graduates", "graduate program", "new grads"}:
            label += " graduate"
        if not matching_experience(self.filters.experience, title, desc, yrs, senior,
                                   self.filters.include_unknown_experience, label):
            return "experience"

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

        early = matching_experience("entry_level", title, desc, yrs, senior, label=label)
        level = "Early-career" if early else "Open level"
        score = (2 if early else 0) + (1 if yrs is not None and yrs <= 1 else 0) - (1 if yrs == 2 else 0)
        priority = "A" if score >= 3 else "B" if score >= 2 else "C"
        why_parts = [
            "Early-career signals" if early else "Experienced title" if senior else "Open level",
            f"{sector} employer" if sector else "Tracked employer",
            "no minimum years stated" if yrs is None else f"asks {yrs}+ years",
        ]
        return {
            "priority": priority,
            "level": level,
            "why_fits": "; ".join(why_parts) + ".",
            "watch_outs": f"Asks {yrs}+ years' experience." if yrs else "",
            "years_required": yrs,
            "pay": pay or "Not stated",
            "track": infer_track(title, sector),
        }


def infer_track(title: str, sector: str = "") -> str:
    for track, pattern in (
        ("Nursing", r"nurs(?:e|es|ing)|rn"), ("Education", r"teach(?:er|ing)|educator"),
        ("Legal", r"law|lawyer|solicitor|legal|paralegal"), ("Marketing", r"marketing|brand|social media"),
        ("Engineering", r"(?:civil|structural|chemical|mechanical|electrical|environmental) engineer(?:ing)?"),
        ("Healthcare", r"pharmacist|physiotherapist|medical|midwife|psychologist"),
        ("Finance", r"accountant|accounting|finance|financial analyst"),
    ):
        if re.search(rf"\b(?:{pattern})\b", title, re.I):
            return track
    combined = f"{title} {sector}".lower()
    if any(k in combined for k in ("eval", "safety", "alignment")):
        return "AI Safety & Evals"
    if any(k in combined for k in ("quant", "trading", "trader")):
        return "Quant & Finance"
    if any(k in combined for k in ("defence", "defense", "clearance", "forward deployed")):
        return "Defence & Intel"
    if any(k in combined for k in ("machine learning", " ml ", "ai ", "llm", "deep learning", "research scientist", "applied scientist")):
        return "AI / ML"
    if any(k in combined for k in ("data scien", "data engineer", "analytics", "data analyst")):
        return "Data"
    if "product" in combined:
        return "Product"
    if "security" in combined:
        return "Security"
    return "Software" if "software" in combined or "developer" in combined else "Other"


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
        reference = board_reference(row["link"])
        if reference:
            return reference
        if row["link"]:
            return employer_key(row["company"]), ApplicationIndex.link(row["link"])
        return None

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


def verified_boards(postings, registered, limit=5):
    """Ensure the provider actually lists the referenced job before learning its board."""
    candidates = {}
    for job in postings:
        ref = board_reference(job["link"])
        if not ref or ref[:2] in registered or not job["company"] or job["company"].endswith(("...", "…")):
            continue
        candidates.setdefault(ref[:2], (job["company"], set()))[1].add(ref[2])

    def verify(pair):
        (ats, token), (company, ids) = pair
        try:
            jobs = FETCHERS[ats]({"ats": ats, "token": token, "name": company})
            if any(str(j["id"]) in ids for j in jobs):
                return {"ats": ats, "token": token, "name": company}
        except Exception:
            # The discovery result is still useful if validation is temporarily unavailable.
            pass
        return None

    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        return [board for board in pool.map(verify, list(candidates.items())[:limit]) if board]


def detail_request(ats: str, token: str, job: dict, reference) -> tuple | None:
    """Resolve a provider and posting before screening a directory's summary."""
    if ats == "feed":
        if job.get("official_description"):
            return None
        if reference and reference[0] != "ashby":
            return reference
    elif ats == "workday" or (ats == "virgin" and job.get("needs_detail")):
        return ats, token, job["id"]
    elif job.get("desc") and not job.get("needs_detail"):
        return None
    elif ats in ("greenhouse", "lever", "smartrecruiters"):
        return ats, token, job["id"]
    url = detail_url(job["url"])
    if url:
        return "page", urllib.parse.urlsplit(url).hostname, url
    if ats == "ashby":
        return ats, token, job["id"]
    return None


class ScanDetails:
    """Share a request between duplicate advertisements and respect per-site throttling."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = {}
        self.limits = {}
        self.unavailable = {}

    def load(self, request: tuple) -> tuple[dict, str | None]:
        ats, token, job_id = request
        site = (ats, token if ats in ("workday", "page") else "")
        with self.lock:
            pending = self.requests.get(request)
            if pending is None:
                self.requests[request] = cf.Future()
            if site not in self.limits:
                self.limits[site] = threading.Semaphore(1 if ats == "workday" else 3)
        if pending is not None:
            return pending.result()

        with self.limits[site]:
            error = self.unavailable.get(site)
            detail = {}
            if not error:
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
        self.requests[request].set_result((detail, error))
        return detail, error


def fetch_saved_description(key: str, link: str) -> str:
    """Use the scan's provider rules for a saved ad with incomplete text."""
    parts = key.split(":", 2)
    if len(parts) != 3 or (parts[0] != "feed" and parts[0] not in FETCHERS):
        return ""
    ats, token, job_id = parts
    job = {"id": job_id, "url": link, "needs_detail": True}
    request = detail_request(ats, token, job, board_reference(link) if ats == "feed" else None)
    if not request:
        return ""
    detail, _ = ScanDetails().load(request)
    return detail.get("desc") or ""


def scan_job_boards(
    companies: list[dict[str, Any]],
    known_keys: set[str],
    workers: int = 16,
    mark_seen_only: bool = False,
    title_query: str = "",
    review_keys: set[str] | None = None,
    filters: ScanFilters | None = None,
    applications: list[dict[str, Any]] | None = None,
    saved_jobs: list[dict[str, Any]] | None = None,
    preferences: dict[str, str] | None = None,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict[str, Any]:
    compiled = CompiledScanFilters(filters or ScanFilters(), title_query)
    enabled_companies = sorted((c for c in companies if c.get("enabled", True)), key=lambda c: c["ats"] == "feed")
    official = {}
    live_boards: dict[str, set[str]] = {}

    applied = ApplicationIndex(applications or [])
    index = PostingIndex(saved_jobs or [])
    preferences = preferences or {}
    sources = []
    candidates_to_verify = []
    applied_matches: list[dict[str, str]] = []
    counts = dict(postings=0, role=0, location=0, closed=0, seen=0, experience=0, pay=0, avoided=0, duplicates=0)
    today = local_today_iso()
    matched_results: list[dict[str, Any]] = []
    company_stats: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_company(company: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
        fetcher = company.get("fetch") or FETCHERS.get(company["ats"])
        if not fetcher:
            return company, [], f"Unsupported ATS: {company['ats']}"
        try:
            postings = fetcher() if company["ats"] == "feed" else fetcher(company)
            return company, postings, None
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429 and company["ats"] == "workday":
                return company, [], "Workday rate limit (HTTP 429). Board check deferred until a later scan."
            return company, [], f"Board unavailable (HTTP {exc.response.status_code})"
        except Exception as exc:  # noqa: BLE001
            return company, [], str(exc)

    def track(phase, task, total):
        # Count workers as they finish, but process results in the original order
        # so official boards still take precedence over directory feeds.
        if not progress:
            return task
        lock = threading.Lock()
        completed = 0
        progress(phase, completed, total)

        def counted(item):
            nonlocal completed
            result = task(item)
            with lock:
                completed += 1
                progress(phase, completed, total)
            return result

        return counted

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        fetch = track("boards", run_company, len(enabled_companies))
        for company, postings, err in ex.map(fetch, enabled_companies):
            feed = company["ats"] == "feed"
            if feed:
                sources.append({"name": company["name"], "count": None if err else len(postings),
                                "complete": company["complete"] and not err})
            else:
                company_stats.append({"id": company["id"], "count": None if err else len(postings),
                                      "error": err[:240] if err else None})
            if err:
                errors.append({"company": company["name"], "error": err[:240]})
                continue
            prefix = f"{company['ats']}:{company['token']}:"
            if not feed or company["complete"]:
                live_boards[prefix] = {prefix + str(job["id"]) for job in postings}
            if not feed:
                official.update((prefix + str(job["id"]), job) for job in postings)
            counts["postings"] += len(postings)
            for job in postings:
                name = job["company"] if feed else company["name"]
                ref = board_reference(job["url"]) if feed else None
                if ref:
                    direct = official.get(":".join(ref))
                    if direct:
                        # Retain directory labels, but never let a shorter summary hide
                        # an official experience requirement, closing date or salary.
                        job = {**job, **{k: direct[k] for k in ("title", "desc", "closes", "comp", "posted", "location")
                                        if direct.get(k)}, "official_description": bool(direct.get("desc"))}
                preference = preferences.get(employer_key(name))
                if preference == "avoid":
                    counts["avoided"] += 1
                    continue
                if job.get("closes") and job["closes"] < today:
                    counts["closed"] += 1
                    continue
                # A multi-site Workday ad only names its cities in the detail response.
                needs_cities = company["ats"] == "workday" and job["location"] == "Australia"
                request = detail_request(company["ats"], company["token"], job, ref)
                needs_streams = request and PROGRAM_TITLE.search(job["title"])
                if not needs_streams and not compiled.matches_role(job):
                    counts["role"] += 1
                    continue
                if not needs_cities and not compiled.matches_place(job["location"]):
                    counts["location"] += 1
                    continue
                key = prefix + str(job["id"])
                if ref:
                    board_prefix = f"{ref[0]}:{ref[1]}:"
                    if board_prefix in live_boards:
                        # The official snapshot controls whether this posting is still open.
                        if board_prefix + ref[2] not in live_boards[board_prefix]:
                            counts["closed"] += 1
                            continue
                    else:
                        candidates_to_verify.append({"company": name, "link": job["url"]})
                matched_results.append({
                    **job,
                    "detail_request": request,
                    "key": key,
                    "company_id": company["id"],
                    "ats": company["ats"],
                    "token": company["token"],
                    "company": name,
                    "targeted": preference == "favourite" or company.get("targeted"),
                    "source": company["name"] if feed else ATS_LABELS.get(company["ats"], "Job board"),
                    "sector": company.get("sector", ""),
                })

    review_keys = review_keys or set()
    flagged: list[dict[str, Any]] = []
    refresh_keys = {row["dedupe_key"] for row in saved_jobs or [] if row.get("refresh_detail")}
    refreshed = []
    matched_keys: list[str] = []
    new_count = 0

    details = ScanDetails()
    counts["summary_only"] = 0
    unrestricted = CompiledScanFilters(ScanFilters())

    def evaluate(r: dict[str, Any]) -> tuple[dict, str | dict, str | None]:
        error = None
        known = r["key"] in known_keys and not (r["key"] in review_keys and r["targeted"])
        needs_detail = not (compiled.matches_role(r) and compiled.matches_place(r["location"]))
        skip = "cache" if mark_seen_only else applied.match(r) or ("seen" if known else None)
        refresh = skip == "seen" and r["key"] in refresh_keys
        if skip and not needs_detail and not refresh:
            return r, skip, None
        request = r["detail_request"]
        if request:
            detail, error = details.load(request)
            r["detail_loaded"] = bool(detail.get("desc"))
            if detail.get("closed") or (detail.get("closes") and detail["closes"] < today):
                return r, "closed", None
            if detail.get("location") and r["location"] == "Australia":
                r["location"] = detail["location"] + "; Australia"
            if detail.get("closes"):
                r["closes"] = detail["closes"]
            if r["detail_loaded"]:
                r["desc"] = detail["desc"]
        else:
            r["detail_loaded"] = bool(r.get("official_description") or (
                r["ats"] != "feed" and r.get("desc") and not r.get("needs_detail")
            ))
        if not compiled.matches_role(r):
            return r, "role", error
        if not compiled.matches_place(r["location"]):
            return r, "location", error
        if not skip and r["ats"] == "workday":
            skip = applied.match(r)  # The detail response can resolve a city.
        if skip:
            return r, skip, error
        return r, compiled.screen(r, r.get("desc") or ""), error

    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        merged: set[str] = set()
        reported: set[tuple[str, str]] = set()
        review = track("review", evaluate, len(matched_results))
        for r, result, error in ex.map(review, matched_results):
            if error:
                provider, token, _ = r["detail_request"]
                origin = token if provider == "page" else r["company"]
                if (origin, error) not in reported:
                    reported.add((origin, error))
                    errors.append({"company": origin, "error": error})
            if r["key"] in merged:
                continue
            merged.add(r["key"])
            if isinstance(result, str) and result in ("role", "location", "closed"):
                counts[result] += 1
                continue
            if r.get("detail_loaded") and r["key"] in refresh_keys:
                # Backfill older summaries even if this scan's filters would exclude the ad.
                facts = unrestricted.screen(r, r["desc"])
                refreshed.append({
                    "key": r["key"], "description": r["desc"], "pay": facts["pay"],
                    "years": facts["years_required"], "level": facts["level"],
                    "closes": r.get("closes"),
                })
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
                continue
            verdict = result
            desc = r.get("desc") or ""
            locations = parse_job_locations(r["location"])
            countries = {place.country for place in locations}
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
                "description": desc,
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
        "candidates_to_verify": candidates_to_verify,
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
