from __future__ import annotations

import concurrent.futures as cf
import html
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import httpx

from app.database import local_today_iso
from app.job_locations import parse_job_locations, with_country
from app.schemas import RegionRule, SearchProfile

UA_HEADERS = {"User-Agent": "Mozilla/5.0 (personal job tracker)"}

RE_REMOTE_ANY = re.compile(
    r"^\W*(fully\s+)?(remote|anywhere|worldwide|global)\b"
    r"(\W+(global|worldwide|anywhere|international|first|friendly|ok))*\W*$",
    re.I,
)
RE_STUDENT = re.compile(
    r"\bintern\b|internship|co-?op\b|placement|summer|winter|vacation|"
    r"phd\b|ph\.d|postdoc|undergraduate",
    re.I,
)
RE_STUDENT_DESC = re.compile(
    r"penultimate year|pre-?final year|(first|second)[- ]year (undergraduate|university|uni) students?|"
    r"(graduat(e|es|ing|ion)( date)?|complete (your|their) degree)( is)? (between|in|by|from|after) [^.]{0,30}"
    r"\b20(2[89]|3\d)\b",
    re.I,
)
RE_PHD_REQ = re.compile(
    r"currently (studying for|pursuing|enrolled in) a ph\.?d|ph\.?d\.? (is |degree is )?(required|essential|mandatory)|"
    r"must (have|hold) a ph\.?d|postdoctoral researchers?|recently completed (a|your) ph\.?d",
    re.I,
)
RE_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:[-–to]+\s*\d{1,2}\s*\+?\s*)?years?", re.I)
RE_YEARS_AFTER = re.compile(
    r"^\+?\s*(of\s+)?([\w/&-]+\s+){0,3}?(experience|building|working|developing|designing|"
    r"shipping|writing|programming|coding|engineering|professional|industry|hands-on|"
    r"in\b|with\b|as\b|at\b)",
    re.I,
)

REGEX_HINT = re.compile(r"\\b|\\s|\\d|\\w|\(\?|[|\[\]^$]")


def compile_keywords(keywords: list[str]) -> re.Pattern[str] | None:
    parts: list[str] = []
    for raw in keywords:
        term = raw.strip()
        if not term:
            continue
        if REGEX_HINT.search(term):
            try:
                re.compile(term, re.I)
                parts.append(f"(?:{term})")
                continue
            except re.error:
                pass
        parts.append(re.escape(term))
    if not parts:
        return None
    return re.compile("|".join(parts), re.I)


def compile_employer_exclusions(employers: list[str]) -> re.Pattern[str] | None:
    cleaned = [e.strip() for e in employers if e and e.strip()]
    if not cleaned:
        return None
    return re.compile(r"\b(?:" + "|".join(re.escape(n) for n in cleaned) + r")\b", re.I)


def iso_date(ts: Any) -> str | None:
    if ts in (None, ""):
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    s = str(ts).strip()
    if len(s) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    return None


