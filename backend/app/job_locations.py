"""Read posting locations without using search rules or legacy region labels."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterator

from geonamescache import GeonamesCache


@dataclass(frozen=True)
class JobLocation:
    country: str | None = None
    city: str | None = None
    remote: bool = False

COUNTRY_ALIASES = {
    "au": "AU",
    "u.s.": "US", "u.s.a.": "US", "united states of america": "US",
    "uk": "GB", "u.k.": "GB", "great britain": "GB", "england": "GB",
    "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "viet nam": "VN", "republic of korea": "KR", "uae": "AE",
}

REGION_NAMES = {
    "AU": {
        "ACT": "Australian Capital Territory", "NSW": "New South Wales",
        "NT": "Northern Territory", "QLD": "Queensland", "SA": "South Australia",
        "TAS": "Tasmania", "VIC": "Victoria", "WA": "Western Australia",
    },
    "CA": {
        "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
        "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories",
        "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec",
        "SK": "Saskatchewan", "YT": "Yukon",
    },
}

CITY_ALIASES = {
    "nyc": "New York City", "new york": "New York City",
    "bangalore": "Bengaluru", "bombay": "Mumbai",
    "munchen": "Munich", "dc": "Washington",
}

REMOTE = re.compile(r"^(?:fully\s+)?remote\b", re.I)
NON_CITY = re.compile(
    r"^(?:anywhere|worldwide|global|hybrid|on[- ]?site|various locations|multiple locations|"
    r"not specified|n/a|hq|headquarters|head office|office|emea|apac|americas|europe|asia|north america|latin america)$", re.I,
)
LOCATION_SEPARATOR = re.compile(r"\s+[-–—]\s+")
OFFICE_PREFIX = re.compile(r"^(?:HQ|headquarters|head office|office)\s*(?:[-–—]\s*|$)", re.I)


def place_key(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name.casefold())
    return "".join(char for char in folded if not unicodedata.combining(char))


@lru_cache(maxsize=1)
def geography():
    data = GeonamesCache(min_city_population=5000)
    countries = data.get_countries()
    country_names = {
        place_key(value): code for code, country in countries.items()
        for value in (country["name"], country["iso3"])
    }
    country_names.update(COUNTRY_ALIASES)
    regions: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for country, subdivisions in {
        **REGION_NAMES,
        "US": {code: state["name"] for code, state in data.get_us_states().items()},
    }.items():
        for code, name in subdivisions.items():
            for label in {place_key(code), place_key(name)}:
                regions[label].append((country, code))
    cities: dict[str, list[dict]] = defaultdict(list)
    for city in data.get_cities().values():
        cities[place_key(city["name"])].append(city)
    for alias, city in CITY_ALIASES.items():
        cities[alias] = cities.get(place_key(city), [])
    return countries, country_names, regions, cities


def country_code(label: str) -> str | None:
    countries, names, _, _ = geography()
    label = label.strip()
    return names.get(place_key(label)) or (label.upper() if label.upper() in countries else None)


@lru_cache(maxsize=512)
def suggest_locations(query: str) -> list[str]:
    """Suggest only choices the scan can resolve to the displayed country and city."""
    name, _, qualifier = place_key(query.strip()).partition(",")
    name, qualifier = name.strip(), qualifier.strip()
    if not name:
        return []
    countries, aliases, _, cities = geography()
    suggestions = []
    if not qualifier:
        if "remote".startswith(name):
            suggestions.append("Remote")
        code = country_code(name)
        if code:
            suggestions.append(countries[code]["name"])
        suggestions.extend(countries[code]["name"] for key, code in aliases.items() if key.startswith(name))
    if len(name) >= 2:
        matches = []
        for key, candidates in cities.items():
            if not key.startswith(name):
                continue
            for city in candidates:
                code = city["countrycode"]
                country = countries[code]["name"]
                if qualifier and not (place_key(country).startswith(qualifier) or country_code(qualifier) == code):
                    continue
                matches.append((key != name, -city["population"], city["name"], country))
        for _, _, city, country in sorted(matches):
            label = f"{city}, {country}"
            if JobLocation(country=country, city=city) in parse_job_locations(label):
                suggestions.append(label)
            if len(set(suggestions)) >= 12:
                break
    return list(dict.fromkeys(suggestions))[:12]


def with_country(location: str, country: str | None) -> str:
    """Attach structured board metadata to the specific location it describes."""
    code = country_code(country or "")
    if not code or country_code(location.rsplit(",", 1)[-1]) == code:
        return location
    name = geography()[0][code]["name"]
    return f"{location}, {name}" if location else name


def location_groups(location: str) -> Iterator[list[str]]:
    _, country_names, regions, cities = geography()
    location = re.sub(r"\bD\.C\.", "DC", location, flags=re.I)
    location = re.sub(r"\(\s*also\s+([^()]*)\)", r"; \1", location, flags=re.I)
    location = re.sub(
        r"\(([^()]*)\)",
        lambda match: ", " + match[1] if country_code(match[1]) else "",
        location,
    )
    # Multiple offices can be separated by commas as well as slashes or semicolons.
    for segment in re.split(r"\s*(?:[;/|]|\s&\s)\s*|,\s+or\s+(?=remote\b)", location, flags=re.I):
        segment = segment.strip()
        prefix, *remainder = LOCATION_SEPARATOR.split(segment, maxsplit=1)
        if remainder and (code := country_code(prefix)):
            # Some boards prefix office labels with a country, e.g. AU - HQ - NSW.
            segment = with_country(OFFICE_PREFIX.sub("", remainder[0]).strip(), code)
        if REMOTE.match(segment):
            yield [segment]
            continue
        pending: list[str] = []
        parts = [raw.strip() for raw in segment.split(",") if raw.strip()]
        if len(parts) == 2:
            locality, city = (cities.get(place_key(part), []) for part in parts)
            if locality and city:
                parent = max(city, key=lambda candidate: candidate["population"])
                if any(
                    candidate["countrycode"] == parent["countrycode"]
                    and candidate["admin1code"] == parent["admin1code"]
                    and candidate["population"] * 20 < parent["population"]
                    for candidate in locality
                ):
                    # A small locality followed by a much larger city in the same state
                    # is usually an address within that city, e.g. Windsor, Brisbane.
                    yield [parts[1]]
                    continue
        for index, part in enumerate(parts):
            name, separator, suffix = part.rpartition(" - ")
            if separator and (country_code(suffix) or place_key(suffix) in regions):
                part = name.strip()
            else:
                suffix = ""
                if place_key(part) not in cities and place_key(part) not in regions and not country_code(part):
                    name, _, detail = part.rpartition(" ")
                    if name and (
                        place_key(detail) in country_names
                        or detail.isupper() and (place_key(detail) in regions or country_code(detail))
                    ):
                        part, suffix = name, detail
            key = place_key(part)
            is_qualifier = key in country_names or key in regions or country_code(part)
            if pending and not is_qualifier and key not in cities and index + 1 < len(parts):
                # A posting can name an administrative area outside the abbreviated
                # subdivisions we recognize, such as Bengaluru, Karnataka, India.
                next_country = country_code(parts[index + 1])
                if any(city["countrycode"] == next_country for city in cities.get(place_key(pending[0]), [])):
                    continue
            if pending and key in cities and not part.isupper():
                previous = cities.get(place_key(pending[0]), [])
                # Names such as New York and Singapore also identify a larger area.
                # Treat them as a second city when the preceding city is outside that area.
                same_country = any(city["countrycode"] == country_names.get(key) for city in previous)
                same_subdivision = any(
                    city["countrycode"] == country and (country != "US" or city["admin1code"] == state)
                    for country, state in regions.get(key, []) for city in previous
                )
                if previous and not (same_country or same_subdivision):
                    is_qualifier = False
            if pending and not is_qualifier:
                yield pending
                pending = []
            pending.append(part)
            if suffix:
                pending.append(suffix.strip())
        if pending:
            yield pending


def resolve_place(parts: list[str]) -> list[JobLocation]:
    countries, names, regions, cities = geography()
    label, *qualifiers = parts
    if REMOTE.match(label):
        area = re.sub(
            r"^(?:fully\s+)?remote(?:[- ]friendly)?\s*(?:[-:]\s*|(?:within|in|from)\s+)?",
            "", label, flags=re.I,
        )
        codes = [country_code(part) for part in re.split(r",|\s+or\s+", area, flags=re.I)]
        return [
            JobLocation(country=countries[code]["name"], remote=True)
            for code in dict.fromkeys(codes) if code
        ] or [JobLocation(remote=True)]

    city = re.sub(r"\s+(?:office|airport)$", "", label, flags=re.I).rstrip(" -–—")
    candidates = cities.get(place_key(city), [])
    primary_country = names.get(place_key(label))
    subdivision = regions.get(place_key(label), [])
    if primary_country or (not qualifiers and not candidates and (country_code(label) or subdivision)):
        area_countries = {code for code, _ in subdivision}
        code = primary_country or (next(iter(area_countries)) if len(area_countries) == 1 else country_code(label))
        if not code:
            return []
        city = countries[code]["name"] if code in {"SG", "HK", "MO", "MC", "VA"} else None
        return [JobLocation(country=countries[code]["name"], city=city)]

    explicit = next((names[place_key(part)] for part in qualifiers if place_key(part) in names), None)
    subdivisions = [
        (code, state) for part in qualifiers for code, state in regions.get(place_key(part), [])
        if not explicit or explicit == code
    ]
    matches = [
        candidate for candidate in candidates
        if any(
            candidate["countrycode"] == code and (code != "US" or candidate["admin1code"] == state)
            for code, state in subdivisions
        )
    ]
    if matches:
        candidates = matches
    subdivision_countries = {code for code, _ in subdivisions}
    matching_countries = {candidate["countrycode"] for candidate in matches}
    code = explicit
    if not code and len(matching_countries) == 1:
        code = next(iter(matching_countries))
    if not code and len(subdivision_countries) == 1:
        code = next(iter(subdivision_countries))
    if not code:
        code = next((value for part in qualifiers if (value := country_code(part))), None)

    if code:
        candidates = [candidate for candidate in candidates if candidate["countrycode"] == code]
    if not code and candidates:
        populations: dict[str, int] = {}
        for candidate in candidates:
            country = candidate["countrycode"]
            populations[country] = max(populations.get(country, 0), candidate["population"])
        ranked = sorted(populations, key=populations.get, reverse=True)
        if len(ranked) == 1 or populations[ranked[0]] >= 4 * populations[ranked[1]]:
            code = ranked[0]

    if not code and not candidates:
        return []
    if NON_CITY.fullmatch(city) or (not candidates and any(country == code for country, _ in subdivision)):
        city = ""
    elif candidates:
        city = max(candidates, key=lambda candidate: candidate["population"])["name"]
    return [JobLocation(country=countries[code]["name"] if code else None, city=city or None)]


@lru_cache(maxsize=4096)
def parse_job_locations(location: str) -> tuple[JobLocation, ...]:
    locations = (
        place for parts in location_groups(location) for place in resolve_place(parts)
    )
    return tuple(dict.fromkeys(locations))
