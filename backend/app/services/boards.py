"""Connectors for public job board APIs (Greenhouse, Lever, Ashby, SmartRecruiters).

Every fetcher returns postings in one normalised shape. The module also recognises careers links
("https://jobs.lever.co/acme", "https://boards.greenhouse.io/acme/jobs/123", ...) and can look a company
up by name across all supported boards.
"""

from __future__ import annotations

import concurrent.futures as cf
import re
import time
import urllib.parse
from typing import Any, Callable

import httpx

from app.services.text import format_lever_salary, html_to_text, plain_text_block, to_utc_iso

ATS_TYPES = ("greenhouse", "lever", "ashby", "smartrecruiters")
ATS_LABELS = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "smartrecruiters": "SmartRecruiters"}

# The only hosts the app may contact, including after a redirect.
ALLOWED_HOSTS = {
    "boards-api.greenhouse.io",
    "boards-api.eu.greenhouse.io",
    "api.lever.co",
    "api.eu.lever.co",
    "api.ashbyhq.com",
    "api.smartrecruiters.com",
}

UA_HEADERS = {"User-Agent": "Mozilla/5.0 (personal job tracker)", "Accept": "application/json"}


class DisallowedHostError(Exception):
    """Raised before any request that would leave the job board APIs or drop HTTPS."""


class BoardNotFound(Exception):
    """The board token does not exist on that provider."""


class LookupFailed(Exception):
    """The board could not be checked right now (network error, rate limit, outage)."""


def describe_error(exc: BaseException) -> str:
    if isinstance(exc, BoardNotFound):
        return "Board not found. The company may have moved to a different job board."
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code == 429:
            return "The board is rate limiting requests. It will be retried next time."
        return f"The board returned HTTP {exc.response.status_code}."
    if isinstance(exc, httpx.TimeoutException):
        return "The board took too long to respond."
    if isinstance(exc, httpx.TransportError):
        return "Could not reach the board (network error)."
    return f"{type(exc).__name__}: {exc}"[:240]


def _check_destination(request: httpx.Request) -> None:
    if request.url.scheme != "https" or request.url.host not in ALLOWED_HOSTS:
        raise DisallowedHostError(f"Refusing to contact {request.url.scheme}://{request.url.host}")


def seg(value: Any) -> str:
    """Escapes a board token or job ID so it stays one path segment and cannot add a path or query."""
    return urllib.parse.quote(str(value), safe="")


