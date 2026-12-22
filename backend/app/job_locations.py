"""Read posting locations without using search rules or legacy region labels."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from geonamescache import GeonamesCache

from app.once import once


@dataclass(frozen=True)
class JobLocation:
    country: str | None = None
    city: str | None = None
    remote: bool = False


class Town(NamedTuple):
    name: str
    country: str
    state: str
    latitude: float
    longitude: float
    population: int


@dataclass(frozen=True)
class Place:
    """A place in an ad or a search, using country and state codes. One name can belong to several towns."""

    country: str | None = None
    state: str | None = None
    city: str | None = None
    remote: bool = False
    towns: tuple[Town, ...] = ()


class Geography(NamedTuple):
    countries: dict[str, str]  # code to name
    country_codes: dict[str, str]  # name to code
    states: dict[str, list[tuple[str, str]]]  # name or code to (country, state)
    state_names: dict[tuple[str, str], str]  # (country, state) to name
    towns: dict[str, list[Town]]
    largest: dict[tuple[str, str], Town]  # (country, state) to its largest city


# What a label can stand for: a country, or a state within it.
Area = tuple[str, str | None]

COUNTRY_ALIASES = {
    "au": "AU",
    "u.s.": "US", "u.s.a.": "US", "united states of america": "US",
    "uk": "GB", "u.k.": "GB", "great britain": "GB", "england": "GB",
    "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "netherlands": "NL", "holland": "NL", "czech republic": "CZ", "turkiye": "TR", "macau": "MO",
    "viet nam": "VN", "republic of korea": "KR", "korea": "KR", "uae": "AE",
}
# Other codes only count in capitals. Lvl Grd is the ground level rather than somewhere in Grenada.
ABBREVIATIONS = {"act", "nsw", "qld", "tas", "vic", "aus", "usa", "uae"}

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
# GeoNames numbers the states of these countries.
STATE_NUMBERS = {
    "AU": {"01": "ACT", "02": "NSW", "03": "NT", "04": "QLD", "05": "SA", "06": "TAS", "07": "VIC", "08": "WA"},
    "CA": {"01": "AB", "02": "BC", "03": "MB", "04": "NB", "05": "NL", "07": "NS", "08": "ON", "09": "PE",
           "10": "QC", "11": "SK", "12": "YT", "13": "NT", "14": "NU"},
}
CITY_STATES = {"SG", "HK", "MO", "MC", "VA"}

CITY_ALIASES = {
    "nyc": "New York City", "new york": "New York City", "dc": "Washington", "washington dc": "Washington",
    "sf": "San Francisco", "south sf": "South San Francisco", "frankfurt": "Frankfurt am Main",
}

# These cities are far better known than the Australian places with the same name.
KNOWN_ABROAD = {"dallas", "edmonton", "miami", "toronto", "wellington"}

REMOTE_WORDS = r"(?:remote|virtual|distributed|work(?:ing)? from home|wfh|home[- ]based|telecommut\w*|anywhere)"
REMOTE = re.compile(
    rf"^(?:100%\s*|fully\s+)?{REMOTE_WORDS}\b(?:[- ](?:first|friendly|only|ok|eligible|working|work|role|job|position))?"
    r"\s*(?:[-–—:,]\s*|(?:within|in|from)\b\s*)?", re.I,
)
# Text that takes the place of a location without naming one.
NOT_A_PLACE = re.compile(
    r"(?:worldwide|global|national|nationwide|statewide|flexible|hybrid|on[- ]?site|in[- ]office|"
    r"(?:various|multiple|all|other|\d+)(?: (?:locations?|sites?|offices?))?|"
    r"not specified|unknown|to be (?:negotiated|confirmed|advised)|negotiable|tb[ac]|n/a|interstate|pipeline|"
    r"search by postal code|"
    r"hq|headquarters|(?:(?:head|main|national|support) )?offices?|campus|cbd|city|regional|metro(?:politan)?|"
    r"wide|surrounds|surrounding (?:areas?|suburbs?|districts?|regions?)|"
    r"amer|emea|apac|latam|anz|americas|europe|asia|asia pacific|north america|south america|latin america)", re.I,
)
ANZ = re.compile(rf"^({REMOTE_WORDS}\s*[-–—,]?\s*)?ANZ(?: region)?$", re.I)
# Words around the name of a city, as in Greater Sydney or Perth CBD.
AROUND_CITY = re.compile(
    r"^(?:greater|metro(?:politan)?|downtown|regional)\s+|"
    r"\s+(?:cbd|city|metro(?:politan)?|region|area|campus|complex|office|airport|surrounds|suburbs|inner|outer)$", re.I,
)
PART_OF = re.compile(r"(?:(?:north|south|east|west)(?:ern)?|central|upstate|rural|regional|country|greater|metro|mid|far|"
                     r"various|multiple|all|other|locations?|in|of|[ -])+", re.I)
DIVIDER = re.compile(r"\s*,\s*|\s+[-–—]\s+|\s*[–—:]\s*")
ADDRESS = re.compile(
    r"\d|\b(?:street|st|road|rd|avenue|ave|drive|dr|lane|ln|parade|pde|highway|hwy|terrace|tce|court|ct|"
    r"crescent|cres|boulevard|blvd|circuit|cct|esplanade|way|place|pl)\.?$", re.I,
)


def place_key(name: str) -> str:
    if name.isascii():
        return name.lower()  # There are no accents to take off.
    folded = unicodedata.normalize("NFKD", name.casefold())
    return "".join(char for char in folded if not unicodedata.combining(char))


def town_key(name: str) -> str:
    key = re.sub(r"[.'’]", "", place_key(name)).strip()
    return re.sub(r"^(?:st|mt)\b", lambda match: {"st": "saint", "mt": "mount"}[match[0]], key)


@once
def geography() -> Geography:
    data = GeonamesCache(min_city_population=5000)
    countries = {code: country["name"] for code, country in data.get_countries().items()}
    country_codes = {
        place_key(value): code for code, country in data.get_countries().items()
        for value in (country["name"], country["iso3"])
    }
    country_codes.update(COUNTRY_ALIASES)
    states: dict[str, list[Area]] = defaultdict(list)
    state_names: dict[Area, str] = {}
    for country, names in {
        **REGION_NAMES, "US": {code: state["name"] for code, state in data.get_us_states().items()},
    }.items():
        for code, name in names.items():
            state_names[country, code] = name
            for label in {place_key(code), place_key(name)}:
                states[label].append((country, code))

    towns: dict[str, list[Town]] = defaultdict(list)
    other_names: dict[str, list[Town]] = defaultdict(list)
    for city in data.get_cities().values():
        if city["name"] == "Victoria" and city["countrycode"] == "HK":
            continue  # An old name for central Hong Kong. Ads mean the Australian state.
        state = city["admin1code"]
        town = Town(city["name"], city["countrycode"], STATE_NUMBERS.get(city["countrycode"], {}).get(state, state),
                    city["latitude"], city["longitude"], city["population"])
        towns[town_key(town.name)].append(town)
        if town.population >= 300_000:
            for name in city["alternatenames"]:
                if len(name) > 3 and name.isascii():
                    other_names[town_key(name)].append(town)
    # The world list stops at 5,000 people, which leaves out many Australian suburbs and towns.
    for name, state, latitude, longitude, population in json.loads(
        Path(__file__).with_name("australian_places.json").read_text(encoding="utf-8")
    ):
        towns[town_key(name)].append(Town(name, "AU", state, latitude, longitude, population))
    # Names in other languages, such as Milano, count unless an area or a town of some size is called that.
    for name, places in other_names.items():
        if name not in states and name not in country_codes:
            known = max((town.population for town in towns.get(name, ())), default=0)
            towns[name].extend(town for town in places if town.population > known * 20 and town not in towns[name])
    for alias, name in CITY_ALIASES.items():
        towns[alias] = towns[town_key(name)]

    largest: dict[tuple[str, str], Town] = {}
    for places in towns.values():
        for town in places:
            current = largest.get((town.country, town.state))
            if current is None or town.population > current.population:
                largest[town.country, town.state] = town
    return Geography(countries, country_codes, dict(states), state_names, dict(towns), largest)


def country_code(label: str) -> str | None:
    label = label.strip()
    world = geography()
    return world.country_codes.get(place_key(label)) or (label.upper() if label.upper() in world.countries else None)


def country_name(code: str | None) -> str | None:
    return geography().countries.get(code or "")


def state_name(country: str | None, state: str | None) -> str | None:
    return geography().state_names.get((country or "", state or ""))


def areas_named(label: str) -> list[Area]:
    code = country_code(label)
    return [*geography().states.get(place_key(label), ()), *([(code, None)] if code else ())]


def towns_named(label: str) -> list[Town]:
    return geography().towns.get(town_key(label), [])


def with_country(location: str, country: str | None) -> str:
    """Attach structured board metadata to the specific location it describes."""
    code = country_code(country or "")
    if not code or country_code(location.rsplit(",", 1)[-1]) == code:
        return location
    name = country_name(code)
    if name in location and {place.country for place in read_places(location)} == {code}:
        return location  # As in Remote (Canada).
    return f"{location}, {name}" if location else name


def distance(a: Town, b: Town) -> float:
    """Kilometres between two towns in a straight line."""
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    haversine = (math.sin((lat_b - lat_a) / 2) ** 2
                 + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(haversine))


def reach(town: Town) -> int:
    """How far around a town a search looks, in kilometres. Large cities have suburbs further out."""
    return 50 if town.population >= 1_000_000 else 35 if town.population >= 200_000 else 25


def describe(place: Place) -> str:
    """The shortest text that names this place. It adds a state only when the country has another town of that name."""
    country = country_name(place.country) or ""
    if place.remote:
        return ", ".join(filter(None, ["Remote", country]))
    state = state_name(place.country, place.state) or ""
    if place.city:
        label = ", ".join(filter(None, [place.city, country]))
        if state and {town.state for known in read_places(label) for town in known.towns} != {place.state}:
            return f"{place.city}, {place.state}, {country}"
        return label
    return state if country and country in state else ", ".join(filter(None, [state, country]))


# ------------------------------------------------------------------ Separating the names in a location
def is_named(label: str) -> bool:
    return bool(towns_named(label) or areas_named(label) or NOT_A_PLACE.fullmatch(label))


def is_area(label: str) -> bool:
    """Whether text next to a town is a state or country. Short words such as in or me only count in capitals."""
    return bool(areas_named(label)) and (len(label) > 3 or label.isupper() or label.casefold() in ABBREVIATIONS)


def separate(text: str) -> list[str]:
    """Split a town from the state, country or postcode written beside it."""
    text = text.strip(" -–—")
    if not text or is_named(text):
        return [text] if text else []
    if text.endswith("."):
        return separate(text[:-1])
    # Codes joined by hyphens, as in AU-NSW-Sydney.
    head, hyphen, rest = text.partition("-")
    if hyphen and (is_area(head) or NOT_A_PLACE.fullmatch(head)):
        return [head, *separate(rest)]
    rest, hyphen, tail = text.rpartition("-")
    if hyphen and is_area(tail) and is_named((separate(rest) or [""])[0]):
        return [*separate(rest), tail]
    # North Sydney NSW 2060, or Sydney New South Wales Australia.
    words = text.split()
    if len(words) > 1 and re.fullmatch(r"\d{4,6}", words[-1]):
        return separate(" ".join(words[:-1]))
    for start in range(max(1, len(words) - 4), len(words)):
        head, tail = " ".join(words[:start]), " ".join(words[start:])
        if is_area(tail) and place_key(text) != "new england":
            return [tail] if PART_OF.fullmatch(head) else [*separate(head), tail]
        if REMOTE.fullmatch(tail) and is_named(head):
            return [head, tail]
        if is_area(head) and (PART_OF.fullmatch(tail) or NOT_A_PLACE.fullmatch(tail)):
            return [head]
    return [text]


def city_within(text: str, areas: list[Area]) -> tuple[str, list[Town]]:
    """Find the city in a longer description, such as Greater Sydney or Melbourne 161 Collins Street."""

    def matching(name: str) -> list[Town]:
        return [town for town in towns_named(name) if not areas or any(fits(town, area) for area in areas)]

    shorter = AROUND_CITY.sub("", AROUND_CITY.sub("", text))
    if towns := matching(shorter):
        return shorter, towns
    words = re.findall(r"[^\W_]+", text)
    # Workplaces in smaller Australian towns often start or end with the name, as in Deloraine District Hospital.
    # That is only clear enough when the state is known.
    workplace = bool(areas) and all(country == "AU" and state for country, state in areas) and not ADDRESS.search(text)
    for length in range(min(4, len(words)), 0, -1):
        for start in range(len(words) - length + 1):
            name = " ".join(words[start:start + length])
            towns = matching(name)
            at_an_end = start == 0 or start + length == len(words)
            smallest = 0 if workplace and at_an_end else 50_000 if areas else 300_000
            # Names in other languages are too often ordinary words to look for here.
            if any(town.population >= smallest
                   and (town_key(town.name) == town_key(name) or name.casefold() in CITY_ALIASES) for town in towns):
                return name, towns
    return text, []


def fits(town: Town, area: Area) -> bool:
    return town.country == area[0] and area[1] in (None, town.state)


def narrower(areas: Iterable[Area], others: Iterable[Area]) -> list[Area]:
    """Combine what two neighbouring labels can stand for, such as WA and Australia."""
    return [
        (country, state or other_state) for country, state in areas for other, other_state in others
        if country == other and (state is None or other_state in (None, state))
    ]


def means_area(name: str, towns: list[Town], areas: list[Area], next_name: str) -> bool:
    """Whether a name that can be a town and an area, such as Victoria or New York, means the area here."""
    following = areas_named(next_name)
    if any(fits(town, area) for town in towns for area in following if area[1]):
        return False  # The usual way to write a town, as in Ontario, CA.
    inside = bool(narrower(areas, following))
    if len(next_name) == 2 and len(name) > 3 and any(state for _, state in following) and not inside:
        return False  # Malta, NY is a town in New York.
    if not towns or not areas:
        return bool(areas)
    if following:
        nearby = [town for town in towns if any(fits(town, area) for area in following)]
        if bool(nearby) != inside:
            return inside
        towns = nearby or towns
    return max(town.population for town in towns) < 500_000


# ------------------------------------------------------------------ Putting the names together
def resolve(label: str | None, towns: list[Town], areas: list[list[Area]], home: Area | None = None) -> Place | None:
    # The last area is the broadest, as in Paris, TX, US.
    known: list[Area] = []
    for options in reversed(areas):
        known = narrower(known, options) or known if known else options
    if home and areas:
        known = narrower(known, [(home[0], None)]) or known
    elif home and (home[1] or town_key(label or "") not in KNOWN_ABROAD):
        near_home = [area for area in (home, (home[0], None)) if not towns or any(fits(town, area) for town in towns)]
        if home[1] and home not in near_home and max(town.population for town in towns) < 100_000:
            near_home = [home]  # A place in this state that is too small to be listed, rather than its namesake elsewhere.
        known = near_home[:1]
    # A code can be a state and a country. CA is California in Richmond, CA and Canada in Toronto, CA.
    in_state = [area for area in known if area[1]]
    for options in (in_state, known):
        if matching := [town for town in towns if any(fits(town, area) for area in options)]:
            towns, known = matching, options
            break
    else:
        if known:
            towns, known = [], in_state or known
    countries = {country for country, _ in known}
    country = next(iter(countries)) if len(countries) == 1 else None
    if towns:
        largest: dict[str, int] = {}
        for town in towns:
            largest[town.country] = max(largest.get(town.country, 0), town.population)
        ranked = sorted(largest, key=largest.get, reverse=True)
        if len(ranked) == 1 or largest[ranked[0]] >= 4 * largest[ranked[1]]:
            country = ranked[0]
        # Namesakes far smaller than the largest are rarely meant.
        towns = [town for town in towns if country in (None, town.country)]
        size = max(town.population for town in towns)
        towns = sorted((town for town in towns if town.population * 10 >= size), key=lambda town: -town.population)
        states = {town.state for town in towns}
        state = next(iter(states)) if country and len(states) == 1 else None
        return Place(country, state, towns[0].name, towns=tuple(towns))
    if not country:
        return None  # A code such as WA is a state in more than one country.
    states = {state for _, state in known if state}
    state = next(iter(states)) if len(states) == 1 else None
    if not label and country in CITY_STATES:
        name = country_name(country)
        return Place(country, state, name, towns=tuple(towns_named(name)[:1]))
    return Place(country, state, label if label and not re.search(r"\d", label) else None)


def suburb_of(towns: list[Town], others: list[Town]) -> tuple[Town, list[Town]] | None:
    """A suburb beside its city, such as Windsor, Brisbane, is one place. Return the city and where the suburb is."""
    suburbs, cities = sorted((towns, others), key=lambda group: max(town.population for town in group))
    city = max(cities, key=lambda town: town.population)
    near = [town for town in suburbs if town.country == city.country and town.population * 20 < city.population
            and distance(town, city) <= 35]
    return (city, near) if near else None


def read_segment(segment: str, home: Area | None = None) -> Iterator[Place]:
    """Read places that are separated by commas or dashes. States and countries belong to the town beside them."""
    anywhere = Place(home[0] if home else None, remote=True)
    prefix = REMOTE.match(segment)
    if prefix and not re.fullmatch(r"\s*(?:&|and|or)\s.*", segment[prefix.end():]):
        places = [replace(place, remote=True) for place in read_segment(segment[prefix.end():], home)]
        yield from places or [anywhere]
        return

    labels: list[str | None] = []  # None separates places that are listed with "and" or "or"
    for part in DIVIDER.split(segment):
        for index, name in enumerate([part] if is_named(part) else re.split(r"(?:^|\s+)(?:&|and|or)\s+", part, flags=re.I)):
            labels.extend([None] * bool(index) + separate(name))

    label: str | None = None
    city: Town | None = None  # The city that a suburb belongs to
    towns: list[Town] = []
    areas: list[list[Area]] = []

    def close() -> list[Place]:
        nonlocal label, city, towns, areas
        place = resolve(label, towns, areas, home) if label or areas else None
        if place and city:
            place = replace(place, city=city.name)
        label, city, towns, areas = None, None, [], []
        return [place] if place else []

    for index, name in enumerate(labels):
        if name is None:
            yield from close()
            continue
        if REMOTE.fullmatch(name):
            place = next(iter(close()), None)
            if place and place.city:
                yield place
            yield Place(place.country, None if place.city else place.state, remote=True) if place else anywhere
            continue
        next_name = (labels[index + 1] if index + 1 < len(labels) else None) or ""
        named, options = towns_named(name), areas_named(name)
        if NOT_A_PLACE.fullmatch(name) or (PART_OF.fullmatch(name) and not options):
            continue
        if label:
            if options and (not towns or len(name) == 2 or any(
                # Milton, Western Australia can be a place too small to be listed.
                fits(town, area) or (not named and area[1] and town.country == area[0]) for town in towns for area in options
            )):
                areas.append(options)
                continue
            if not named and not options:
                continue  # Other text beside a town is usually its district or street.
            around = areas_named(next_name)
            if any(fits(town, area) for town in towns for area in around) and not (
                options or any(fits(town, area) for town in named for area in around)
            ):
                continue  # So is a namesake of a town elsewhere, as in Christchurch, Canterbury, New Zealand.
            if towns and named and not areas and (suburb := suburb_of(towns, named)):
                city, towns = suburb
                continue
            yield from close()
        elif not named and not options:
            near = areas[-1] if areas else areas_named(next_name) or ([home] if home else [])
            name, named = city_within(name, near)
            if areas and not named:
                continue
        if areas:
            suitable = [town for town in named if any(fits(town, area) for area in areas[-1])]
            closer = narrower(areas[-1], options)
            if suitable and not (closer and means_area(name, named, options, next_name)) and (
                max(town.population for town in suitable) * 20 >= max(town.population for town in named)
            ):
                label, towns = name, suitable
                continue
            if closer:
                areas.append(options)
                continue
            yield from close()
        if means_area(name, named, options, next_name):
            # On its own, CA is far more often California than Canada. Georgia is more often the country.
            alone = [area for area in options if bool(area[1]) == (len(name) == 2)]
            areas = [options if areas_named(next_name) else alone or options]
        else:
            label, towns = name, named
    yield from close()


def segments(location: str) -> list[str]:
    location = re.sub(r"\bD\.C\.", "DC", location, flags=re.I)
    location = re.sub(r"\(\s*also\s+([^()]*)\)", r"; \1", location, flags=re.I)
    location = re.sub(r"\bhybrid[- ]remote\b|\bn/a\b|\s\+\s?\d+\b(?: more)?", " ", location, flags=re.I)
    parts = (" ".join(part.split()) for part in re.split(r"[;|/\n•]", location))
    return [ANZ.sub(r"\1Australia and New Zealand", part) for part in parts if part]


def open_brackets(segment: str) -> str:
    """Keep a note in brackets if it says more about the place. Otherwise it is an office or a working pattern."""
    outside = re.sub(r"\([^()]*\)", " ", segment)
    towns = [town for place in read_segment(outside) for town in place.towns]

    def keep(match: re.Match) -> str:
        note = match[1].strip()
        options = areas_named(note)
        useful = (not towns or country_code(note) or any(fits(town, area) for town in towns for area in options)
                  or re.search(rf"\b{REMOTE_WORDS}\b", note, re.I))
        return f", {note} " if useful else " "

    return re.sub(r"\(([^()]*)\)", keep, segment)


@lru_cache(maxsize=16384)
def read_places(location: str, home: Area | None = None) -> tuple[Place, ...]:
    """Read every place in a location. A name that could be in several countries is taken to be in the home area."""
    places = [
        place for segment in segments(location)
        for place in read_segment(open_brackets(segment) if "(" in segment else segment, home)
    ]
    # Beside Sydney and Wollongong, Newcastle is the one in Australia.
    countries = {place.country for place in places if place.country}
    if len(countries) == 1:
        nearby = [[(next(iter(countries)), None)]]
        places = [
            place if place.country or not place.city else resolve(place.city, list(place.towns), nearby) or place
            for place in places
        ]
    return tuple(dict.fromkeys(places))


@lru_cache(maxsize=4096)
def parse_job_locations(location: str) -> tuple[JobLocation, ...]:
    return tuple(dict.fromkeys(
        JobLocation(country_name(place.country), place.city, place.remote) for place in read_places(location)
    ))


@lru_cache(maxsize=512)
def suggest_locations(query: str) -> list[str]:
    """Suggest only choices the scan can resolve to the displayed place."""
    name, _, qualifier = place_key(query.strip()).partition(",")
    name, qualifier = town_key(name), qualifier.strip()
    if not name:
        return []
    world = geography()
    suggestions = []
    if not qualifier:
        if "remote".startswith(name):
            suggestions.append("Remote")
        states = [Place(country, code) for country, names in REGION_NAMES.items() for code in names]
        suggestions.extend(describe(place) for place in states if place.state.casefold() == name)
        if code := country_code(name):
            suggestions.append(world.countries[code])
        suggestions.extend(world.countries[code] for key, code in world.country_codes.items() if key.startswith(name))
        suggestions.extend(
            describe(place) for place in states if place_key(REGION_NAMES[place.country][place.state]).startswith(name)
        )
    if len(name) >= 2:
        matches = []
        for key, towns in world.towns.items():
            if key.startswith(name):
                # Most sources are Australian. Names in other languages only count when they are typed in full.
                matches.extend(
                    (key != name, -town.population * (10 if town.country == "AU" else 1), town) for town in towns
                    if key == name or key == town_key(town.name)
                )
        for _, _, town in sorted(matches, key=lambda match: match[:2]):
            country = world.countries[town.country]
            state = town.state if town.country in REGION_NAMES or town.country == "US" else ""
            if qualifier and not (
                place_key(country).startswith(qualifier) or country_code(qualifier) == town.country
                or (town.country, state) in world.states.get(qualifier, ())
            ):
                continue
            place = Place(town.country, town.state, town.name, towns=(town,))
            for label in (describe(place), f"{town.name}, {state}, {country}"):
                found = read_places(label)
                # A region is listed at each of its main towns.
                if len(found) == 1 and town in found[0].towns and {other[:3] for other in found[0].towns} == {town[:3]}:
                    suggestions.append(label)
                    break
            if len(set(suggestions)) >= 12:
                break
    return list(dict.fromkeys(suggestions))[:12]
