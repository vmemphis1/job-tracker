"""Look up other names for an occupation, related jobs and the profession it belongs to.

Official titles come from ABS OSCA 2024 v1.0, © Commonwealth of Australia, CC BY 4.0. See README for the
original workbook, attribution and modifications. Everyday titles are in occupation_terms.py.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.once import once
from app.services.job_titles import PERSON, TERMS, names_another_job, read_title
from app.services.occupation_terms import (
    BEGINNER_JOBS, FIELDS, INDUSTRIES, JOBS, KEYWORDS, OSCA_CATEGORIES, TECHNICAL,
)
from app.services.scan_search import search_phrase

Words = tuple[str, ...]
STARTING_POINTS = ["Nursing", "Teaching", "Trades", "Hospitality", "Retail", "Administration", "Engineering", "IT"]


@dataclass
class Occupations:
    same: dict[Words, list[str]] = field(default_factory=dict)
    related: dict[Words, list[str]] = field(default_factory=dict)
    fields: dict[Words, list[str]] = field(default_factory=dict)
    categories: dict[Words, str] = field(default_factory=dict)
    suggestions: dict[str, str] = field(default_factory=dict)

    def add(self, category: str, names: list[str], kinds: list[str], related: list[str]) -> None:
        for name in names:
            words = read_title(name).words
            self.same.setdefault(words, []).extend([*names, *kinds])
            self.related.setdefault(words, []).extend(related)
        for name in [*names, *kinds]:
            self.categories.setdefault(read_title(name).words, category)
        for name in [*names, *kinds, *related]:
            self.suggestions.setdefault(name, search_phrase(name))


def job_lines() -> Iterator[tuple[str, list[str], list[str], list[str]]]:
    category = ""
    for line in JOBS.splitlines():
        if line.startswith("["):
            category = line.strip("[]")
        elif line:
            line, _, related = line.partition(" > ")
            names, _, kinds = line.partition(": ")
            yield category, *([name.strip() for name in part.split(",") if name.strip()] for part in (names, kinds, related))


def advertised_names(title: str) -> list[str]:
    """Turn "Cafe or Restaurant Manager" and "Sales Assistant (General)" into titles that appear in ads."""
    if title.endswith(" nec"):
        return []
    title = re.sub(r"\s*\((?:General|First Class|Non-ICT|excluding [^)]*)\)", "", title)
    if " or " not in title or "(" in title:
        return [title]
    start, _, end = title.rpartition(" or ")
    first, last = [part.split() for part in start.split(", ")], end.split()
    if PERSON.search(first[-1][-1].casefold()):
        # A Dog Handler or Trainer, but a Butcher or Smallgoods Maker.
        shared = first[-1][:-1] if len(last) == 1 else []
        return [" ".join(words) for words in [*first, [*shared, *last]]]
    return [" ".join(words) for words in [*([*words, *last[1:]] for words in first), last]]


@once
def index() -> Occupations:
    data = Occupations(suggestions={name: search_phrase(name) for name in FIELDS})
    for line in job_lines():
        data.add(*line)
    groups = json.loads((Path(__file__).parent.parent / "osca.json").read_text(encoding="utf-8"))
    for code, group in groups.items():
        category = next((OSCA_CATEGORIES[code[:size]] for size in (4, 3, 2) if code[:size] in OSCA_CATEGORIES), "")
        titles, specialisations = ([name for title in group[key] for name in advertised_names(title)]
                                   for key in ("titles", "specialisations"))
        data.add(category, titles, [], specialisations)
        for name in specialisations:
            data.categories.setdefault(read_title(name).words, category)
    for name, jobs in FIELDS.items():
        data.fields[read_title(name).words] = jobs
    return data


def _other_names(role: str, include_related: bool) -> list[str]:
    data = index()
    role = re.sub(r"\s+(?:jobs?|roles?|positions?|vacanc(?:y|ies)|careers?)$", "", role.strip(), flags=re.I)
    title = read_title(role)
    words, level = title.words, ""
    if words not in data.same and words not in data.fields:
        # "Graduate Registered Nurse" should also find "Graduate Staff Nurse".
        level = "".join(f"{word} " for word in words if word in TERMS)
        words = title.role.words
    names = [name for job in data.fields.get(words, ()) for name in [job, *data.same.get(read_title(job).words, ())]]
    names.extend(data.same.get(words, ()))
    if include_related:
        for name in [role, *names]:
            for job in data.related.get(read_title(name).words if level == "" or name != role else words, ()):
                names = [*names, job, *data.same.get(read_title(job).words, ())]
    return [level + name for name in dict.fromkeys(names)]


@lru_cache(maxsize=64)
def _expanded(roles: Words, include_related: bool) -> Words:
    names = [name for role in roles for name in _other_names(role, include_related)]
    return tuple({name.casefold(): name for name in reversed([*roles, *names])}.values())[::-1]


def expand_roles(roles: Sequence[str], include_related: bool) -> list[str]:
    """The roles searched for, followed by other names for the same jobs, best known first."""
    return list(_expanded(tuple(roles), include_related))


def industry_professions(roles: list[str]) -> set[str]:
    """The professions to include in full, because an industry was searched for rather than a job."""
    names = {read_title(name).words: categories for name, categories in INDUSTRIES.items()}
    return {category for role in roles for category in names.get(read_title(role).words, ())}


@lru_cache(maxsize=8192)
def occupation(title: str) -> Words:
    """The longest occupation name in a title, which is the most specific."""
    categories = index().categories
    version = read_title(title)
    versions = [version] if version.role is version else [version, version.role]
    for size in range(min(len(version.words), 6), 0, -1):
        for each in versions:
            for start in range(len(each.words) - size + 1):
                name = each.words[start:start + size]
                if name in categories and not names_another_job(name, each, start, start + size):
                    return name
    return ()


def profession(title: str) -> str:
    if name := occupation(title):
        return index().categories[name]
    present = read_title(title).present
    return next((category for category, words in KEYWORDS.items() if present & words), "")


SPECIALITIES = {
    "AI Safety & Evals": r"evals?|evaluations?|alignment|ai safety|red[- ]team(?:ing|er)?",
    "Quant & Finance": r"quant|quantitative|trading|trader",
    "Defence & Intel": r"defen[cs]e|security clearance",
}


def infer_track(title: str, sector: str = "") -> str:
    """The category shown for a job. Technical work also takes the employer's speciality into account."""
    track = profession(title)
    if track in ("Science", "Engineering", "Product", "Quant & Finance", *TECHNICAL):
        text = f"{title} {sector}"
        for speciality, pattern in SPECIALITIES.items():
            if re.search(rf"\b(?:{pattern})\b", text, re.I):
                return speciality
        if track == "Science" and re.search(r"\bAI\b", sector):
            return "AI / ML"
    return track or "Other"


@once
def categories() -> list[str]:
    """Every category a job can have."""
    return [*sorted({*index().categories.values(), *SPECIALITIES}), "Other"]


@once
def _beginner_jobs() -> set[Words]:
    data = index()
    return {read_title(name).words for job in BEGINNER_JOBS for name in [job, *data.same[read_title(job).words]]}


def open_to_beginners(title: str) -> bool:
    return occupation(title) in _beginner_jobs()


def suggest_roles(query: str) -> list[str]:
    phrase = search_phrase(query)
    if not phrase:
        return STARTING_POINTS
    common = " ".join(read_title(query).words)
    matches = [
        (not words.startswith(phrase), position, name)
        for position, (name, words) in enumerate(index().suggestions.items())
        if phrase in words or (len(common) > 3 and common in " ".join(read_title(name).words))
    ]
    return [name for *_, name in sorted(matches)][:12]
