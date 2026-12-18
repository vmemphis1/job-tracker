"""Match fields of study and career pathways without changing job-ad title searches."""
from functools import lru_cache
import re

from app.job_locations import parse_job_locations
from app.services import occupations, program_directories as directories, programs
from app.services.scan_search import matches_location, role_phrase
from app.services.scanner import CompiledScanFilters

# Programs often use a qualification or a discipline in place of an occupation.
# Only group titles which identify the same discipline. Adjacent fields are opt-in.
FIELDS = {
    **occupations.FIELDS,
    "Teaching": [*occupations.FIELDS["Teaching"], "Graduate Teacher", "School Teaching"],
    "Law": [*occupations.FIELDS["Law"], "Legal Practice", "Graduate Solicitor"],
    "Marketing": [*occupations.FIELDS["Marketing"], "Marketing Specialist", "Brand Marketing"],
    "Midwifery": ["Midwife", "Registered Midwife"],
    "Occupational Therapy": ["Occupational Therapist"],
    "Speech Pathology": ["Speech Pathologist", "Speech Therapist"],
    "Dietetics": ["Dietitian"],
    "Podiatry": ["Podiatrist"],
    "Paramedicine": ["Paramedic"],
    "Medicine": ["Medical Practitioner", "Medical Officer", "Junior Doctor", "Medical Intern", "Doctor"],
    "Dentistry": ["Dentist"],
    "Veterinary Science": ["Veterinarian"],
    "Economics": ["Economist"],
    "Surveying": ["Surveyor"],
    "Construction Management": ["Construction Manager"],
    "Project Management": ["Project Manager"],
    "Public Relations": ["Public Relations Officer", "PR Coordinator"],
    "Advertising": ["Advertising Specialist", "Media Planner", "Media Buyer"],
    "Environmental Science": ["Environmental Scientist"],
    "Geology": ["Geologist"],
    "Actuarial": ["Actuary", "Actuarial Analyst"],
    "Data Science": ["Data Scientist"],
    "Data Analytics": ["Data Analyst"],
    "Cyber Security": ["Cybersecurity", "Cyber Security Analyst"],
    "Business Analysis": ["Business Analyst"],
    "Logistics": ["Logistician", "Logistics Coordinator"],
    "Supply Chain": ["Supply Chain Analyst", "Supply Chain Coordinator"],
    "Property": ["Property Analyst", "Real Estate"],
    "Operations": ["Operations Analyst", "Operations Coordinator"],
    "Management Consulting": ["Management Consultant", "Strategy Consultant"],
    "Consulting": ["Consultant", "Business Consultant"],
    "Information Systems": ["Information Systems Analyst", "Business Systems Analyst"],
    "Procurement": ["Procurement Officer", "Procurement Specialist"],
    "Business Analytics": ["Business Analytics Specialist"],
    "Public Policy": ["Policy Officer", "Policy Analyst"],
    "Design": ["Designer"],
}
RELATED = {
    "software engineer": ["Technology", "Computer Science", "Digital and Data", "Cloud Computing", "Cybersecurity"],
    "integration engineer": ["Technology", "Software", "Computer Science", "Digital and Data"],
    "ai engineer": ["Data Science", "Data Analytics", "Machine Learning", "Artificial Intelligence", "Technology", "Computer Science", "Digital and Data"],
    "data science": ["Data Analytics", "Machine Learning", "Artificial Intelligence", "Digital and Data"],
    "marketing": ["Communications", "Advertising", "Public Relations", "Media Planning"],
    "advertising": ["Marketing", "Communications", "Media Planning"],
    "public relations": ["Communications", "Marketing"],
    "logistics": ["Supply Chain"],
    "supply chain": ["Logistics", "Procurement"],
    "management consulting": ["Management and Strategy", "Consulting", "Management Strategy"],
    "consulting": ["Management Strategy", "Management and Strategy"],
    "business analysis": ["Business Analytics", "Information Systems"],
    "accounting": ["Finance", "Audit"],
    "finance": ["Accounting", "Audit", "Banking"],
    "law": ["Legal Services", "Legal Affairs"],
    "teaching": ["Teacher Education"],
    "nursing": ["Graduate Nurse"],
}


@lru_cache(maxsize=1)
def field_index():
    fields, parents = {}, {}
    for field, names in FIELDS.items():
        group = {role_phrase(name) for name in [field, *names]}
        for term in group:
            fields.setdefault(term, set()).update(group)
    # OSCA also provides the parent occupations of thousands of specialisations.
    for parent, names in occupations.index()[1].items():
        for name in names:
            parents.setdefault(role_phrase(name), set()).add(parent)
    return fields, parents


@lru_cache(maxsize=256)
def terms(roles: tuple[str, ...], related: bool):
    fields, parents = field_index()
    names = [re.sub(r"^(?:graduate|grad|entry[- ]level)\s+", "", name.strip(), flags=re.I) for name in roles]
    direct = {role_phrase(name) for name in occupations.expand_roles(names, False)}
    for term in list(direct):
        direct.update(fields.get(term, ()))
    extra = set()
    if related:
        extra.update(role_phrase(name) for name in occupations.expand_roles(names, True))
        for term in direct:
            extra.update(parents.get(term, ()))
            key = term.strip()
            if key in {"ai", "ml engineer", "ai researcher", "machine learning researcher"}:
                key = "ai engineer"
            if key in {"primary teacher", "secondary teacher", "primary school teacher", "secondary school teacher"}:
                extra.add(" teaching ")
            if key in {"occupational therapy", "physiotherapy", "speech pathology", "podiatry", "dietetics"}:
                extra.add(" allied health ")
            extra.update(role_phrase(name) for name in RELATED.get(key, ()))
    direct.discard("  ")
    return direct, extra - direct


def location_match(filters: CompiledScanFilters, location: str, broad=True) -> bool:
    for query in filters.locations:
        if directories.state_codes(query):
            if location == "Australia":
                if broad:
                    return True
            elif directories.covers(query, location):
                return True
            continue
        if matches_location(location, query):
            return True
        if broad and (directories.covers(location, query) or any(
            not place.remote and place.country == location for place in parse_job_locations(query)
        )):
            return True
    return not filters.locations


def match_kind(filters: CompiledScanFilters, p: programs.Program, text: str, broad=True) -> str | None:
    if not location_match(filters, p.location, broad):
        return None
    if not filters.filters.roles:
        return "direct"
    # Only the text of a scoped directory card is safe to use. A company page
    # can list unrelated intakes, testimonials and ineligible degrees.
    summary = text if p.link.startswith((programs.DIRECTORY + "/", directories.QLD_PREFIX)) else ""
    fields = role_phrase(f"{p.program}. {p.fields}. {summary}")
    direct, extra = terms(tuple(filters.filters.roles), filters.filters.include_related_titles)
    if any(term in fields for term in direct):
        return "direct"
    if any(term in fields for term in extra):
        return "related"
    # A generic engineering stream may cover a specialised engineer, but a
    # different speciality alone (e.g. software for a civil search) cannot.
    if filters.filters.include_related_titles and any(re.search(
        r"\b(?:civil|structural|mechanical|electrical|mining|chemical|mechatronic|environmental|industrial) engineer\b",
        term,
    ) for term in direct):
        if any(role_phrase(field) == " engineer " for field in p.fields.split(",")):
            return "related"
    return None
