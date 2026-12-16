"""Turns raw job board data into clean, searchable fields."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any

# ------------------------------------------------------------------ dates


def utc_now_iso() -> str:
    """Current UTC time with milliseconds, e.g. 2026-01-10T09:00:00.123+00:00 (sorts correctly as text)."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def to_utc_iso(value: Any) -> str | None:
    """Normalises epoch milliseconds or ISO strings (with any offset) to a sortable UTC ISO string."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            dt = datetime.fromtimestamp(float(value) / 1000, tz=timezone.utc)
        else:
            s = str(value).strip().replace("Z", "+00:00")
            if len(s) == 10:
                s += "T00:00:00+00:00"
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


# ------------------------------------------------------------------ HTML -> text

_HEADING_PARA = re.compile(
    r"<(p|div)\b[^>]*>\s*(?:<span[^>]*>\s*)?<(strong|b)\b[^>]*>([^<]{1,120})</\2>\s*(?:</span>\s*)?(?:<br\s*/?>\s*)?</\1>",
    re.I | re.S,
)


def html_to_text(raw: str | None, limit: int = 40000) -> str:
    """Converts job description HTML to plain text with light structure.

    Headings become lines starting with "## " and list items lines starting with "• ". The front end
    renders these as text, so nothing from a job board is ever injected as HTML.
    """
    if not raw:
        return ""
    s = raw
    if "&lt;" in s and "<" not in s:  # Greenhouse escapes its HTML once
        s = html.unescape(s)
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = _HEADING_PARA.sub(lambda m: f"\n\n## {m.group(3)}\n", s)
    s = re.sub(r"(?i)<h[1-6][^>]*>", "\n\n## ", s)
    s = re.sub(r"(?i)</h[1-6]>", "\n", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n• ", s)
    s = re.sub(r"(?i)</?(p|div|ul|ol|li|tr|table|section|article|blockquote)\b[^>]*>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ").replace("\u200b", "")

    return _tidy_lines(s.split("\n"))[:limit]


def _tidy_lines(lines: list[str]) -> str:
    """Collapses whitespace and keeps one blank line between blocks, none after headings or between bullets."""
    out: list[str] = []
    pending_blank = False
    for line in lines:
        line = re.sub(r"\s+", " ", line).strip()
        if line.startswith("## "):
            line = "## " + line[3:].strip().rstrip(":").strip()
        if line in ("•", "##", "-", "## "):
            continue
        if not line:
            pending_blank = bool(out)
            continue
        prev = out[-1] if out else ""
        is_heading = line.startswith("## ")
        if out and (is_heading or (
            pending_blank and not prev.startswith("## ") and not (prev.startswith("• ") and line.startswith("• "))
        )):
            out.append("")
        out.append(line)
        pending_blank = False
    return "\n".join(out).strip()


def plain_text_block(text: str | None) -> str:
    """Tidies text that is already plain (keeps paragraphs)."""
    if not text:
        return ""
    return _tidy_lines(text.replace("\r", "").replace("\xa0", " ").split("\n"))


# ------------------------------------------------------------------ inference

SENIORITY_LEVELS = ("intern", "entry", "mid", "senior", "lead")

_RE_INTERN = re.compile(
    r"\bintern(ship)?s?\b|\bco-?op\b|\bplacement\b|\bvacation(er)?\b|\bsummer (student|analyst|associate|program)|"
    r"\bwork experience\b|\bwerkstudent\b|\bstudent (intern|program|placement|researcher)",
    re.I,
)
_RE_LEAD = re.compile(
    r"(?<!technical )\bstaff\b|\bprincipal\b|\bdistinguished\b|\blead\b|\bhead of\b|\bdirector\b|\bvp\b|\bvice president\b|"
    r"\bchief\b|\bc[tefio]o\b|\b(engineering|senior|group|general|people|team) manager\b|\bmanager,? (engineering|software)\b",
    re.I,
)
_RE_SENIOR = re.compile(r"\bsenior\b|\bsr\b\.?|(?-i:\b(III|IV|V)\b)|\bexpert\b|\barchitect\b|\blevel [3-9]\b", re.I)
_RE_ENTRY = re.compile(
    r"(?<!under)graduate\b|\bgrad\b|\bnew grad|\bentry[- ]level\b|\bjunior\b|\bjr\b\.?|\bearly[- ]career\b|"
    r"\bapprentice|\btrainee\b|\bassociate\b|\bresiden(t|cy)\b|\brotational\b|\b(engineer|developer|analyst|scientist) I\b|"
    r"\blevel 1\b|\bfirst[- ]year\b",
    re.I,
)

_SR_LEVELS = {
    "internship": "intern",
    "entry_level": "entry",
    "associate": "entry",
    "director": "lead",
    "executive": "lead",
}


def infer_seniority(title: str, hint: str = "") -> str:
    if hint in _SR_LEVELS:
        return _SR_LEVELS[hint]
    t = title or ""
    if _RE_INTERN.search(t):
        return "intern"
    if _RE_LEAD.search(t):
        return "lead"
    if _RE_SENIOR.search(t):
        return "senior"
    if _RE_ENTRY.search(t):
        return "entry"
    return "mid"


_RE_REMOTE_TEXT = re.compile(r"\bremote\b|\banywhere\b|\bwork from home\b|\bwfh\b", re.I)
_RE_HYBRID_TEXT = re.compile(r"\bhybrid\b", re.I)
_RE_REMOTE_DESC = re.compile(
    r"\b(fully|100%) remote\b|\bremote[- ](first|friendly|role|position|opportunity)\b|\bthis (role|position) is remote\b|"
    r"\bwork from anywhere\b",
    re.I,
)
_RE_HYBRID_DESC = re.compile(
    r"\bhybrid (role|position|work|working|schedule|model|arrangement)\b|\b\d days? (a|per) week in (the |our )?office\b",
    re.I,
)

_WORKPLACE_VALUES = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
    "on-site": "onsite",
    "on site": "onsite",
    "in office": "onsite",
}


def infer_workplace(structured: str, location: str, title: str, description: str) -> str:
    key = (structured or "").strip().lower()
    if key in _WORKPLACE_VALUES:
        return _WORKPLACE_VALUES[key]
    head = f"{title} {location}"
    if _RE_HYBRID_TEXT.search(head):
        return "hybrid"
    if _RE_REMOTE_TEXT.search(head):
        return "remote"
    desc = (description or "")[:4000]
    if _RE_HYBRID_DESC.search(desc):
        return "hybrid"
    if _RE_REMOTE_DESC.search(desc):
        return "remote"
    return "onsite"


EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "internship", "temporary")

_EMPLOYMENT_MAP = {
    "fulltime": "full_time",
    "full-time": "full_time",
    "full time": "full_time",
    "permanent": "full_time",
    "regular": "full_time",
    "parttime": "part_time",
    "part-time": "part_time",
    "part time": "part_time",
    "casual": "part_time",
    "contract": "contract",
    "contractor": "contract",
    "freelance": "contract",
    "fixed term": "contract",
    "fixed-term": "contract",
    "intern": "internship",
    "internship": "internship",
    "temporary": "temporary",
    "temp": "temporary",
    "seasonal": "temporary",
}


def infer_employment_type(structured: str, title: str, seniority: str) -> str:
    key = (structured or "").strip().lower()
    for k, v in _EMPLOYMENT_MAP.items():
        if key == k or key.startswith(k):
            return v
    if seniority == "intern":
        return "internship"
    t = (title or "").lower()
    if re.search(r"\bcontract(or)?\b|\bfixed[- ]term\b|\bfreelance\b", t):
        return "contract"
    if re.search(r"\bpart[- ]time\b|\bcasual\b", t):
        return "part_time"
    if re.search(r"\btemporary\b|\btemp\b|\bseasonal\b", t):
        return "temporary"
    return "full_time"


_CUR = r"(?:A\$|AU\$|AUD\s?|US\$|USD\s?|C\$|CA\$|CAD\s?|NZ\$|NZD\s?|S\$|SGD\s?|HK\$|£|€|\$|GBP\s?|EUR\s?)"
_NUM = r"\d{1,3}(?:[,.]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?\s?[kK]\b|\d{4,7}(?:\.\d+)?|\d{1,3}(?:\.\d{1,2})?"
_RE_SALARY = re.compile(
    rf"({_CUR}\s?(?:{_NUM}))\s*(?:-|–|—|to)\s*({_CUR}?\s?(?:{_NUM}))(\s?(?:USD|AUD|GBP|EUR|CAD|NZD|SGD))?"
    rf"(\s*(?:per|/|an?)\s*(?:year|yr|annum|hour|hr|day|month))?",
    re.I,
)


def extract_salary(description: str) -> str:
    """Finds a pay range such as "$120,000 – $150,000 USD" in a description."""
    if not description:
        return ""
    for m in _RE_SALARY.finditer(description):
        text = re.sub(r"\s+", " ", m.group(0)).strip()
        digits = re.sub(r"[^\d]", "", m.group(1))
        has_k = bool(re.search(r"\d\s?[kK]\b", m.group(1)))
        hourly = bool(m.group(4) and re.search(r"hour|hr|day", m.group(4), re.I))
        if has_k or hourly or len(digits) >= 4:
            return text[:80]
    return ""


def format_lever_salary(salary_range: dict[str, Any] | None) -> str:
    if not salary_range:
        return ""
    lo, hi = salary_range.get("min"), salary_range.get("max")
    cur = salary_range.get("currency") or ""
    interval = (salary_range.get("interval") or "").replace("per-", "per ").replace("-", " ")
    if not lo and not hi:
        return ""

    def fmt(n: Any) -> str:
        try:
            return f"{int(n):,}"
        except (TypeError, ValueError):
            return str(n)

    amount = f"{fmt(lo)} – {fmt(hi)}" if lo and hi and lo != hi else fmt(lo or hi)
    return " ".join(x for x in (cur, amount, interval) if x).strip()


_RE_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:[-–to]+\s*\d{1,2}\s*\+?\s*)?years?", re.I)
_RE_YEARS_AFTER = re.compile(
    r"^\+?\s*(of\s+)?([\w/&-]+\s+){0,3}?(experience|building|working|developing|designing|"
    r"shipping|writing|programming|coding|engineering|professional|industry|hands-on|"
    r"in\b|with\b|as\b|at\b)",
    re.I,
)


def years_required(desc: str | None) -> int | None:
    """The smallest "N+ years of experience" ask in a description, if any."""
    if not desc:
        return None
    best: int | None = None
    for m in _RE_YEARS.finditer(desc):
        tail = desc[m.end(): m.end() + 60]
        if re.match(r"^\s*(ago|old)\b", tail, re.I):
            continue
        ctx = desc[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" not in ctx and not _RE_YEARS_AFTER.match(tail):
            continue
        n = int(m.group(1))
        if 0 < n <= 20:
            best = n if best is None else min(best, n)
    return best


def enrich(p: dict[str, Any]) -> dict[str, Any]:
    """Fills the inferred fields of a normalised posting in place."""
    desc = p.get("description") or ""
    p["seniority"] = infer_seniority(p["title"], p.get("seniority_hint", ""))
    p["workplace"] = infer_workplace(p.get("workplace", ""), p.get("location", ""), p["title"], desc)
    p["employment_type"] = infer_employment_type(p.get("employment_type", ""), p["title"], p["seniority"])
    if not p.get("salary"):
        p["salary"] = extract_salary(desc)
    p["years_required"] = years_required(desc) if desc else None
    return p
