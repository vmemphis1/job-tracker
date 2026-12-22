from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.job_locations import Place, distance, geography, parse_job_locations, place_key, reach, read_places


def search_phrase(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:\+\+|#)?", place_key(text)))


def covers(target: Place, place: Place, broad: bool = False) -> bool:
    """Whether a posting is where the search looks: close to a town, or anywhere in a state or country.

    A broad comparison also accepts an ad that only names the state or the country.
    """
    countries = {place.country} if place.country else {town.country for town in place.towns}
    if target.country and target.country not in countries:
        return False
    if target.remote:
        return place.remote
    if place.remote and not place.city and place.state in (None, target.state):
        # Remote work within the country can be done from here.
        return bool(place.country) and place.country in {target.country, *(town.country for town in target.towns)}
    if broad and place == Place(target.country):
        return True
    if not target.city:
        return target.state in (None, place.state, *(town.state for town in place.towns))
    if target.towns and place.towns:
        return any(town.country == other.country and distance(town, other) <= reach(town)
                   for town in target.towns for other in place.towns)
    if place.city and place_key(place.city) == place_key(target.city):
        return None in (place.state, target.state) or place.state == target.state
    if not broad or not place.state or target.country != place.country:
        return False
    if not place.city:
        return any(town.state == place.state for town in target.towns)
    # Even small Australian towns are listed, so an unknown name is most often a suburb or an address in the capital.
    capital = geography().largest.get((place.country, place.state))
    return place.country == "AU" and bool(capital) and any(distance(town, capital) <= reach(capital) for town in target.towns)


def matches_location(location: str, query: str, broad: bool = False) -> bool:
    """Compare a posting with a search. A broad comparison also accepts ads that name no town."""
    places = read_places(location)
    if any(covers(target, place, broad) for target in read_places(query) for place in places):
        return True
    phrase = search_phrase(query)
    return bool(phrase) and any(f" {phrase} " in f" {search_phrase(segment)} " for segment in re.split(r"[;|/\n]", location))


CURRENCY_MARKS = {"A$": "AUD", "AU$": "AUD", "US$": "USD", "C$": "CAD", "CA$": "CAD", "NZ$": "NZD",
                  "S$": "SGD", "SG$": "SGD", "£": "GBP", "€": "EUR", "₹": "INR"}
LOCAL_CURRENCIES = {"Australia": "AUD", "United States": "USD", "United Kingdom": "GBP", "Canada": "CAD",
                    "New Zealand": "NZD", "Singapore": "SGD", "Ireland": "EUR", "Germany": "EUR",
                    "France": "EUR", "The Netherlands": "EUR", "Belgium": "EUR", "Austria": "EUR",
                    "Spain": "EUR", "Italy": "EUR", "India": "INR"}
CURRENCY_CODES = r"(?<![A-Za-z])(?:AUD|USD|GBP|EUR|CAD|NZD|SGD|INR)(?![A-Za-z])"
CURRENCY = CURRENCY_CODES + "|" + "|".join(re.escape(mark) for mark in CURRENCY_MARKS) + r"|\$"
CURRENCY_HINTS = ("$", "£", "€", "₹", "AUD", "USD", "GBP", "EUR", "CAD", "NZD", "SGD", "INR")
AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d{2,8})(?:\.\d{1,2})?\s*k?"
PAY_BAND = re.compile(
    rf"(?<![\w,.])(?P<currency>{CURRENCY})?\s*\$?\s*(?P<lower>{AMOUNT})"
    rf"(?:\s*(?:[-–—]|to)\s*(?P<upper_currency>{CURRENCY})?\s*\$?\s*(?P<upper>{AMOUNT}))?"
    rf"(?:\s*(?P<suffix>{CURRENCY_CODES}))?(?!\w|[,.]\d)",
    re.I,
)
PAY_CONTEXT = re.compile(r"\b(?:salary|base pay|base compensation|pay range|annual compensation)\b", re.I)
ANNUAL = re.compile(r"^\s*(?:/\s*(?:year|yr|annum)|per (?:year|annum)|a year|annually|annual\b|p\.?a\b)", re.I)
OTHER_PERIOD = re.compile(r"^\s*(?:(?:/\s*|per\s+|an?\s+)(?:h(?:r|our)?|d(?:ay)?|w(?:k|eek)?|mo(?:nth)?)\b|hourly\b)", re.I)


@dataclass(frozen=True)
class AnnualPay:
    currency: str
    upper: float
    label: str


def annual_pay_ranges(text: str, location: str, *, compensation_field: bool = False) -> Iterator[AnnualPay]:
    capitals = text.upper()
    if not any(hint in capitals for hint in CURRENCY_HINTS):
        return  # Most ads name no pay, and this is much quicker than looking for an amount.
    text = re.sub(r"(?<=\d)[.\u00a0\u202f ](?=\d{3}\b)", ",", text)
    countries = {place.country for place in parse_job_locations(location)}
    local_currency = LOCAL_CURRENCIES.get(next(iter(countries)) or "") if len(countries) == 1 else None
    for match in PAY_BAND.finditer(text):
        lower, upper = match["lower"], match["upper"]
        marks = {value.upper() for value in (match["currency"], match["upper_currency"], match["suffix"]) if value}
        if not marks:
            continue
        currencies = {CURRENCY_MARKS.get(mark, mark) for mark in marks if mark != "$"}
        if not currencies and local_currency:
            currencies.add(local_currency)
        before = text[max(0, match.start() - 55):match.start()]
        after = text[match.end():match.end() + 30]
        if len(currencies) != 1 or OTHER_PERIOD.match(after) or re.search(r"\bhourly(?:\s+\w+){0,2}\s*[:=]?\s*$", before, re.I):
            continue
        if not (compensation_field or PAY_CONTEXT.search(before) or ANNUAL.match(after)):
            continue
        amount = (upper or lower).strip().lower()
        scale = 1000 if amount.endswith("k") or (upper and lower.strip().lower().endswith("k") and len(amount) <= 3) else 1
        value = float(amount.removesuffix("k").replace(",", "")) * scale
        if value >= 10_000:
            yield AnnualPay(currencies.pop(), value, match.group().strip())
