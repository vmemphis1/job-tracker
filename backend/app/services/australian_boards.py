"""Scoped searches and public employer directories. Links are resolved on fixed hosts."""
from __future__ import annotations

import html
import re
from collections.abc import Callable, Iterator
from datetime import datetime
from urllib.parse import urlencode

from app.job_locations import Place, describe, read_places
from app.services.board_http import fetch_board, in_parallel, search_in_rounds, strip_html


def listing_pages(address: str, first: int, link: str, step: Callable[[str], int]) -> Iterator[str]:
    """Read a listing a few pages at a time. It ends where the links to the next page number end."""
    waiting = [first]
    size = count = 0
    while waiting:
        pages = in_parallel(lambda number: fetch_board(address.format(number), text=True), waiting)
        count += len(pages)
        if count > 200:
            raise ValueError("Incomplete results")
        yield from pages
        size = size or step(pages[0])
        linked = {int(number) for page in pages for number in re.findall(link, page)}
        number, waiting = waiting[-1], []
        while size and (number := number + size) in linked:
            waiting.append(number)


def field(pattern: str, block: str) -> str:
    match = re.search(pattern, block, re.S | re.I)
    return strip_html(match[1]) if match else ""


def name_places(parts: list[str], state: str | None = None) -> str:
    """Name the places in an ad from an Australian source. An office overseas keeps its own country."""
    home = ("AU", state)
    places = [place for part in parts for place in read_places(part, home) or [Place(*home)]]
    return "; ".join(dict.fromkeys(describe(place) for place in places))


def au_locations(text: str, state: str | None = None) -> str:
    return name_places(re.split(r",\s*|\s+or\s+|\|", text), state)


def directory_locations(text: str) -> str:
    if text.casefold() == "islandwide":  # Singapore
        return "Singapore"
    return name_places(re.sub(r"^\d+ locations?\s", "", text).split("|"))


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
            "location": au_locations(field(r'class="locality">(.*?)</strong>', block), "QLD"),
            "desc": field(r'class="search-description">(.*?)</div>', block),
            "closes": field(r'date-closes" datetime="([\d-]+)', block) or None,
            "comp": comp, "posted": None,
        })
    if not jobs and "No jobs match" not in page:
        raise ValueError("Unrecognised Smart Jobs results")
    return jobs


SMART_JOBS_PAGES = 40


def smart_jobs(keywords: list[str]) -> list[dict]:
    def search(query: tuple[str, int]) -> tuple[list[dict], tuple[str, int] | None]:
        term, offset = query
        params = {"in_organid": 14904, "in_skills": term}
        if offset:
            params.update(in_pg=offset, in_nav="next_set")
        page = fetch_board("https://smartjobs.qld.gov.au/jobtools/jncustomsearch.searchResults?" + urlencode(params), text=True)
        jobs = qld_page(page)
        # The portal returns 20 ads per page.
        more = jobs and f"in_pg.value={offset + 20};" in page
        return jobs, (term, offset + 20) if more else None

    queries = [(term, 0) for term in keywords or [""]]
    return search_in_rounds(search, queries, max(SMART_JOBS_PAGES, len(queries)))


PAGEUP = {
    "sahealth": ("532/caw", "SA Health", "SA"),
    "tasgov": ("759/cw", "Tasmanian Government", "TAS"),
    "monash": ("513/cw", "Monash University", "VIC"),
    "cpb": ("434/caw", "CPB Contractors", None),
}


def pageup_page(page: str, token: str) -> list[dict]:
    board, employer, state = PAGEUP[token]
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
            place = cell("Location")
            desc = cell("Job description")
            comp = cell("Salary")
        else:
            desc = field(r'<tr class="summary">\s*<td[^>]*>(.*?)</td>', block) or field(r"<p>(.*?)</p>", block)
        jobs.append({
            "id": match[1], "url": "https://careers.pageuppeople.com" + path,
            "title": strip_html(block.partition("</a>")[0]), "company": company,
            "location": au_locations(place, state), "posted": None, "desc": desc, "comp": comp,
            "closes": field(r'<time datetime="([\d-]+)', block) or None,
        })
    return jobs


def pageup(token: str) -> list[dict]:
    board, *_ = PAGEUP[token]
    jobs = {}
    address = f"https://careers.pageuppeople.com/{board}/en/listing/?page={{}}&page-items=100"
    for page in listing_pages(address, 1, r'data-page="(\d+)"', lambda page: 1):
        previous = len(jobs)
        jobs.update((job["id"], job) for job in pageup_page(page, token))
        if len(jobs) == previous:
            raise ValueError("Repeated PageUp page")
    return list(jobs.values())


SUCCESSFACTORS = {
    "ey": ("https://careers.ey.com", "/ey/search/", "EY"),
    "anz": ("https://careers.anz.com", "/search/", "ANZ"),
}


def successfactors(token: str) -> list[dict]:
    host, search, employer = SUCCESSFACTORS[token]
    jobs = {}
    address = f"{host}{search}?q=&locationsearch=Australia&startrow={{}}"
    for page in listing_pages(address, 0, r"startrow=(\d+)\b", lambda page: page.count('<tr class="data-row">')):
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
    return list(jobs.values())
