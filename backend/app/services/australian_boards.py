"""Scoped searches and public employer directories. Links are resolved on fixed hosts."""
from __future__ import annotations

import html
import re
from collections.abc import Callable, Iterator, Sequence
from datetime import datetime
from urllib.parse import urlencode

from app.job_locations import ADDRESS, Place, describe, fits, read_places, towns_named
from app.services.board_http import fetch_board, in_parallel, search_in_rounds, strip_html
from app.services.scan_search import matches_location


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


def day(text: str) -> str | None:
    """A date such as 22 Dec 2026."""
    try:
        return datetime.strptime(text, "%d %b %Y").date().isoformat()
    except ValueError:
        return None


def field(pattern: str, block: str) -> str:
    match = re.search(pattern, block, re.S | re.I)
    return strip_html(match[1]) if match else ""


def name_places(parts: list[str], state: str | None = None) -> str:
    """Name the places in an ad from an Australian source. An office overseas keeps its own country."""
    home = ("AU", state)
    clear: list[Place] = []
    vague: list[Place] = []
    for part in parts:
        if state and towns_named(f"{part} {state}"):
            part = f"{part} {state}"  # A region, such as Far North SA
        for place in read_places(part, home) or [Place(*home)]:
            # Many ads also list the street, the building and the ward.
            within = not (place.towns or place.remote) if place.city else not part or ADDRESS.search(part)
            (vague if within else clear).append(place)
    return "; ".join(dict.fromkeys(describe(place) for place in clear or (vague[-1:] if state else vague)))


def au_locations(text: str, state: str | None = None) -> str:
    parts: list[str] = []
    for part in re.split(r",\s*|\s+or\s+|\|", text):
        town = parts[-1].partition(",")[0] if parts else ""
        places = read_places(part, ("AU", None))
        if len(places) == 1 and not places[0].city and not places[0].remote and any(
            fits(known, (places[0].country, places[0].state)) for known in towns_named(town)
        ):
            parts[-1] += f", {part}"  # The state of the town before it, as in Torquay, Victoria.
        else:
            parts.append(part)
    return name_places(parts, state)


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


SMART_JOBS = "https://smartjobs.qld.gov.au/jobtools/jncustomsearch.searchResults?"
# The regions that the portal can search in, apart from "Other - Outside Qld".
SMART_JOBS_REGIONS = (
    "Brisbane Inner City", "Brisbane - North", "Brisbane - South", "Brisbane - East", "Brisbane - West", "Cairns region",
    "Central West Qld", "Darling Downs - Maranoa", "Far North Qld", "Flexible", "Gold Coast", "Ipswich region",
    "Logan - Beaudesert", "Mackay region", "Moreton Bay - North", "Moreton Bay - South", "North West Qld",
    "Rockhampton region", "South West Qld", "Sunshine Coast", "Toowoomba region", "Townsville region", "Wide Bay",
)


def smart_jobs(location: str = "") -> list[dict]:
    """Read every ad in the wanted regions, newest first. Its keyword search misses ads while the portal updates them."""
    regions = [region for region in SMART_JOBS_REGIONS
               if not location or matches_location(au_locations(region, "QLD"), location, broad=True)]
    if not regions:
        return []  # All of its jobs are in Queensland.
    params = {"in_organid": 14904, "in_orderby": "dateinput desc"}
    if len(regions) < len(SMART_JOBS_REGIONS):
        params["in_location"] = " ".join(f'"{region}"' for region in regions)

    def read(offset: int) -> tuple[list[dict], Sequence[int]]:
        page = fetch_board(SMART_JOBS + urlencode(params | ({"in_pg": offset, "in_nav": "next_set"} if offset else {})), text=True)
        jobs = qld_page(page)
        if offset or not jobs:
            return jobs, []
        total = field(r'name="in_totalrows" value="(\d+)"', page)
        if not total:
            raise ValueError("Unrecognised Smart Jobs results")
        # The first page tells how many ads there are. Every page has 20 of them.
        return jobs, range(20, int(total), 20)

    return search_in_rounds(read, [0], 200)


