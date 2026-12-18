"""Scoped searches and public employer directories. Links are resolved on fixed hosts."""
from __future__ import annotations

import html
import re
from datetime import datetime
from urllib.parse import urlencode

from app.job_locations import REGION_NAMES, geography, parse_job_locations, place_key, with_country
from app.services.board_http import fetch_board, strip_html


def field(pattern: str, block: str) -> str:
    match = re.search(pattern, block, re.S | re.I)
    return strip_html(match[1]) if match else ""


def au_locations(text: str) -> str:
    places = []
    for place in re.split(r",\s*|\s+or\s+|\s*\|\s*", text):
        place = re.sub(r"^(?:Aus - )|(?: region| campus| CBD| Metro \w+)$", "", place.strip(), flags=re.I)
        place = re.sub(r"^Brisbane - .*$", "Brisbane", place)
        if place and place not in ("Various", "To be negotiated"):
            places.append(with_country(place, "AU"))
    return "; ".join(dict.fromkeys(places)) or "Australia"


AU_REGIONS = "|".join([*REGION_NAMES["AU"], *REGION_NAMES["AU"].values()])


def directory_locations(text: str) -> str:
    """Australian directories can list overseas offices and address text alongside cities."""
    cities = geography()[3]
    locations = []
    for raw in text.split("|"):
        place = re.sub(r"\s+\+\d+$", "", raw.strip())
        place = re.sub(r"^(?:\d+ locations? |AU-|Australia-)", "", place, flags=re.I)
        place = re.sub(r"[- ]+Australia$", "", place, flags=re.I)
        place = re.sub(rf"^(?:{AU_REGIONS})-", "", place, flags=re.I)
        place = re.sub(rf"[- ](?:{AU_REGIONS}|campus|cbd(?: area)?|metropolitan|inner city)$", "", place, flags=re.I)
        place = re.sub(r"\s+(?:- |\d|International House\b).*", "", place, flags=re.I)
        if not place or place.casefold() in {"unknown", "islandwide", "pipeline", "cbd"}:
            continue
        candidates = cities.get(place_key(place), [])
        if any(c["countrycode"] == "AU" for c in candidates) or place.casefold() == "remote":
            place = with_country(place, "AU")
        elif not parse_job_locations(place) and "australia" in raw.lower():
            place = with_country(place, "AU")
        locations.append(place)
    return "; ".join(dict.fromkeys(locations))


def qld_page(page: str) -> list[dict]:
    jobs = []
    for block in re.split(r"<h3\b[^>]*>", page, flags=re.I):
        if 'class="result-title"' not in block:
            continue
        path = field(r'<a href="([^"]+)"', block)
        counter = field(r'in_jnCounter=(\d+)', path)
        if counter:
            path = f"/jobtools/jncustomsearch.viewFullSingle?in_organid=14904&in_jnCounter={counter}"
        elif not re.fullmatch(r"/jobs/[\w.-]+", path):
            raise ValueError("Unrecognised Smart Jobs posting link")
        low, high = (field(rf"sal{i}\s*=\s*'(\d+)'", block) for i in (1, 2))
        comp = f"AUD {low}–{high}" if low and high and int(low) >= 10000 else ""
        jobs.append({
            "id": counter or path.split("/")[-1], "url": "https://smartjobs.qld.gov.au" + path,
            "title": field(r'result-title"><strong>(.*?)</strong>', block),
            "company": field(r'</strong>,?\s*(.*?)</span>', block) or "Queensland Government",
            "location": au_locations(field(r'class="locality">(.*?)</strong>', block)),
            "desc": field(r'class="search-description">(.*?)</div>', block),
            "closes": field(r'date-closes" datetime="([\d-]+)', block) or None,
            "comp": comp, "posted": None,
        })
    if not jobs and "No jobs match" not in page:
        raise ValueError("Unrecognised Smart Jobs results")
    return jobs


def smart_jobs(keywords: list[str]) -> list[dict]:
    jobs = {}
    # Search terms separately. The portal returns 20 ads per page. Give each
    # term a first page before spending the remaining budget on deeper matches.
    pending = [(term, 0) for term in keywords or [""]]
    for _ in range(max(12, len(pending))):
        if not pending:
            break
        term, offset = pending.pop(0)
        params = {"in_organid": 14904, "in_skills": term}
        if offset:
            params.update(in_pg=offset, in_nav="next_set")
        url = "https://smartjobs.qld.gov.au/jobtools/jncustomsearch.searchResults?" + urlencode(params)
        page = fetch_board(url, text=True)
        results = qld_page(page)
        jobs.update((job["id"], job) for job in results)
        if f"in_pg.value={offset + 20};" in page and results:
            pending.append((term, offset + 20))
    return list(jobs.values())


