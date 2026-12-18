"""Read application windows from official graduate program announcements."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re

import httpx

from app.services.board_http import UA_HEADERS, strip_html


@dataclass(frozen=True)
class Program:
    company: str
    program: str
    location: str
    link: str
    fields: str = ""
    forecast: bool = False
    pathway: bool = False
    after: str = ""
    before: str = ""


# Stable landing pages and search terms only. All intake dates and states come from live notices.
DIRECTORY = "https://content.apsjobs.gov.au/career-pathways/graduate-programs"
QUEENSLAND = "https://www.qld.gov.au/jobs/graduates/graduate-programs"
COMMERCE = "https://commercetracker.com.au/programs/type/graduate"
COMPANY_PREFIX = "https://commercetracker.com.au/companies/"
SOURCE_FILE = Path(__file__).resolve().parents[1] / "program_sources.json"
PAGES = (
    Program("Queensland Government", "Digital Graduate Program", "Brisbane, Australia",
            "https://www.qld.gov.au/jobs/career/digital-careers/digital-jobs/digital-graduate-program/about",
            "Software engineering, AI engineering, data science, digital technology, IT"),
    Program("Queensland Government", "Future Leaders Graduate Program", "Brisbane, Australia",
            "https://www.qld.gov.au/jobs/graduates/graduate-programs/future-leaders/our-selection-process", "Public policy, policy officer, policy analyst"),
    Program("Telstra", "Graduate Program", "Australia",
            "https://www.telstra.com.au/careers/students-and-graduates/telstra-graduate-program", "Software engineering, network engineering, cybersecurity"),
    Program("Commonwealth Bank", "Technology & AI Graduate Program",
            "Sydney, Australia; Melbourne, Australia; Adelaide, Australia; Perth, Australia",
            "https://www.commbank.com.au/about-us/careers/graduate-intern-programs/technology.html", "Software engineering, data science, AI engineering"),
    Program("NAB", "Graduate Program", "Australia",
            "https://www.nab.com.au/about-us/careers/early-careers/graduate-careers", "Banking, finance, marketing, technology"),
    Program("Victorian Government", "Graduate Program", "Melbourne, Australia",
            "https://www.vic.gov.au/victorian-government-graduate-program", "Data analytics, public policy, accounting, economics"),
    Program("Audit Office of New South Wales", "Graduate Program", "Sydney, Australia",
            "https://www.audit.nsw.gov.au/work-with-us/graduate-program/apply-for-our-graduate-program", "Accounting, auditing"),
    Program("NSW Health", "GradStart", "New South Wales, Australia",
            "https://www.health.nsw.gov.au/nursing/employment/gradstart/Pages/application.aspx", "Registered nurse, midwife, nursing"),
    Program("Teach For Australia", "Leadership Development Program", "Australia",
            "https://teachforaustralia.org/our-programs/leadership-development-program/", "Teaching, secondary school teacher"),
    Program("NHS", "Graduate Management Training Scheme", "United Kingdom",
            "https://graduates.nhs.uk/apply-1/", "Management, health informatics, human resources, finance"),
    *(Program(**item) for item in json.loads(SOURCE_FILE.read_text(encoding="utf-8"))),
)
STREAMS = {
    "digital-stream": "Software engineering, AI engineering, cybersecurity, developer, IT",
    "data-stream": "Data science, data scientist, data analyst, statistics, machine learning",
    "stem-stream": "Engineering, science, mathematics, software engineering, civil engineering, electrical engineering",
    "legal-stream": "Law, solicitor, lawyer",
    "human-resource-hr-stream": "Human resources",
    "accounting-and-financial-management-stream": "Accounting, finance",
}


def page(url: str) -> str:
    # Only fetch code-owned sources. Never follow a URL supplied by a watchlist entry or a remote page.
    if (url not in (DIRECTORY, QUEENSLAND, COMMERCE) and not any(url == p.link for p in PAGES)
            and not re.fullmatch(re.escape(QUEENSLAND) + r"\?result_\d+_result_page=\d{1,2}", url)):
        raise ValueError("Unsupported program page")
    try:
        response = httpx.get(url, headers=UA_HEADERS, timeout=10, follow_redirects=False)
    except httpx.ConnectError:
        # A brief DNS or connection failure shouldn't remove an entire directory.
        response = httpx.get(url, headers=UA_HEADERS, timeout=10, follow_redirects=False)
    response.raise_for_status()
    return response.text


def visible_text(markup: str) -> str:
    cleaned = re.sub(r"<!--.*?-->|<(script|style|nav|footer)\b[^>]*>.*?</\1>", " ", markup, flags=re.I | re.S)
    return strip_html(cleaned).replace("\u200b", "").replace("’", "'")


def notice_text(source: Program, markup: str) -> str:
    text = visible_text(markup)
    # Mixed pages may advertise an unrelated clerkship or different office.
    if source.after:
        _, marker, tail = text.partition(source.after)
        if not marker:
            raise ValueError("Missing program section")
        text = marker + tail
    if source.before:
        text, marker, _ = text.partition(source.before)
        if not marker:
            raise ValueError("Missing program boundary")
    return text


def streams(markup: str) -> list[tuple[Program, str]]:
    programs = []
    for card in re.findall(r"<article\b[^>]*>((?:(?!<article\b).)*?)</article>", markup, re.I | re.S):
        title = re.search(r"<h3\b[^>]*>(.*?)</h3>", card, re.I | re.S)
        path = re.search(r'''href=["'](?:https://content\.apsjobs\.gov\.au)?/career-pathways/graduate-programs/([a-z0-9-]+)/?["']''', card)
        if title and path:
            slug = path[1]
            program = Program("Australian Government", visible_text(title[1]), "Australia",
                              f"{DIRECTORY}/{slug}", STREAMS.get(slug, ""))
            programs.append((program, visible_text(card)))
    if not programs:
        raise ValueError("Program directory unavailable")
    return programs


@dataclass(frozen=True)
class Window:
    opened: bool
    opens: date | None = None
    closes: date | None = None
    previous: date | None = None


_MONTH = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
_DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})[,]?\s+(20\d\d)\b", re.I)
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_SUBJECT = r"\bapplications?(?:\s+(?:for|to)\s+[^.!?;:]{1,85}?)?"
_OPEN = re.compile(_SUBJECT + r"\s+(?:(?:are|is)\s+(?:now |currently )?open\b|now open\b|open (?:now|until)\b)", re.I)
_CLOSED = re.compile(_SUBJECT + r"\s+(?:(?:are|have|has|is)\s+)?(?:now |currently )?(?:closed|not (?:yet )?open)\b"
                     r"|\b(?:program(?:me)?|intake(?: for \d{4} entry)?) (?:is|has) (?:now )?closed\b", re.I)
_UPCOMING = re.compile(_SUBJECT + r"\s+(?:will|due to|set to) (?:re)?open\b|applications? (?:opening soon|open soon)\b", re.I)
_TIMING = re.compile(_SUBJECT + r"\s+(?:will |are |have )?(?P<event>(?:re)?open(?:s|ing|ed)?|clos(?:e[sd]?|ing))\b", re.I)
_INTEREST = re.compile(
    r"\b(?:register your interest|sign up now)\b.{0,95}\b(?:when (?:applications|[^.]{1,48}graduate program) open|in (?:our|the) graduate program)"
    r"|\bexpressions? of interest (?:for [^.]{0,45}grad(?:uate)? program|[-–—] graduate [^.]{1,45}program)"
    r"|\bno matching jobs\s+connect with us to stay up to date on new openings\b", re.I,
)


def application_window(text: str, today: date) -> Window | None:
    """Unknown evidence must never create an opening or overwrite a known status."""
    text = re.sub(r"\bdeadline for applications is\b|\bentries close\b", "Applications close", text, flags=re.I)
    text = re.sub(rf"\b({_MONTH}) (\d{{1,2}}),? (20\d\d)\b", r"\2 \1 \3", text, flags=re.I)
    starts, ends = [], []
    for match in _TIMING.finditer(text):
        # Only associate dates immediately following the application label, never program start dates.
        tail = text[match.end():match.end() + 78]
        value = _DATE.search(tail)
        month = re.match(rf"[\s:,-]*(?:in )?({_MONTH}) (20\d\d)\b", tail, re.I)
        if month and not match["event"].lower().startswith("clos"):
            if (int(month[2]), _MONTHS.index(month[1][:3].lower()) + 1) > (today.year, today.month):
                # A month alone is not a confirmed day, even when the site says "now open".
                return Window(False)
        if not value or not re.fullmatch(
            r"[\s:,-]*(?:(?:on|from|at|by|until|[a-z]+day|\d{1,2}(?::\d\d)?\s*[ap]m|a[ecw][sd]?t)[\s,]+)*",
            tail[:value.start()], re.I,
        ):
            continue
        try:
            dt = date(int(value[3]), _MONTHS.index(value[2][:3].lower()) + 1, int(value[1]))
        except ValueError:
            continue
        is_end = match["event"].lower().startswith("clos") or re.match(r"\s*until\b", tail, re.I)
        (ends if is_end else starts).append(dt)

    future = min((d for d in starts if d > today), default=None)
    past = max((d for d in starts if d <= today), default=None)
    end = min((d for d in ends if d >= today), default=None)
    closed = any(not re.search(r"\b(?:once|when|after|if)\s+$", text[max(0, m.start()-12):m.start()], re.I)
                 for m in _CLOSED.finditer(text))
    live = any(
        not re.search(r"(?:when|once|whether|if|until|before|while|know when)\s+(?:the )?$",
                      text[max(0, m.start()-22):m.start()], re.I)
        and not re.match(r"\s+to\b", text[m.end():], re.I)
        and not re.search(r"\b(?:internship|intern|vacationer|expression of interest)s?\b",
                          text[max(0, m.start()-14):m.end()+28], re.I)
        for m in _OPEN.finditer(text)
    )
    expired = any(d < today and (not past or d >= past) for d in ends)
    if future and not (past and end and past <= today <= end < future):
        return Window(False, opens=future, closes=min((d for d in ends if d >= future), default=None))
    if closed and live:
        return None  # Conflicting notices, e.g. two different intakes.
    if closed or (expired and not end):
        return Window(False, previous=past if past and past < today else None)
    if live or (past and end and past <= today <= end):
        return Window(True, opens=past, closes=end)
    if re.search(r"\bgraduate program applications open: [a-z]+ 20\d\d currently closed\b", text, re.I):
        return Window(False)
    if re.search(r"\bnext intake: commencing in 20\d\d\b", text, re.I) and "send expression of interest" in text.lower():
        return Window(False)
    # A recurring window can rule out the off-season, never establish a live opening.
    season = re.search(rf"applications are accepted between (?:mid-)?({_MONTH}) and (?:mid-)?({_MONTH})\b", text, re.I)
    if season:
        first, last = (_MONTHS.index(part[:3].lower()) + 1 for part in season.groups())
        if (today.month - first) % 12 > (last - first) % 12:
            return Window(False)
    if _UPCOMING.search(text) or _INTEREST.search(text):
        return Window(False, previous=past if past and past < today else None)
    return None

