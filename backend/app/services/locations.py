"""Location matching for the "Where" box.

Job boards write locations inconsistently ("Sydney", "Sydney, NSW", "Sydney, New South Wales, Australia"),
so searching for a country also matches its major cities and state abbreviations.
"""

from __future__ import annotations

import re
from functools import lru_cache

_US_STATES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|"
    "OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC"
)

COUNTRIES: dict[str, list[str]] = {
    "united states": [
        "united states", r"\busa?\b", r"\bu\.s\.", rf"(?-i:,\s*(?:{_US_STATES})\b)",
        "new york", "nyc", "san francisco", "bay area", "seattle", "boston", "chicago", "austin", "los angeles",
        "denver", "atlanta", "miami", "washington, d", "palo alto", "mountain view", "menlo park", "sunnyvale",
        "san jose", "san diego", "pittsburgh", "philadelphia", "dallas", "houston", "portland", "salt lake",
        "minneapolis", "raleigh", "detroit", "phoenix", "nashville", "redmond", "bellevue", "jersey city",
        "california", "texas", "florida", "massachusetts", "illinois", "colorado", "virginia", "georgia",
        "north carolina", "pennsylvania", "michigan", "minnesota", "oregon", "arizona", "ohio", "utah",
    ],
    "united kingdom": [
        "united kingdom", r"\buk\b", r"\bgb\b", "great britain", "england", "scotland", "wales", "northern ireland",
        "london", "manchester", "edinburgh", "glasgow", "bristol", "birmingham", "leeds", "belfast", "cardiff",
        "oxford", "cambridge, uk", "cambridge, england", "newcastle upon tyne", "reading, uk",
    ],
    "australia": [
        "australia", r"\baus?\b", "sydney", "melbourne", "brisbane", "perth", "adelaide", "canberra", "hobart",
        "darwin", "gold coast", "sunshine coast", "newcastle, nsw", "geelong", "wollongong", "new south wales",
        "queensland", r"(?-i:\b(?:NSW|VIC|QLD|ACT|TAS)\b)",
    ],
    "canada": [
        "canada", "toronto", "vancouver", "montreal", "montréal", "ottawa", "calgary", "edmonton", "waterloo",
        "ontario", "british columbia", "quebec", "québec", "alberta", r"(?-i:,\s*(?:ON|BC|QC|AB)\b)",
    ],
    "new zealand": ["new zealand", "auckland", "wellington", "christchurch", r"\bnz\b", "aotearoa"],
    "ireland": ["ireland", "dublin", "cork", "galway", "limerick"],
    "germany": ["germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne", "köln", "stuttgart", "düsseldorf"],
    "france": ["france", "paris", "lyon", "toulouse"],
    "netherlands": ["netherlands", "amsterdam", "rotterdam", "the hague", "utrecht", "eindhoven"],
    "spain": ["spain", "españa", "madrid", "barcelona", "valencia"],
    "switzerland": ["switzerland", "zurich", "zürich", "geneva", "basel", "lausanne", "zug"],
    "sweden": ["sweden", "stockholm", "gothenburg", "malmö"],
    "poland": ["poland", "warsaw", "kraków", "krakow", "wrocław", "wroclaw", "gdańsk"],
    "portugal": ["portugal", "lisbon", "porto"],
    "italy": ["italy", "milan", "rome", "turin"],
    "denmark": ["denmark", "copenhagen"],
    "israel": ["israel", "tel aviv", "jerusalem", "haifa"],
    "singapore": ["singapore"],
    "india": ["india", "bangalore", "bengaluru", "hyderabad", "mumbai", "pune", "delhi", "gurgaon", "gurugram", "noida", "chennai"],
    "japan": ["japan", "tokyo", "osaka"],
    "south korea": ["south korea", "korea", "seoul"],
    "hong kong": ["hong kong"],
    "china": ["china", "shanghai", "beijing", "shenzhen"],
    "brazil": ["brazil", "brasil", "são paulo", "sao paulo", "rio de janeiro"],
    "mexico": ["mexico", "méxico", "mexico city", "guadalajara"],
    "united arab emirates": ["united arab emirates", r"\buae\b", "dubai", "abu dhabi"],
}

ALIASES: dict[str, str | list[str]] = {
    "us": "united states",
    "usa": "united states",
    "america": "united states",
    "uk": "united kingdom",
    "britain": "united kingdom",
    "gb": "united kingdom",
    "aus": "australia",
    "au": "australia",
    "nz": "new zealand",
    "uae": "united arab emirates",
    "holland": "netherlands",
    "sf": ["san francisco"],
    "nyc": ["new york", "nyc", "brooklyn", "manhattan"],
    "new york": ["new york", "nyc", "brooklyn", "manhattan"],
    "bay area": ["san francisco", "bay area", "palo alto", "mountain view", "menlo park", "sunnyvale", "san jose",
                 "oakland", "berkeley", "san mateo", "redwood city", "santa clara", "cupertino", "foster city"],
    "la": ["los angeles"],
    "dc": ["washington, d", r"\bd\.?c\.?\b"],
    "bangalore": ["bangalore", "bengaluru"],
    "bengaluru": ["bangalore", "bengaluru"],
    "munich": ["munich", "münchen"],
    "zurich": ["zurich", "zürich"],
    "montreal": ["montreal", "montréal"],
}

REGEX_HINT = re.compile(r"\\[bsdw]|\(\?|[|\[\]^$]")


def _term_pattern(term: str) -> str:
    if REGEX_HINT.search(term):
        return term  # already a regular expression from the tables above
    return r"\b" + re.escape(term) + r"\b"


def split_where(where: str) -> list[str]:
    return [t.strip() for t in re.split(r"[,;|]|\s+or\s+", where or "", flags=re.I) if t.strip()]


@lru_cache(maxsize=256)
def location_pattern(term: str) -> str:
    """A case-insensitive regular expression matching postings in this place."""
    key = term.strip().lower()
    alias = ALIASES.get(key)
    if isinstance(alias, str):
        key = alias
    if key in COUNTRIES:
        terms = COUNTRIES[key]
    elif isinstance(alias, list):
        terms = alias
    else:
        terms = [key]
    return "|".join(_term_pattern(t) for t in terms)


def is_remote_term(term: str) -> bool:
    return term.strip().lower() in ("remote", "anywhere", "work from home", "wfh")


def suggestion_names() -> list[str]:
    return [name.title() for name in COUNTRIES]