PAGEUP = {
    "sahealth": ("532/caw", "SA Health"),
    "tasgov": ("759/cw", "Tasmanian Government"),
    "monash": ("513/cw", "Monash University"),
    "cpb": ("434/caw", "CPB Contractors"),
}


def pageup_page(page: str, token: str) -> list[dict]:
    board, employer = PAGEUP[token]
    parts = re.split(r'<a class="job-link" href="(/[\w/-]+)">', page)
    if len(parts) == 1:
        raise ValueError("No PageUp job cards returned")
    jobs = []
    for path, block in zip(parts[1::2], parts[2::2]):
        match = re.match(rf"/{board}/en/job/(\d+)/", path)
        if not match:
            raise ValueError("Unexpected PageUp job link")
        place = field(r'class="location">(.*?)</span>', block)
        company = employer
        comp = ""
        if token == "tasgov":
            def cell(label):
                return field(rf"{label}:</h3>\s*<div[^>]*>(.*?)</div>", block)
            company = cell("Agency") or employer
            place = cell("Location") or "Tasmania"
            desc = cell("Job description")
            comp = cell("Salary")
        else:
            desc = field(r'<tr class="summary">\s*<td[^>]*>(.*?)</td>', block) or field(r"<p>(.*?)</p>", block)
        location = au_locations(place)
        if token == "cpb":
            location = "; ".join(with_country(p.strip().removeprefix("Aus - "), "AU")
                                 if p.strip().startswith("Aus - ") else p.strip() for p in place.split(","))
        jobs.append({
            "id": match[1], "url": "https://careers.pageuppeople.com" + path,
            "title": strip_html(block.partition("</a>")[0]), "company": company,
            "location": location, "posted": None, "desc": desc, "comp": comp,
            "closes": field(r'<time datetime="([\d-]+)', block) or None,
        })
    return jobs


def pageup(token: str) -> list[dict]:
    board, _ = PAGEUP[token]
    jobs = {}
    for page_number in range(1, 31):
        page = fetch_board(f"https://careers.pageuppeople.com/{board}/en/listing/?page={page_number}&page-items=100", text=True)
        previous = len(jobs)
        for job in pageup_page(page, token):
            jobs[job["id"]] = job
        if len(jobs) == previous:
            raise ValueError("Repeated PageUp page")
        if f'data-page="{page_number + 1}"' not in page:
            return list(jobs.values())
    raise ValueError("Incomplete PageUp results")


SUCCESSFACTORS = {
    "ey": ("https://careers.ey.com", "/ey/search/", "EY"),
    "anz": ("https://careers.anz.com", "/search/", "ANZ"),
}


def successfactors(token: str) -> list[dict]:
    host, search, employer = SUCCESSFACTORS[token]
    jobs = {}
    offset = 0
    while offset < 5000:
        page = fetch_board(f"{host}{search}?q=&locationsearch=Australia&startrow={offset}", text=True)
        rows = re.findall(r'<tr class="data-row">(.*?)</tr>', page, re.S)
        if not rows:
            raise ValueError("Missing SuccessFactors job rows")
        for row in rows:
            link = re.search(r'<a href="(/(?:ey/)?job/[^"]+/(\d+)/)" class="jobTitle-link">(.*?)</a>', row, re.S)
            if not link or link[2] in jobs:
                raise ValueError("Incomplete SuccessFactors results")
            location = field(r'class="jobLocation">(.*?)</span>', row)
            location = re.sub(r", AU(?:, \d{4})?$", ", Australia", location)
            date = field(r'class="jobDate visible-phone">(.*?)</span>', row)
            try:
                posted = datetime.strptime(date, "%d %b %Y").date().isoformat()
            except ValueError:
                posted = None
            jobs[link[2]] = {
                "id": link[2], "url": host + html.unescape(link[1]), "company": employer,
                "title": strip_html(link[3]), "location": location or "Australia",
                "posted": posted, "desc": "",
            }
        offset += len(rows)
        if not re.search(rf'startrow={offset}\b', page):
            return list(jobs.values())
    raise ValueError("Incomplete SuccessFactors results")
