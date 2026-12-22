"""Discovery sources can contain many employers. Never treat search pages as a complete employer board."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from functools import partial
from urllib.parse import parse_qs, unquote, urlsplit

from app.job_locations import Place, country_name, describe, reach, read_places, state_name
from app.schemas import ScanFilters
from app.services.australian_boards import (
    PAGEUP, SUCCESSFACTORS, directory_locations, field, pageup, pageup_board, smart_jobs, successfactors,
)
from app.services.board_http import board_client, fetch_board, search_in_rounds, strip_html, unpack
from app.services.employer_boards import workday_board
from app.services.occupations import expand_roles

GITHUB = "https://raw.githubusercontent.com"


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


# The countries that Adzuna covers and the currency of the pay in its ads.
MARKETS = {
    "AU": ("au", "AUD"), "NZ": ("nz", "NZD"), "US": ("us", "USD"), "GB": ("gb", "GBP"), "CA": ("ca", "CAD"),
    "IN": ("in", "INR"), "SG": ("sg", "SGD"), "DE": ("de", "EUR"), "FR": ("fr", "EUR"), "NL": ("nl", "EUR"),
    "AT": ("at", "EUR"), "BE": ("be", "EUR"), "ES": ("es", "EUR"), "IT": ("it", "EUR"),
}
# Adzuna answers 25 requests a minute and 50 ads to a request.
ADZUNA_REQUESTS = 20
ADZUNA_ADS = 50


def adzuna_area(place: Place) -> dict[str, str | int]:
    """Describe a searched place the way Adzuna does. An empty description means the whole country."""
    if place.city and place.towns:
        name = describe(place).removesuffix(f", {country_name(place.country)}")
        return {"where": name, "distance": reach(place.towns[0])}
    if state := state_name(place.country, place.state):
        return {"location0": "US" if place.country == "US" else country_name(place.country), "location1": state}
    return {}


def adzuna_job(row: dict, country: str, currency: str) -> dict | None:
    link = re.sub(r"^http://", "https://", row.get("redirect_url") or "")
    if not public_link(link) or not row.get("id") or not row.get("title"):
        return None
    location = row.get("location") or {}
    area = location.get("area") or []
    # The area runs from the country to the suburb. The state tells towns with the same name apart.
    name = ", ".join([area[-1], *area[1:-1][:1]]) if len(area) > 1 else location.get("display_name") or ""
    if country not in name:
        name = f"{name}, {country}" if name else country
    values = [str(int(row[k])) for k in ("salary_min", "salary_max")
              if isinstance(row.get(k), (float, int)) and 0 < row[k] < 1_000_000_000]
    advertised = str(row.get("salary_is_predicted")) in ("0", "False") and values
    return {
        "id": row["id"], "company": (row.get("company") or {}).get("display_name") or "Undisclosed",
        "title": strip_html(row["title"]), "url": link, "location": name,
        "desc": strip_html(row.get("description")), "comp": f"{currency} {'–'.join(dict.fromkeys(values))}" if advertised else "",
        "posted": (row.get("created") or "")[:10] or None,
    }


def adzuna(
    market: str, currency: str, keywords: list[str], credentials: tuple[str, str],
    areas: list[dict[str, str | int]] | None = None, requests: int = ADZUNA_REQUESTS,
) -> list[dict]:
    country = country_name(next(code for code, pair in MARKETS.items() if pair[0] == market))
    with board_client() as client:
        # Credentials are query parameters. Never follow a redirect or expose a request URL in errors.
        def search(query: tuple[str, dict, int]) -> tuple[list[dict], list[tuple[str, dict, int]]]:
            term, narrowed, page = query
            params = {"app_id": credentials[0], "app_key": credentials[1], "results_per_page": ADZUNA_ADS,
                      "sort_by": "date", "what": term, **narrowed}
            try:
                response = client.get(f"https://api.adzuna.com/v1/api/jobs/{market}/search/{page}",
                                      params=params, follow_redirects=False)
                response.raise_for_status()
                found = unpack(response.content)
                jobs = [job for row in found["results"] if (job := adzuna_job(row, country, currency))]
            except Exception:
                raise ValueError("Adzuna search unavailable. Check your credentials and request quota.") from None
            if page * ADZUNA_ADS >= (found.get("count") or 0):
                return jobs, []
            if term and "title_only" not in narrowed:
                # Too many ads mention these words somewhere. Read on through the ones that have them in the title.
                return jobs, [(term, {**narrowed, "title_only": term}, 1)]
            return jobs, [(term, narrowed, page + 1)]

        def collect(places: list[dict[str, str | int]], limit: int) -> list[dict]:
            return search_in_rounds(search, [(term, area, 1) for term in keywords or [""] for area in places], limit)

        jobs = collect(areas or [{}], requests)
        if not jobs and areas and {} not in areas:
            # Adzuna may know the place by another name. The scan compares the places in these ads itself.
            jobs = collect([{}], 5)
        return jobs


def search_keywords(filters: ScanFilters) -> list[str]:
    # Limited result pages can be dominated by senior vacancies. Ask for
    # early-career variants explicitly as well as the original role names.
    levels = {"graduate": ["graduate"], "entry_level": ["graduate", "entry level"]}.get(filters.experience, [])
    targeted = [f"{level} {role}" for role in filters.roles for level in levels]
    expanded = expand_roles(filters.roles, filters.include_related_titles)
    terms = [*filters.roles, *targeted[:12], *levels, *targeted[12:], *expanded]
    budget = max(10, len(filters.roles) + len(levels)) + min(12, len(targeted))
    return list(dict.fromkeys(term.casefold() for term in terms))[:budget]


def sources(filters: ScanFilters, credentials: tuple[str, str] | None) -> list[dict]:
    # A search without a country, such as Remote, uses the Australian sources.
    places = [place for term in filters.location.split(";") for place in read_places(term.strip()) or [Place()]]
    countries = {place.country for place in places}
    boards = []

    def add(token, name, fetch, complete=False, **details):
        boards.append(dict(id="feed:" + token, ats="feed", token=token, name=name, fetch=fetch, complete=complete, **details))

    add("simplify", "Simplify New Grad", simplify)
    if countries & {None, "AU"}:
        for token, (_, name, _) in PAGEUP.items():
            add(token, name + " · PageUp", partial(pageup, token), True)
        for token, (_, _, name) in SUCCESSFACTORS.items():
            add(token, name + " · SuccessFactors", partial(successfactors, token), True)
        add("qld", "Queensland Smart Jobs", partial(smart_jobs, filters.location), kept_as="qld " + filters.location)
        add("searchtern", "SearchTern Australia", searchtern)
        add("workopia", "Workopia Australia", workopia)
    if credentials:
        keywords = search_keywords(filters)
        areas: dict[str, list[dict]] = {}
        for place in places:
            if (country := place.country or "AU") in MARKETS:
                # Adzuna has no search for remote work, so it only adds the country.
                areas.setdefault(country, []).extend([] if place.remote and not place.city else [adzuna_area(place)])
        for country, wanted in sorted(areas.items()):
            market, currency = MARKETS[country]
            # A search of the whole country already covers its cities.
            wanted = [{}] if {} in wanted else list({str(area): area for area in wanted}.values())
            add("adzuna-" + market, "Adzuna", partial(
                adzuna, market, currency, keywords, credentials, wanted, max(5, ADZUNA_REQUESTS // len(areas)),
            ))
    return boards


# Only learn board identifiers from recognised public job links. Never request
# an arbitrary URL supplied by an aggregator.
PLATFORMS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse", "job-boards.anz.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever", "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters", "careers.smartrecruiters.com": "smartrecruiters",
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


def board_from_link(link: str) -> tuple[str, str] | None:
    """The job board behind a link to a careers page or to a single ad."""
    link = re.sub(r"(?i)^(?:https?://)?", "https://", link.strip())
    if not public_link(link):
        return None
    if token := workday_board(link):
        return "workday", token
    if token := pageup_board(link):
        return "pageup", token
    url = urlsplit(link)
    if personio := re.fullmatch(r"([a-z0-9-]+)\.jobs\.personio\.(?:de|com)", url.hostname):
        return "personio", personio[1]
    name = unquote(url.path.strip("/").split("/")[0])
    if name == "embed":  # A Greenhouse board inside the employer's own website
        name = parse_qs(url.query).get("for", [""])[0]
    ats = PLATFORMS.get(url.hostname)
    return (ats, name) if ats and re.fullmatch(r"\w[\w. -]{1,79}", name) else None
