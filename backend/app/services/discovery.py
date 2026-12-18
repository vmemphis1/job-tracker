"""Discovery sources can contain many employers. Never treat search pages as a complete employer board."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from functools import partial
from urllib.parse import urlsplit

from app.job_locations import parse_job_locations
from app.schemas import ScanFilters
from app.services.australian_boards import (
    PAGEUP, SUCCESSFACTORS, directory_locations, field, pageup, smart_jobs, successfactors,
)
from app.services.board_http import board_client, fetch_board, strip_html
from app.services.occupations import expand_roles

GITHUB = "https://raw.githubusercontent.com"
MARKETS = {
    "Australia": ("au", "AUD"), "New Zealand": ("nz", "NZD"), "United States": ("us", "USD"),
    "United Kingdom": ("gb", "GBP"), "Canada": ("ca", "CAD"), "India": ("in", "INR"),
    "Germany": ("de", "EUR"), "France": ("fr", "EUR"), "Netherlands": ("nl", "EUR"),
}


def public_link(link: str) -> bool:
    try:
        url = urlsplit(link)
        return url.scheme == "https" and bool(url.hostname) and url.username is None and "\\" not in link
    except (ValueError, TypeError):
        return False


def simplify() -> list[dict]:
    rows = fetch_board(GITHUB + "/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json")
    jobs = []
    for row in rows:
        if not row.get("active") or not row.get("is_visible") or not public_link(row.get("url", "")):
            continue
        date = row.get("date_posted")
        jobs.append({
            "id": row["id"], "company": row["company_name"], "title": row["title"],
            "url": row["url"], "location": "; ".join(row.get("locations") or []),
            "posted": datetime.fromtimestamp(date, timezone.utc).date().isoformat() if date else None,
            "team": row.get("category"), "desc": "", "experience_label": "New Grad",
        })
    if not jobs:
        raise ValueError("No active Simplify listings returned")
    return jobs


def workopia() -> list[dict]:
    page = fetch_board(GITHUB + "/workopia/Australia-Graduate-Jobs/main/README.md", text=True)
    jobs = []
    for section in re.split(r"^### ", page, flags=re.M):
        heading = section.partition("\n")[0].lower()
        label = ("Graduate" if heading.startswith("graduate") else "Entry level" if "entry-level" in heading
                 else "Internship" if heading.startswith("internship") else "")
        employer = ""
        for row in re.findall(r"<tr><td>(.*?)</td></tr>", section, re.S):
            cells = row.split("</td><td>")
            if len(cells) != 7:
                continue
            company = strip_html(cells[0])
            if company != "↳":
                employer = company
            job_id = field(r'https://workopia.io/jobs/([a-z0-9-]+)', cells[5])
            if job_id and employer:
                jobs.append({
                    "id": job_id, "company": employer, "title": strip_html(cells[1]).replace("🆕", "").strip(),
                    "url": f"https://workopia.io/jobs/{job_id}", "location": directory_locations(strip_html(cells[2])),
                    "desc": strip_html(cells[4]), "posted": None, "experience_label": label,
                })
    if not jobs:
        raise ValueError("No Australian graduate directory entries returned")
    return jobs


def searchtern() -> list[dict]:
    page = fetch_board(GITHUB + "/KSaifStack/SearchTern-Listings/main/countries/AU.md", text=True)
    jobs = []
    for row in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) < 4:
            continue
        link = field(r'href="([^"]+)"', cells[3])
        company = field(r"<strong>(.*?)</strong>", cells[0]) or strip_html(cells[0]).lstrip("↳🔥 ")
        if not public_link(link) or not company:
            continue
        jobs.append({
            "id": hashlib.sha256(link.encode()).hexdigest()[:32], "company": company,
            "title": strip_html(cells[1]), "url": link, "location": directory_locations(strip_html(cells[2])),
            "posted": None, "desc": "",
        })
    if not jobs:
        raise ValueError("No SearchTern entries returned")
    return jobs


def adzuna(market: str, currency: str, keywords: list[str], credentials: tuple[str, str]) -> list[dict]:
    jobs = {}
    with board_client() as client:
        # Credentials are query parameters. Never follow a redirect or expose a request URL in errors.
        for term in keywords or [""]:
            params = {"app_id": credentials[0], "app_key": credentials[1], "results_per_page": 50,
                      "sort_by": "date", "what": term}
            try:
                response = client.get(f"https://api.adzuna.com/v1/api/jobs/{market}/search/1",
                                      params=params, follow_redirects=False)
                response.raise_for_status()
                rows = response.json()["results"]
            except Exception:
                raise ValueError("Adzuna search unavailable. Check your credentials and request quota.") from None
            for row in rows:
                link = re.sub(r"^http://", "https://", row.get("redirect_url") or "")
                if not public_link(link) or not row.get("id") or not row.get("title"):
                    continue
                area = row.get("location") or {}
                country = next(name for name, pair in MARKETS.items() if pair[0] == market)
                location = area.get("display_name") or ""
                if country not in location:
                    location = f"{location}, {country}" if location else country
                values = [str(int(row[k])) for k in ("salary_min", "salary_max")
                          if isinstance(row.get(k), (float, int)) and 0 < row[k] < 1_000_000_000]
                pay = ""
                if str(row.get("salary_is_predicted")) in ("0", "False") and values:
                    pay = currency + " " + "–".join(values)
                jobs[row["id"]] = {
                    "id": row["id"], "company": (row.get("company") or {}).get("display_name") or "Undisclosed",
                    "title": strip_html(row["title"]), "url": link, "location": location,
                    "desc": strip_html(row.get("description")), "comp": pay,
                    "posted": (row.get("created") or "")[:10] or None,
                }
    return list(jobs.values())


def search_keywords(filters: ScanFilters) -> list[str]:
    # Limited result pages can be dominated by senior vacancies. Ask for
    # early-career variants explicitly as well as the original role names.
    levels = {"graduate": ["graduate"], "entry_level": ["graduate", "entry level"]}.get(filters.experience, [])
    targeted = [f"{level} {role}" for role in filters.roles for level in levels]
    expanded = expand_roles(filters.roles, filters.include_related_titles)
    terms = [*filters.roles, *levels, *targeted, *expanded]
    budget = max(10, len(filters.roles) + len(levels)) + min(12, len(targeted))
    return list(dict.fromkeys(term.casefold() for term in terms))[:budget]


def sources(filters: ScanFilters, credentials: tuple[str, str] | None) -> list[dict]:
    countries = set()
    for term in filters.location.split(";"):
        countries.update({place.country for place in parse_job_locations(term.strip())} or {None})
    keywords = search_keywords(filters)
    boards = []

    def add(token, name, fetch, complete=False):
        boards.append(dict(id="feed:" + token, ats="feed", token=token, name=name, fetch=fetch, complete=complete))

    add("simplify", "Simplify New Grad", simplify)
    if not countries or None in countries or "Australia" in countries:
        for token, (_, name) in PAGEUP.items():
            add(token, name + " · PageUp", partial(pageup, token), True)
        for token, (_, _, name) in SUCCESSFACTORS.items():
            add(token, name + " · SuccessFactors", partial(successfactors, token), True)
        add("qld", "Queensland Smart Jobs", partial(smart_jobs, keywords))
        add("searchtern", "SearchTern Australia", searchtern)
        add("workopia", "Workopia Australia", workopia)
    if credentials:
        for country in sorted((countries - {None}) | ({"Australia"} if None in countries else set())):
            if country in MARKETS:
                market, currency = MARKETS[country]
                add("adzuna-" + market, "Adzuna", partial(adzuna, market, currency, keywords, credentials))
    return boards


# Only learn board identifiers from recognised public job links. Never request
# an arbitrary URL supplied by an aggregator.
PLATFORMS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse", "job-boards.anz.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.ashbyhq.com": "ashby", "jobs.smartrecruiters.com": "smartrecruiters",
}


def board_reference(link: str) -> tuple[str, str, str] | None:
    if not public_link(link):
        return None
    parsed = urlsplit(link)
    ats = PLATFORMS.get(parsed.hostname)
    parts = parsed.path.strip("/").split("/")
    if not ats or len(parts) < 2 or not re.fullmatch(r"[\w.-]{2,80}", parts[0]) or parts[0].startswith("."):
        return None
    if ats == "greenhouse":
        if len(parts) < 3 or parts[1] != "jobs":
            return None
        job_id = parts[2]
    else:
        job_id = parts[1]
    if ats == "smartrecruiters":
        job_id = job_id.split("-")[0]
    if not re.fullmatch(r"[a-zA-Z0-9-]+", job_id):
        return None
    return ats, parts[0], job_id