def strip_html(s: str | None) -> str:
    text = html.unescape(s or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def key_for_link(link: str) -> str:
    cleaned = (link or "").strip()
    m = re.search(r"seek\.com\.au/job/(\d+)", cleaned)
    if m:
        return f"seek:{m.group(1)}"
    u = urllib.parse.urlsplit(cleaned)
    return "url:" + u.netloc.lower() + u.path.rstrip("/")


# The only hosts the scanner may contact, including after a redirect.
ALLOWED_ATS_HOSTS = {
    "boards-api.greenhouse.io",
    "boards-api.eu.greenhouse.io",
    "api.lever.co",
    "api.eu.lever.co",
    "api.ashbyhq.com",
    "api.smartrecruiters.com",
}


class DisallowedHostError(Exception):
    """Raised before any request that would leave the job board APIs or drop HTTPS."""


def _check_destination(request: httpx.Request) -> None:
    personio = re.fullmatch(r"[a-z0-9-]+\.jobs\.personio\.de", request.url.host)
    if request.url.scheme != "https" or not (personio or request.url.host in ALLOWED_ATS_HOSTS):
        raise DisallowedHostError(f"Refusing to contact {request.url.scheme}://{request.url.host}")


def seg(value: Any) -> str:
    """Escapes a board token or job ID so it stays one path segment and cannot add a path or query."""
    return urllib.parse.quote(str(value), safe="")


def fetch_board(url: str, timeout: float = 35.0, *, xml: bool = False) -> Any:
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(
                headers=UA_HEADERS,
                timeout=timeout,
                follow_redirects=True,
                max_redirects=3,
                event_hooks={"request": [_check_destination]},
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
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


# ------------------------------------------------------------------ ATS Fetchers
def fetch_greenhouse(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_board(f"https://boards-api.greenhouse.io/v1/boards/{seg(company['token'])}/jobs")
    out = []
    for j in data["jobs"]:
        out.append({
            "id": str(j["id"]),
            "title": (j.get("title") or "").strip(),
            "location": (j.get("location") or {}).get("name", "") or "",
            "url": j.get("absolute_url") or "",
            "closes": iso_date(j.get("close_date") or j.get("closes_at")),
            "posted": iso_date(j.get("first_published") or j.get("updated_at")),
            "team": "",
            "comp": "",
            "desc": None,
        })
    return out


def fetch_lever(company: dict[str, Any]) -> list[dict[str, Any]]:
    data = fetch_board(f"https://api.lever.co/v0/postings/{seg(company['token'])}?mode=json")
    out = []
    for j in data:
        cat = j.get("categories") or {}
        primary = cat.get("location") or ""
        others = [loc for loc in cat.get("allLocations") or [] if loc and loc != primary]
        locations = [with_country(primary, j.get("country")), *others]
        desc = (j.get("descriptionPlain") or "") + " " + " ".join(
            strip_html(x.get("content", "")) for x in (j.get("lists") or [])
        )
        out.append({
            "id": str(j["id"]),
            "title": (j.get("text") or "").strip(),
            "location": "; ".join(filter(None, locations)),
            "url": j.get("hostedUrl") or "",
            "posted": iso_date(j.get("createdAt")),
            "team": cat.get("team") or "",
            "comp": "",
            "desc": desc.strip(),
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
            "desc": j.get("descriptionPlain") or "",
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
    "personio": fetch_personio,
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
}

ATS_LABELS = {
    "personio": "Personio",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "smartrecruiters": "SmartRecruiters",
}


def fetch_description(company: dict[str, Any], job_id: str) -> str:
    ats = company["ats"]
    token = company["token"]
    try:
        if ats == "greenhouse":
            for host in ("boards-api.greenhouse.io", "boards-api.eu.greenhouse.io"):
                try:
                    data = fetch_board(f"https://{host}/v1/boards/{seg(token)}/jobs/{seg(job_id)}")
                    return strip_html(data.get("content", ""))
                except Exception:  # noqa: BLE001
                    continue
            return ""
        if ats == "smartrecruiters":
            data = fetch_board(f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings/{seg(job_id)}")
            secs = (data.get("jobAd") or {}).get("sections") or {}
            return " ".join(strip_html((v or {}).get("text", "")) for v in secs.values()).strip()
        if ats == "lever":
            data = fetch_board(f"https://api.lever.co/v0/postings/{seg(token)}/{seg(job_id)}")
            return (
                (data.get("descriptionPlain") or "")
                + " "
                + " ".join(strip_html(x.get("content", "")) for x in (data.get("lists") or []))
                + " "
                + (data.get("additionalPlain") or "")
            ).strip()
        if ats == "ashby":
            data = fetch_board(f"https://api.ashbyhq.com/posting-api/job-board/{seg(token)}")
            for j in data["jobs"]:
                if str(j.get("id")) == str(job_id):
                    return j.get("descriptionPlain") or ""
            return ""
    except Exception:  # noqa: BLE001
        return ""
    return ""


def test_company_board(company: dict[str, Any]) -> dict[str, Any]:
    fetcher = FETCHERS.get(company["ats"])
    if not fetcher:
        raise ValueError(f"Unsupported ATS: {company['ats']}")
    jobs = fetcher(company)
    sample = [{"title": j["title"], "location": j["location"], "posted": j["posted"]} for j in jobs[:8]]
    return {"total_jobs": len(jobs), "sample": sample}


# ------------------------------------------------------------------ Rules Engine
def looks_like_internship(title: str, desc: str) -> bool:
    if re.search(r"\bintern(ship)?s?\b|co-?op\b", title, re.I):
        return True
    head = (desc or "")[:700]
    return bool(re.search(r"\bas an intern\b|this internship\b|summer (20\d\d )?program", head, re.I))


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


class CompiledProfile:
    def __init__(self, profile: SearchProfile, title_query: str = ""):
        self.title_terms = title_query.casefold().split()
        self.profile = profile
        self.region_matchers: list[tuple[RegionRule, re.Pattern[str] | None]] = [
            (r, compile_keywords(r.patterns) if not r.remote_global else None)
            for r in profile.regions
        ]
        self.re_include = compile_keywords(profile.role_include_keywords)
        self.re_exclude = compile_keywords(profile.role_exclude_keywords)
        self.re_senior = compile_keywords(profile.senior_keywords)
        self.re_early_strong = compile_keywords(profile.early_strong_keywords)
        self.re_early_weak = compile_keywords(profile.early_weak_keywords)
        self.re_excluded_employers = compile_employer_exclusions(profile.excluded_employers)
        self.top_sectors = {s.strip().lower() for s in profile.top_sectors if s.strip()}

    def match_region(self, location: str) -> RegionRule | None:
        loc = (location or "").strip()
        if not loc:
            return None
        for rule, pattern in self.region_matchers:
            if rule.remote_global:
                continue
            if pattern and pattern.search(loc):
                return rule
        for rule, _ in self.region_matchers:
            if rule.remote_global and RE_REMOTE_ANY.match(loc):
                return rule
        return None

    def is_excluded_employer(self, company_name: str) -> bool:
        if not self.re_excluded_employers:
            return False
        return bool(self.re_excluded_employers.search(company_name or ""))

    def classify_job(self, job: dict[str, Any]) -> dict[str, Any] | None:
        title = job.get("title", "")
        region_rule = self.match_region(job.get("location", ""))
        if not region_rule:
            if self.profile.restrict_locations and self.region_matchers:
                return None
            region_rule = RegionRule(id="other", name="", short_label="", max_years_open=2)
        if self.title_terms:
            if not all(term in title.casefold() for term in self.title_terms):
                return None
        else:
            if self.re_include and not self.re_include.search(title):
                return None
            if self.re_exclude and self.re_exclude.search(title):
                return None
        if self.profile.exclude_internships:
            if RE_STUDENT.search(title) and not re.search(r"(?<!under)graduate|new grad", title, re.I):
                return None

        senior = bool(self.re_senior and self.re_senior.search(title))
        strong = bool(self.re_early_strong and self.re_early_strong.search(title))
        weak = bool(self.re_early_weak and self.re_early_weak.search(title))

        if self.profile.exclude_senior_titles and senior and not strong:
            return None

        level = "Early-career" if (strong or weak) else "Open level"
        return {"region_rule": region_rule, "level": level}

    def assess_posting(self, item: dict[str, Any], desc: str) -> dict[str, Any] | None:
        title = item["title"]
        sector = item.get("sector", "")
        region_rule: RegionRule = item["region_rule"]

        if self.is_excluded_employer(item["company"]):
            return None
        if self.profile.exclude_internships and looks_like_internship(title, desc):
            return None
        if self.profile.exclude_phd_required and RE_PHD_REQ.search(desc or ""):
            return None
        if self.profile.exclude_later_grad_programs and RE_STUDENT_DESC.search(desc or ""):
            return None

        yrs = years_required(desc)
        early = item["level"] == "Early-career"

        limit = region_rule.max_years_early if early else region_rule.max_years_open
        if yrs is not None and yrs > limit:
            return None

        is_top_sector = sector.strip().lower() in self.top_sectors
        score = (
            (2 if early else 0)
            + (1 if is_top_sector else 0)
            + region_rule.priority_boost
            + (1 if yrs is not None and yrs <= 1 else 0)
            - (1 if yrs == 2 else 0)
        )
        priority = "A" if score >= 3 else "B" if score >= 2 else "C"

        why_parts = [
            "Early-career title" if early else "No seniority specified in title",
            f"{sector} employer" if sector else "Tracked employer",
            "no minimum years stated" if yrs is None else f"asks {yrs}+ years",
        ]
        watch_parts: list[str] = []
        if yrs:
            watch_parts.append(f"Asks {yrs}+ years' experience.")
        if region_rule.watch_note:
            watch_parts.append(region_rule.watch_note)

        track = infer_track(title, sector)
        return {
            "priority": priority,
            "why_fits": "; ".join(why_parts) + ".",
            "watch_outs": " ".join(watch_parts),
            "years_required": yrs,
            "track": track,
        }


def infer_track(title: str, sector: str = "") -> str:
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


def scan_job_boards(
    companies: list[dict[str, Any]],
    profile: SearchProfile,
    known_keys: set[str],
    workers: int = 16,
    mark_seen_only: bool = False,
    title_query: str = "",
    review_keys: set[str] | None = None,
) -> dict[str, Any]:
    compiled = CompiledProfile(profile, title_query)
    enabled_companies = [
        c for c in companies
        if c.get("enabled", True) and not compiled.is_excluded_employer(c["name"])
    ]
    live_boards: dict[str, set[str]] = {}
    by_id = {c["id"]: c for c in enabled_companies}

    matched_results: list[dict[str, Any]] = []
    company_stats: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_company(company: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
        fetcher = FETCHERS.get(company["ats"])
        if not fetcher:
            return company, [], f"Unsupported ATS: {company['ats']}"
        try:
            postings = fetcher(company)
            return company, postings, None
        except Exception as exc:  # noqa: BLE001
            return company, [], repr(exc)

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for company, postings, err in ex.map(run_company, enabled_companies):
            if err:
                errors.append({"company": company["name"], "error": err[:240]})
                company_stats.append({"id": company["id"], "count": None, "error": err[:240]})
                continue
            company_stats.append({"id": company["id"], "count": len(postings), "error": None})
            prefix = f"{company['ats']}:{company['token']}:"
            live_boards[prefix] = {prefix + str(job["id"]) for job in postings}
            for job in postings:
                cls = compiled.classify_job(job)
                if not cls:
                    continue
                matched_results.append({
                    "key": f"{company['ats']}:{company['token']}:{job['id']}",
                    "company_id": company["id"],
                    "ats": company["ats"],
                    "token": company["token"],
                    "job_id": job["id"],
                    "company": company["name"],
                    "sector": company.get("sector", ""),
                    "title": job["title"],
                    "location": job["location"],
                    "region_rule": cls["region_rule"],
                    "level": cls["level"],
                    "url": job["url"],
                    "posted": job["posted"],
                    "closes": job.get("closes"),
                    "team": job.get("team", ""),
                    "comp": job.get("comp", ""),
                    "desc": job.get("desc"),
                })

    new_postings = [r for r in matched_results if r["key"] not in known_keys]
    review_keys = review_keys or set()
    favourite_finds = [
        r for r in matched_results
        if r["key"] in review_keys and r["key"] in known_keys and by_id[r["company_id"]].get("targeted")
    ]
    candidates = [*new_postings, *favourite_finds]
    flagged: list[dict[str, Any]] = []

    if not mark_seen_only and candidates:
        def evaluate(r: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
            desc = r.get("desc") or fetch_description(by_id[r["company_id"]], r["job_id"])
            verdict = compiled.assess_posting(r, desc)
            return r, desc or "", verdict

        with cf.ThreadPoolExecutor(max_workers=12) as ex:
            evaluated = list(ex.map(evaluate, candidates))

        merged: set[str] = set()
        today = local_today_iso()
        for r, desc, verdict in evaluated:
            if not verdict:
                continue
            if r["key"] in merged:
                continue
            merged.add(r["key"])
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
                "level": r["level"],
                "why_fits": verdict["why_fits"],
                "watch_outs": verdict["watch_outs"],
                "pay": r.get("comp") or "Not stated",
                "posted_date": r.get("posted"),
                "closes_date": r["closes"],
                "found_date": today,
                "source": ATS_LABELS.get(r["ats"], "Job board"),
                "link": r["url"],
                "status": "Not started",
                "notes": "",
                "years_required": verdict["years_required"],
                "description": desc[:6000],
            }
            flagged.append(item)

    return {
        "live_boards": live_boards,
        "total_matched": len(matched_results),
        "all_keys": [r["key"] for r in matched_results],
        "new_count": len(new_postings),
        "flagged": flagged,
        "errors": errors,
        "company_stats": company_stats,
    }
