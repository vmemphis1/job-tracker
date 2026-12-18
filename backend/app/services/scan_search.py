from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.job_locations import location_groups, parse_job_locations, place_key


def search_phrase(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:\+\+|#)?", place_key(text)))


def matches_location(location: str, query: str) -> bool:
    requested = parse_job_locations(query)
    if requested and any(
        (not target.country or target.country == place.country)
        and (not target.city or target.city == place.city)
        and (not target.remote or place.remote)
        for target in requested for place in parse_job_locations(location)
    ):
        return True
    phrase = search_phrase(query)
    return bool(phrase) and any(
        f" {phrase} " in f" {search_phrase(' '.join(parts))} "
        for parts in location_groups(location)
    )


# Normalize both sides. Keep word boundaries, so e.g. "AI" never matches "retail".
ROLE_VARIANTS = (
    (r"artificial intelligence", "ai"),
    (r"machine learning", "ml"),
    (r"front end", "frontend"),
    (r"back end", "backend"),
    (r"full stack", "fullstack"),
    (r"grads?|graduates?", "graduate"),
    (r"engineers?|engineering", "engineer"),
    (r"developers?|development", "developer"),
    (r"(analyst|scientist|researcher|designer|accountant|consultant|manager|nurse|teacher|lawyer|solicitor|officer|coordinator|pharmacist|architect)s", r"\1"),
    (r"software developer(?: engineer)?|swe|sde|engineer software", "software engineer"),
    (r"ai developer", "ai engineer"),
    (r"ai ml engineer|ml ai engineer", "ai engineer ml engineer"),
)
ROLE_PATTERNS = [(re.compile(rf"\b(?:{pattern})\b"), replacement) for pattern, replacement in ROLE_VARIANTS]


def role_phrase(text: str) -> str:
    phrase = search_phrase(text)
    for pattern, replacement in ROLE_PATTERNS:
        phrase = pattern.sub(replacement, phrase)
    return f" {phrase} "


GRADUATE_TITLE = re.compile(
    r"\b(?:grad(?:uate)?s?|university (?:hire|recruit)|campus hire|class of 20\d\d)\b", re.I,
)
GRADUATE_AD = re.compile(
    r"\b(?:(?:recent|new|fresh)[- ](?:\w+ ){0,2}grad(?:uate)?s?|"
    r"grad(?:uate)? (?:program(?:me)?|intake|scheme|role|position|opportunit(?:y|ies)|cohort)s?|"
    r"graduates? (?:are )?(?:welcome|encouraged|invited)|recently graduated|"
    r"(?:graduating|graduation date) (?:in |between |by |of )?(?:\w+ )?20\d\d)\b", re.I,
)
PROGRAM_TITLE = re.compile(
    r"\b(?:grad(?:uate)?s? (?:program(?:me)?|scheme|intake|cohort|opportunit(?:y|ies)|rotations?)s?|"
    r"(?:technology|tech|digital|engineering|it) grad(?:uate)?s?)\b", re.I,
)
ENTRY_LEVEL = re.compile(
    r"\b(?:entry[\s‐‑–—-]*level|early[\s‐‑–—-]+careers?|junior|jr|level 1|engineer i|no (?:prior )?experience required|"
    r"newly (?:qualified|registered|admitted|admitted to practice)|beginning teacher|transition to practice|"
    r"trainee|first[- ]year (?:teacher|solicitor|nurse)|pre[- ]registration pharmacist|0 ?[-–] ?2 years?)\b", re.I,
)
SENIOR_TITLE = re.compile(r"\b(?:senior|sr\.?|staff (?:engineer|scientist|developer|designer)|principal|lead|director|head of|chief|mid[- ]level|experienced|manager|specialist nurse|nurse practitioner)\b", re.I)


def title_phrases(title: str) -> set[str]:
    # Keep explicit searches for a level intact, and also match titles such as
    # "Software (New Grad) Engineer" and "Graduate – Software Engineer".
    normalized = search_phrase(title)
    role = re.sub(r"\b(?:new grad(?:uate)?|grad(?:uate)?|entry ?level|junior|jr)\b", " ", normalized)
    return {f" {normalized} ", role_phrase(title), role_phrase(role)}


def matching_experience(experience: str, title: str, description: str, years: int | None, senior: bool,
                        include_unknown: bool = False, label: str = "") -> bool:
    if experience == "any":
        return True
    graduate_title = bool(GRADUATE_TITLE.search(title))
    entry_title = bool(ENTRY_LEVEL.search(title))
    graduate = graduate_title or bool(GRADUATE_AD.search(description) or GRADUATE_TITLE.search(label))
    entry = entry_title or bool(ENTRY_LEVEL.search(description) or ENTRY_LEVEL.search(label))
    internship = bool(re.search(r"\b(?:intern(?:ship)?s?|vacationer|undergraduate|penultimate|student (?:nurse|teacher|placement))\b",
                                f"{title} {label}", re.I))
    experienced = years > 2 if years is not None else senior and not (graduate_title or entry_title)
    unknown = years is None and not (experienced or graduate or entry or internship)
    if unknown:
        return include_unknown
    if experience == "experienced":
        return experienced
    if experienced or (senior and not (graduate_title or entry_title)) or (internship and not graduate_title):
        return False
    return graduate or (experience == "entry_level" and (years is not None or entry))


CURRENCY_MARKS = {"A$": "AUD", "AU$": "AUD", "US$": "USD", "C$": "CAD", "CA$": "CAD", "NZ$": "NZD",
                  "S$": "SGD", "SG$": "SGD", "£": "GBP", "€": "EUR", "₹": "INR"}
LOCAL_CURRENCIES = {"Australia": "AUD", "United States": "USD", "United Kingdom": "GBP", "Canada": "CAD",
                    "New Zealand": "NZD", "Singapore": "SGD", "Ireland": "EUR", "Germany": "EUR",
                    "France": "EUR", "Netherlands": "EUR", "India": "INR"}
CURRENCY_CODES = r"(?<![A-Za-z])(?:AUD|USD|GBP|EUR|CAD|NZD|SGD|INR)(?![A-Za-z])"
CURRENCY = CURRENCY_CODES + "|" + "|".join(re.escape(mark) for mark in CURRENCY_MARKS) + r"|\$"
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