# The employers on PageUp that are read like a directory: their board, their name and their state.
PAGEUP = {
    "sahealth": ("532/caw", "SA Health", "SA"),
    "tasgov": ("759/cw", "Tasmanian Government", "TAS"),
    "monash": ("513/cw", "Monash University", "VIC"),
    "cpb": ("434/caw", "CPB Contractors", None),
}
# The boards of other employers that only work in one state. Their ads often leave it out.
PAGEUP_STATES = {
    "391/cw": "VIC", "533/caw": "VIC", "607/aw": "VIC", "795/cw": "NSW", "817/cw": "VIC", "832/cw": "ACT", "834/ejb": "VIC",
    "896/cw": "VIC", "901/ht": "TAS", "1040/tn": "NSW", "1112/ehq": "QLD", "1139/cw": "VIC", "1220/cw": "SA",
}
TASMANIAN_REGIONS = {"South": "Southern Tasmania", "North": "Northern Tasmania", "North West": "North West Tasmania"}


def pageup_board(link: str) -> str | None:
    """The public board behind a link to PageUp. Its internal and test pages are closed to automatic visitors."""
    found = re.match(r"https://careers\.pageuppeople\.com/(?:mob/)?(\d+/[a-z]+)(?:/|$)", link, re.I)
    board = found and found[1].lower()
    return board if board and not re.search(r"/(?:ci|cai|admin|awake|staging|testint|uatinternal|\w*uat)$", board) else None


def pageup_reference(link: str) -> tuple[str, str] | None:
    """The board that a PageUp ad belongs to and its job number."""
    job = re.search(r"/job/(\d+)(?:/|$)", link)
    board = pageup_board(link)
    return (board, job[1]) if job and board else None


def pageup_page(page: str, token: str) -> list[dict]:
    board, employer, state = PAGEUP.get(token, (token, "", PAGEUP_STATES.get(token)))
    # The page shows its jobs twice.
    parts = re.split(r'<a class="job-link" href="(/[^"]+)">', re.split(r'id="recent-jobs-content"', page)[0])
    if len(parts) == 1:
        if 'id="search-results"' in page and "/en/job/" not in page:
            return []  # This employer has no vacancies.
        raise ValueError("No PageUp job cards returned")
    jobs = []
    for path, block in zip(parts[1::2], parts[2::2]):
        match = re.match(rf"/{board}/en/job/(\d+)/", path)
        if not match:
            raise ValueError("Unexpected PageUp job link")
        place = field(r'class="location">(.*?)</span>', block) or field(r"</td>\s*<td>\s*([^<]*\w[^<]*)</td>", block)
        company = employer
        comp = ""
        if board == "759/cw":
            def cell(label):
                return field(rf"{label}:</h3>\s*<div[^>]*>(.*?)</div>", block)
            company = cell("Agency") or employer
            regions = cell("Region").split(", ")
            place = cell("Location") or ", ".join(TASMANIAN_REGIONS.get(region, region) for region in regions)
            desc = cell("Job description")
            comp = cell("Salary")
        else:
            desc = field(r'class="[^"]*summary[^"]*">\s*(?:<td[^>]*>)?(.*?)</(?:td|div)>', block) or field(r"<p>(.*?)</p>", block)
        opened = field(r'class="open-date"><time[^>]*>(.*?)</time>', block)
        jobs.append({
            "id": match[1], "url": "https://careers.pageuppeople.com" + path,
            "title": field(r'class="job-title">(.*?)</h\d>', block) or strip_html(block.partition("</a>")[0]), "company": company,
            "location": au_locations(place, state), "posted": day(opened), "desc": desc, "comp": comp, "needs_detail": True,
            "closes": field(r'(?<!open-date">)<time datetime="([\d-]+)', block) or None,
        })
    return jobs


def pageup(token: str) -> list[dict]:
    """Read an employer's jobs, by its name in PAGEUP or by its board."""
    board, *_ = PAGEUP.get(token, (token,))
    if pageup_board(f"https://careers.pageuppeople.com/{board}") != board:
        raise ValueError("Enter a public PageUp job board")
    jobs = {}
    address = f"https://careers.pageuppeople.com/{board}/en/listing/?page={{}}&page-items=500"
    for number, page in enumerate(listing_pages(address, 1, r'data-page="(\d+)"', lambda page: 1)):
        previous = len(jobs)
        jobs.update((job["id"], job) for job in pageup_page(page, token))
        if number and len(jobs) == previous:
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
            jobs[link[2]] = {
                "id": link[2], "url": host + html.unescape(link[1]), "company": employer,
                "title": strip_html(link[3]), "location": location or "Australia",
                "posted": day(field(r'class="jobDate visible-phone">(.*?)</span>', row)), "desc": "",
            }
    return list(jobs.values())
