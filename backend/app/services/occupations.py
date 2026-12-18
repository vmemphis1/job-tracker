"""Local title lookup. Source: ABS OSCA 2024 v1.0, © Commonwealth of Australia, CC BY 4.0.
See README for the original workbook, attribution and modifications.
"""
import json
from functools import lru_cache
from pathlib import Path

from app.services.scan_search import role_phrase, search_phrase

# Fields of study and common recruitment terms that don't have a single OSCA code.
FIELDS = {
    "Nursing": ["Nurse", "Registered Nurse", "RN"],
    "Teaching": ["Teacher", "School Teacher", "Classroom Teacher"],
    "Law": ["Solicitor", "Lawyer", "Legal Graduate", "Law Clerk", "Legal Trainee"],
    "Marketing": ["Marketing Coordinator", "Brand Coordinator", "Marketing Assistant"],
    "Accounting": ["Accountant"],
    "Finance": ["Financial Analyst", "Banking Graduate"],
    "Physiotherapy": ["Physiotherapist"],
    "Pharmacy": ["Pharmacist"],
    "Psychology": ["Psychologist"],
    "Architecture": ["Architect"],
    "Social Work": ["Social Worker"],
    "Human Resources": ["HR Coordinator", "HR Officer"],
}
ALIASES = [
    ["Registered Nurse", "RN", "Staff Nurse"],
    ["Solicitor", "Lawyer"],
    ["Primary Teacher", "Primary School Teacher", "Teacher Primary"],
    ["Secondary Teacher", "Secondary School Teacher", "Teacher Secondary"],
    ["Civil Engineer", "Civil Design Engineer", "Engineer Civil"],
    ["Mechanical Engineer", "Mechanical Design Engineer", "Engineer Mechanical"],
    ["Electrical Engineer", "Electrical Design Engineer", "Engineer Electrical"],
]
RELATED = {
    "Solicitor": ["Paralegal", "Law Clerk", "Legal Assistant"],
    "Law": ["Paralegal", "Legal Assistant"],
    "Civil Engineer": ["Structural Engineer", "Site Engineer"],
    "Marketing": ["Communications Coordinator", "Social Media Coordinator"],
    "Teaching": ["Educator", "Teaching Assistant"],
    "Nursing": ["Assistant in Nursing", "Nursing Assistant"],
}


@lru_cache(maxsize=1)
def index():
    groups = json.loads((Path(__file__).parent.parent / "osca.json").read_text(encoding="utf-8"))
    equivalents: dict[str, set[str]] = {}
    related: dict[str, set[str]] = {}
    suggestions = set(FIELDS)

    def register(names, specialties=()):
        suggestions.update(names)
        suggestions.update(specialties)
        for name in names:
            key = role_phrase(name)
            equivalents.setdefault(key, set()).update(names)
            related.setdefault(key, set()).update(specialties)

    for group in groups.values():
        register(group["titles"], group["specialisations"])
    for names in ALIASES:
        register(names)
    for name, alternatives in FIELDS.items():
        equivalents.setdefault(role_phrase(name), set()).update(alternatives)
    for name, alternatives in RELATED.items():
        related.setdefault(role_phrase(name), set()).update(alternatives)
    return equivalents, related, sorted(suggestions, key=str.casefold)


def expand_roles(roles: list[str], include_related: bool) -> list[str]:
    equivalents, related, _ = index()
    terms = set()
    for role in roles:
        key = role_phrase(role)
        names = equivalents.get(key, set()) | {role}
        terms.update(names)
        if include_related:
            for name in names:
                terms.update(related.get(role_phrase(name), set()))
    return list(dict.fromkeys([*roles, *sorted(terms, key=str.casefold)]))


def suggest_roles(query: str) -> list[str]:
    phrase = search_phrase(query)
    if not phrase:
        return list(FIELDS)[:8]
    matches = [name for name in index()[2] if phrase in search_phrase(name)]
    return sorted(matches, key=lambda name: (not search_phrase(name).startswith(phrase), len(name)))[:12]
