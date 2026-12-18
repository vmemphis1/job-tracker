"""Read structured program cards. A forecast is a discovery lead, never proof of an opening."""
from __future__ import annotations

from datetime import date
import re

from app.job_locations import REGION_NAMES, geography, parse_job_locations, place_key
from app.services import programs
from app.services.programs import COMMERCE, COMPANY_PREFIX, QUEENSLAND, Program, Window, visible_text
from app.services.scan_search import matches_location

# GeoNames admin1 codes, not postal abbreviations.
AU_STATES = {"01": "ACT", "02": "NSW", "03": "NT", "04": "QLD", "05": "SA",
             "06": "TAS", "07": "VIC", "08": "WA"}
QLD_PREFIX = QUEENSLAND + "/programs/"
DIRECTORIES = {QUEENSLAND: "Queensland Government", COMMERCE: "Commerce Tracker"}


def state_codes(location: str) -> set[str]:
    codes = set()
    for name in location.split(";"):
        label = name.strip().removesuffix(", Australia")
        codes.update(abbr for abbr, full in REGION_NAMES["AU"].items() if label.casefold() in
                     (abbr.lower(), full.lower()))
    return codes


def covers(location: str, query: str) -> bool:
    """Match Australian statewide intakes to their cities without inventing an office."""
    states = state_codes(location)
    if not states:
        return matches_location(location, query)
    if requested := state_codes(query):
        return bool(requested & states)
    for place in parse_job_locations(query):
        if place.remote or place.country != "Australia":
            continue
        if not place.city:
            return True
        cities = geography()[3].get(place_key(place.city), [])
        if any(c["countrycode"] == "AU" and AU_STATES.get(c["admin1code"]) in states for c in cities):
            return True
    return False


QLD_FIELDS = {
    "treasury-gradstart": "Data analytics, data science, accounting, finance, economics",
    "primary-industries": "Agriculture, data science, data analytics",
    "transport-main-roads": "Civil engineering, electrical engineering, engineering",
    "housing-public-works": "Architecture, engineering, digital and data",
    "nurse-and-midwife": "Registered nurse, nursing, midwifery",
    "pathology": "Medical scientist, pathology",
    "queensland-ambulance-service": "Paramedic",
    "medical-internships": "Medicine, medical internship, junior doctor, PGY1",
    "law-justice": "Law, legal practice, justice",
    "teach-queensland": "Teaching, teacher",
}


def queensland_cards(markup: str):
    for card in re.findall(r'<h3\b[^>]*class="card-title"[^>]*>(.*?)</ul>', markup, re.S | re.I):
        title = re.search(r'<a\b[^>]*href="(?:https://www.qld.gov.au)?/jobs/graduates/graduate-programs/programs/([a-z0-9-]+)"[^>]*>(.*?)</a>', card, re.S)
        state = re.search(r'<li\b[^>]*class="[^"]*tag-(?:green|red)[^"]*"[^>]*>\s*(Open|Closed)\s*</li>', card, re.I)
        if not title or not state:
            continue
        slug = title[1]
        if slug in {"digital", "future-leaders-graduate-program"}:
            continue  # Dedicated notices provide better dates for these two.
        text = visible_text(card.partition('<div class="card-footer">')[0])
        place = "Brisbane, Australia" if re.search(r"Location: (Brisbane|Multiple Metro South)", text) else "Queensland, Australia"
        p = Program("Queensland Government", visible_text(title[2]), place, QLD_PREFIX + slug,
                    QLD_FIELDS.get(slug, ""))
        yield p, text, Window(state[1].lower() == "open")


def queensland():
    first = programs.page(QUEENSLAND)
    # Construct page URLs locally. The directory's result ID can change between releases.
    page = re.search(r'\?result_(\d+)_result_page=\d+', first)
    total = re.search(r"Displaying search results 1\s*[-–]\s*(\d+) of (\d+)", visible_text(first))
    entries = list(queensland_cards(first))
    if total and int(total[2]) > int(total[1]) > 0 and page:
        count = (int(total[2]) - 1) // int(total[1]) + 1
        for number in range(2, min(10, count) + 1):
            address = f"{QUEENSLAND}?result_{page[1]}_result_page={number}"
            entries.extend(queensland_cards(programs.page(address)))
    if not entries:
        raise ValueError("No Queensland program cards")
    return entries


# Additional streams at employers with multi-discipline graduate programs. A generic
# commerce degree or an information systems tag alone does not imply software work.
TECH_STREAMS = {
    "accenture": "Technology, software development, cloud engineering",
    "capgemini": "Technology, software engineering",
    "canva": "Software engineering",
    "cognizant": "Technology, software development",
    "department-of-home-affairs": "Digital technology",
    "ey": "Technology, computer science",
    "ibm": "Software engineering, technology",
    "optus": "Network engineering, technology",
    "quantium": "Data science, analytics",
    "seek": "Software engineering",
    "suncorp": "Technology, data science",
    "xero": "Software engineering",
}


def commerce_cards(markup: str, today: date):
    """Read only prospective graduate rounds. Dates can be modeled, so never copy them as confirmed."""
    for card in re.findall(r'<li\b[^>]*data-testid="program-entry"[^>]*>(.*?)</li>', markup, re.S):
        name = re.search(r'href="/companies/([a-z0-9-]+)">(.*?)</a>\s*<span[^>]*>(.*?)</span>', card, re.S)
        details = re.search(r'<span[^>]*>([^<>]*)</span>\s*<span aria-label="States">(.*?)</span>\s*<span[^>]*>(.*?)</span>', card, re.S)
        if not name or not details or not re.search(r'>Graduate</span>', card):
            continue
        when = visible_text(details[1])
        if not re.match(r"^(?:Opens )?\d{1,2} [a-zA-Z]+ 20\d\d", when):
            continue
        window = programs.application_window("Applications open " + when.removeprefix("Opens "), today)
        if not window or not window.opens or window.opens <= today:
            continue
        states = [s.strip() for s in details[2].split("·") if s.strip() in REGION_NAMES["AU"]]
        if not states:
            continue
        location = "Australia" if len(states) == 8 else "; ".join(states) + ", Australia"
        fields = visible_text(details[3])
        if "Information Systems" in fields:
            fields += " " + TECH_STREAMS.get(name[1], "")
        p = Program(visible_text(name[2]), visible_text(name[3]), location,
                    COMPANY_PREFIX + name[1], fields, forecast=True)
        yield p, "", Window(False)


def read(directory: str, today: date):
    if directory == QUEENSLAND:
        return queensland()
    if directory == COMMERCE:
        markup = programs.page(COMMERCE)
        if 'data-testid="program-entry"' not in markup:
            raise ValueError("No graduate directory entries")
        return list(commerce_cards(markup, today))
    raise ValueError("Unsupported directory")