def fetch_json(url: str, timeout: float = 40.0, retries: int = 3) -> Any:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with httpx.Client(
                headers=UA_HEADERS,
                timeout=timeout,
                follow_redirects=True,
                max_redirects=3,
                event_hooks={"request": [_check_destination]},
            ) as client:
                resp = client.get(url)
                if resp.status_code == 404:
                    raise BoardNotFound(url)
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500 and exc.response.status_code != 429:
                raise
            last_err = exc
        except (DisallowedHostError, BoardNotFound):
            raise
        except Exception as exc:  # noqa: BLE001 - network errors are retried
            last_err = exc
        if attempt < retries - 1:
            time.sleep(1.0 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _with_fallback(urls: list[str], **kwargs: Any) -> Any:
    """Tries each URL in turn (e.g. US then EU data centre) until one exists."""
    for i, url in enumerate(urls):
        try:
            return fetch_json(url, **kwargs)
        except BoardNotFound:
            if i == len(urls) - 1:
                raise
    raise BoardNotFound(urls[-1])


def _posting(**kw: Any) -> dict[str, Any]:
    base = {
        "ext_id": "",
        "title": "",
        "location": "",
        "department": "",
        "url": "",
        "posted_at": None,
        "description": None,
        "workplace": "",
        "employment_type": "",
        "seniority_hint": "",
        "salary": "",
    }
    base.update(kw)
    base["title"] = re.sub(r"\s+", " ", base["title"] or "").strip()
    base["location"] = clean_location(base["location"])
    base["department"] = re.sub(r"^\d+\s+", "", (base["department"] or "").strip())
    return base


def clean_location(raw: str | None) -> str:
    """"London, , UNITED KINGDOM, United Kingdom" -> "London, United Kingdom"."""
    segments = []
    for segment in re.sub(r"\s+", " ", raw or "").split(";"):
        parts: list[str] = []
        for part in segment.split(","):
            part = part.strip()
            if part and part.upper() not in ("N/A", "NA", "TBD") and part.lower() not in (p.lower() for p in parts):
                parts.append(part)
        if parts:
            segments.append(", ".join(parts))
    return "; ".join(dict.fromkeys(segments))


# ------------------------------------------------------------------ Greenhouse


def _gh_urls(token: str, path: str) -> list[str]:
    return [f"https://{host}/v1/boards/{seg(token)}{path}" for host in ("boards-api.greenhouse.io", "boards-api.eu.greenhouse.io")]


def _gh_posting(j: dict[str, Any]) -> dict[str, Any]:
    depts = j.get("departments") or []
    return _posting(
        ext_id=str(j["id"]),
        title=j.get("title") or "",
        location=(j.get("location") or {}).get("name", "") or "",
        department=depts[0].get("name", "") if depts else "",
        url=j.get("absolute_url") or "",
        posted_at=to_utc_iso(j.get("first_published") or j.get("updated_at")),
        description=html_to_text(j.get("content")) if j.get("content") else None,
    )


def fetch_greenhouse(token: str) -> list[dict[str, Any]]:
    data = _with_fallback(_gh_urls(token, "/jobs?content=true"), timeout=90.0)
    return [_gh_posting(j) for j in data.get("jobs", [])]


# ------------------------------------------------------------------ Lever


def _lever_urls(token: str, path: str = "") -> list[str]:
    return [f"https://{host}/v0/postings/{seg(token)}{path}" for host in ("api.lever.co", "api.eu.lever.co")]


def _lever_posting(j: dict[str, Any]) -> dict[str, Any]:
    cat = j.get("categories") or {}
    locs = cat.get("allLocations") or [cat.get("location", "")]
    location = "; ".join(x for x in locs if x)
    parts = [j.get("description") or ""]
    for lst in j.get("lists") or []:
        parts.append(f"<h3>{lst.get('text', '')}</h3><ul>{lst.get('content', '')}</ul>")
    parts.append(j.get("additional") or "")
    return _posting(
        ext_id=str(j["id"]),
        title=j.get("text") or "",
        location=location,
        department=cat.get("team") or cat.get("department") or "",
        url=j.get("hostedUrl") or "",
        posted_at=to_utc_iso(j.get("createdAt")),
        description=html_to_text("".join(parts)),
        workplace=j.get("workplaceType") or "",
        employment_type=cat.get("commitment") or "",
        salary=format_lever_salary(j.get("salaryRange")),
    )


def fetch_lever(token: str) -> list[dict[str, Any]]:
    data = _with_fallback([u + "?mode=json" for u in _lever_urls(token)], timeout=90.0)
    return [_lever_posting(j) for j in data]


# ------------------------------------------------------------------ Ashby


def _ashby_posting(j: dict[str, Any]) -> dict[str, Any]:
    locs = [j.get("location", "")] + [x.get("location", "") for x in (j.get("secondaryLocations") or [])]
    location = "; ".join(dict.fromkeys(x for x in locs if x))
    country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry", "")
    if country and country.lower() not in location.lower():
        location = f"{location}, {country}" if location else country
    comp = j.get("compensation") or {}
    workplace = j.get("workplaceType") or ("Remote" if j.get("isRemote") and not j.get("workplaceType") else "")
    desc_html = j.get("descriptionHtml")
    return _posting(
        ext_id=str(j["id"]),
        title=j.get("title") or "",
        location=location,
        department=j.get("department") or j.get("team") or "",
        url=j.get("jobUrl") or "",
        posted_at=to_utc_iso(j.get("publishedAt")),
        description=html_to_text(desc_html) if desc_html else plain_text_block(j.get("descriptionPlain")),
        workplace=workplace,
        employment_type=j.get("employmentType") or "",
        salary=comp.get("scrapeableCompensationSalarySummary") or comp.get("compensationTierSummary") or "",
    )


def fetch_ashby(token: str) -> list[dict[str, Any]]:
    data = fetch_json(
        f"https://api.ashbyhq.com/posting-api/job-board/{seg(token)}?includeCompensation=true", timeout=90.0
    )
    return [_ashby_posting(j) for j in data.get("jobs", []) if j.get("isListed") is not False]


# ------------------------------------------------------------------ SmartRecruiters


def _sr_posting(token: str, j: dict[str, Any]) -> dict[str, Any]:
    loc = j.get("location") or {}
    location = loc.get("fullLocation") or ", ".join(
        x for x in [loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()] if x
    )
    workplace = "remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else ""
    return _posting(
        ext_id=str(j["id"]),
        title=j.get("name") or "",
        location=location,
        department=(j.get("department") or {}).get("label", "") or "",
        url=f"https://jobs.smartrecruiters.com/{seg(token)}/{seg(j['id'])}",
        posted_at=to_utc_iso(j.get("releasedDate")),
        description=None,  # Fetched on demand when the posting is opened.
        workplace=workplace,
        employment_type=(j.get("typeOfEmployment") or {}).get("label", "") or "",
        seniority_hint=(j.get("experienceLevel") or {}).get("id", "") or "",
    )


def fetch_smartrecruiters(token: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        data = fetch_json(
            f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings?limit=100&offset={offset}"
        )
        out.extend(_sr_posting(token, j) for j in data.get("content", []))
        offset += 100
        if offset >= data.get("totalFound", 0) or offset >= 5000:
            break
    return out


FETCHERS: dict[str, Callable[[str], list[dict[str, Any]]]] = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
}


def fetch_board(ats: str, token: str) -> list[dict[str, Any]]:
    fetcher = FETCHERS.get(ats)
    if not fetcher:
        raise ValueError(f"Unsupported job board: {ats}")
    return fetcher(token)


def fetch_description(ats: str, token: str, ext_id: str) -> str:
    """Fetches one posting's description when the board list did not include it."""
    try:
        if ats == "smartrecruiters":
            data = fetch_json(f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings/{seg(ext_id)}")
            sections = (data.get("jobAd") or {}).get("sections") or {}
            parts = []
            for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
                sec = sections.get(key) or {}
                if sec.get("text"):
                    parts.append(f"<h3>{sec.get('title') or ''}</h3>{sec['text']}")
            return html_to_text("".join(parts))
        if ats == "greenhouse":
            data = _with_fallback(_gh_urls(token, f"/jobs/{seg(ext_id)}"))
            return html_to_text(data.get("content", ""))
        if ats == "lever":
            data = _with_fallback(_lever_urls(token, f"/{seg(ext_id)}"))
            return _lever_posting(data)["description"] or ""
        if ats == "ashby":
            for p in fetch_ashby(token):
                if p["ext_id"] == ext_id:
                    return p["description"] or ""
    except Exception:  # noqa: BLE001 - a missing description is not fatal
        return ""
    return ""


def fetch_single_posting(ats: str, token: str, ext_id: str) -> dict[str, Any] | None:
    """Fetches one posting (with description) from its board, e.g. when a job link is pasted."""
    try:
        if ats == "greenhouse":
            return _gh_posting(_with_fallback(_gh_urls(token, f"/jobs/{seg(ext_id)}")))
        if ats == "lever":
            return _lever_posting(_with_fallback(_lever_urls(token, f"/{seg(ext_id)}")))
        if ats == "ashby":
            return next((p for p in fetch_ashby(token) if p["ext_id"] == ext_id), None)
        if ats == "smartrecruiters":
            data = fetch_json(f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings/{seg(ext_id)}")
            p = _sr_posting(token, data)
            p["description"] = fetch_description(ats, token, ext_id)
            return p
    except (BoardNotFound, httpx.HTTPStatusError):
        return None
    return None


# ------------------------------------------------------------------ Link detection

_BOARD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("greenhouse", re.compile(r"^(?:job-)?boards(?:\.eu)?\.greenhouse\.io$")),
    ("greenhouse", re.compile(r"^boards-api(?:\.eu)?\.greenhouse\.io$")),
    ("lever", re.compile(r"^jobs(?:\.eu)?\.lever\.co$")),
    ("lever", re.compile(r"^api(?:\.eu)?\.lever\.co$")),
    ("ashby", re.compile(r"^jobs\.ashbyhq\.com$")),
    ("ashby", re.compile(r"^api\.ashbyhq\.com$")),
    ("smartrecruiters", re.compile(r"^(?:jobs|careers)\.smartrecruiters\.com$")),
    ("smartrecruiters", re.compile(r"^api\.smartrecruiters\.com$")),
]

_API_PREFIXES = {
    "boards-api": ("v1", "boards"),
    "api.lever": ("v0", "postings"),
    "api.ashbyhq": ("posting-api", "job-board"),
    "api.smartrecruiters": ("v1", "companies"),
}


def parse_board_link(text: str) -> dict[str, str] | None:
    """Recognises a job board link. Returns {"ats", "token", "job_id"?} or None.

    Also accepts the shorthand "greenhouse:acme".
    """
    raw = (text or "").strip()
    short = re.match(r"^(greenhouse|lever|ashby|smartrecruiters)\s*[:/]\s*([\w.-]+)$", raw, re.I)
    if short:
        return {"ats": short.group(1).lower(), "token": short.group(2), "job_id": ""}
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    try:
        url = urllib.parse.urlsplit(raw)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    parts = [urllib.parse.unquote(p) for p in url.path.split("/") if p]
    query = urllib.parse.parse_qs(url.query)

    for ats, pattern in _BOARD_PATTERNS:
        if not pattern.match(host):
            continue
        # Embedded Greenhouse boards: boards.greenhouse.io/embed/job_board?for=acme&token=123
        if ats == "greenhouse" and parts[:1] == ["embed"]:
            token = (query.get("for") or [""])[0]
            job_id = (query.get("token") or [""])[0]
            return {"ats": ats, "token": token, "job_id": job_id} if token else None
        for prefix, skip in _API_PREFIXES.items():
            if host.startswith(prefix) and tuple(parts[:2]) == skip:
                parts = parts[2:]
        if not parts:
            return None
        token = parts[0]
        job_id = ""
        if ats == "greenhouse" and len(parts) >= 3 and parts[1] == "jobs":
            job_id = parts[2]
        elif ats in ("lever", "ashby") and len(parts) >= 2 and parts[1] not in ("apply", "application"):
            job_id = parts[1]
        elif ats == "smartrecruiters" and len(parts) >= 2:
            job_id = parts[1].split("-")[0] if parts[1].split("-")[0].isdigit() else ""
            if host.startswith("api.") and len(parts) >= 3 and parts[1] == "postings":
                job_id = parts[2]
        return {"ats": ats, "token": token, "job_id": job_id}
    # Company career pages that embed Greenhouse often link with ?gh_jid=..., but the board token is not in the URL.
    return None


def board_display_url(ats: str, token: str) -> str:
    return {
        "greenhouse": f"https://job-boards.greenhouse.io/{seg(token)}",
        "lever": f"https://jobs.lever.co/{seg(token)}",
        "ashby": f"https://jobs.ashbyhq.com/{seg(token)}",
        "smartrecruiters": f"https://careers.smartrecruiters.com/{seg(token)}",
    }.get(ats, "")


def board_name(ats: str, token: str) -> str:
    """The company's display name, from the board when it publishes one."""
    if ats == "greenhouse":
        try:
            data = _with_fallback(_gh_urls(token, ""), retries=1, timeout=15.0)
            if data.get("name"):
                return str(data["name"]).strip()
        except Exception:  # noqa: BLE001
            pass
    if ats == "smartrecruiters":
        try:
            data = fetch_json(
                f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings?limit=1", retries=1, timeout=15.0
            )
            content = data.get("content") or []
            if content and (content[0].get("company") or {}).get("name"):
                return str(content[0]["company"]["name"]).strip()
        except Exception:  # noqa: BLE001
            pass
    words = re.split(r"[-_.\s]+", token)
    return " ".join(w[:1].upper() + w[1:] for w in words if w) or token


def probe_board(ats: str, token: str, retries: int = 1) -> dict[str, Any] | None:
    """Checks whether a board exists, cheaply. Returns {"ats", "token", "name", "job_count", "sample"}, or None
    if the board does not exist. Other failures (network, rate limits) raise."""
    try:
        if ats == "greenhouse":
            jobs = _with_fallback(_gh_urls(token, "/jobs"), retries=retries, timeout=30.0).get("jobs", [])
            count, sample = len(jobs), [j.get("title", "") for j in jobs[:5]]
        elif ats == "lever":
            jobs = _with_fallback([u + "?mode=json" for u in _lever_urls(token)], retries=retries, timeout=60.0)
            count, sample = len(jobs), [j.get("text", "") for j in jobs[:5]]
        elif ats == "ashby":
            data = fetch_json(f"https://api.ashbyhq.com/posting-api/job-board/{seg(token)}", retries=retries, timeout=60.0)
            jobs = [j for j in data.get("jobs", []) if j.get("isListed") is not False]
            count, sample = len(jobs), [j.get("title", "") for j in jobs[:5]]
        elif ats == "smartrecruiters":
            data = fetch_json(
                f"https://api.smartrecruiters.com/v1/companies/{seg(token)}/postings?limit=5", retries=retries, timeout=30.0
            )
            count = int(data.get("totalFound") or 0)
            if count == 0:
                return None  # SmartRecruiters answers every token, so an empty board means "not found".
            sample = [j.get("name", "") for j in data.get("content", [])]
        else:
            return None
    except BoardNotFound:
        return None
    return {
        "ats": ats,
        "token": token,
        "name": board_name(ats, token),
        "job_count": count,
        "url": board_display_url(ats, token),
        "sample": [s.strip() for s in sample if s],
    }


def candidate_tokens(name: str) -> list[str]:
    """Plausible board tokens for a company name, e.g. "Acme Labs" -> acmelabs, acme-labs, acme."""
    base = re.sub(r"[^\w\s-]", "", name.lower()).strip()
    words = [w for w in re.split(r"[\s_-]+", base) if w]
    if not words:
        return []
    out = ["".join(words), "-".join(words)]
    stripped = [w for w in words if w not in ("inc", "ltd", "llc", "limited", "co", "corp", "the", "group", "pty")]
    if stripped and stripped != words:
        out += ["".join(stripped), "-".join(stripped)]
    if len(words) > 1:
        out.append(words[0])
    return list(dict.fromkeys(out))


def lookup_boards(query: str) -> list[dict[str, Any]]:
    """Finds job boards from a link or a company name."""
    parsed = parse_board_link(query)
    if parsed:
        try:
            found = probe_board(parsed["ats"], parsed["token"], retries=3)
        except Exception as exc:  # noqa: BLE001
            raise LookupFailed(f"Couldn't check that {ATS_LABELS[parsed['ats']]} board right now. {describe_error(exc)}") from exc
        return [found] if found else []
    name_query = query.strip()
    if re.match(r"^https?://", query.strip(), re.I) or "." in query.strip().split(" ")[0]:
        # A careers page on the company's own site: guess from its domain name.
        host = urllib.parse.urlsplit(query if "://" in query else "https://" + query).hostname or ""
        labels = [x for x in host.split(".") if x not in ("www", "careers", "jobs", "com", "co", "io", "ai", "org", "net", "au", "uk")]
        query = labels[0] if labels else query
    tokens = candidate_tokens(query)[:4]
    jobs = [(ats, tok) for tok in tokens for ats in ATS_TYPES]
    results: list[dict[str, Any]] = []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(lambda a: _safe_probe(*a), jobs):
            if res:
                results.append(res)
    seen: set[tuple[str, str]] = set()
    unique = []
    for r in sorted(results, key=lambda r: -r["job_count"]):
        if r["ats"] in ("lever", "ashby") and r["token"].lower() in (name_query.lower().replace(" ", ""), name_query.lower().replace(" ", "-")):
            r["name"] = name_query  # these boards don't publish a display name; the user's spelling beats "Openai"
        key = (r["ats"], r["token"].lower())
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


def _safe_probe(ats: str, token: str) -> dict[str, Any] | None:
    try:
        return probe_board(ats, token)
    except Exception:  # noqa: BLE001
        return None
