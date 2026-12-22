"""Searches should work as well for a nurse, a chef or an electrician as they do for a software engineer."""
import pytest

from app.schemas import ScanFilters
from app.services import occupations
from app.services.experience import senior_title, years_required
from app.services.job_titles import role_phrase
from app.services.scanner import CompiledScanFilters


@pytest.mark.parametrize("search, same_job, other_jobs", [
    ("Registered Nurse", ["Mental Health RN", "Nurse - Registered (Casual)", "Orthopaedic Registered Nurses"],
     ["Enrolled Nurse", "Veterinary Nurse", "Dental Nurse"]),
    ("Doctor", ["GP - VR", "Resident Medical Officer"], ["Doctor's Receptionist"]),
    ("Occupational Therapist", ["Paediatric OT", "OT - Community"], ["OT Cyber Security Analyst"]),
    ("Veterinarian", ["Vet - Small Animal"], ["Vet Nurse", "VET Trainer and Assessor"]),
    ("Aged Care Worker", ["PCA - Residential Aged Care", "AIN - Night Shift", "Personal Care Assistant"], ["Child Care Worker"]),
    ("Childcare", ["Cert III Early Childhood Educator", "Child Care Educator"], ["Aged Care Worker"]),
    ("Teacher", ["Relief Teachers", "Secondary Mathematics Teacher"], ["Teacher Aide", "Teachers Assistant"]),
    ("Mechanic", ["Automotive Technician", "Heavy Vehicle Technician"], ["Mechanical Engineer"]),
    ("Boilermaker", ["Boiler Maker", "Welder Fabricator"], ["Boiler Attendant"]),
    ("Truck Driver", ["MC Driver", "HC Driver - Night Shift"], ["HR Advisor", "Taxi Driver"]),
    ("Warehouse", ["Storeman", "Picker/Packer"], ["Data Warehouse Developer"]),
    ("Waiter", ["Wait Staff", "F&B Attendant"], ["Weighter"]),
    ("Admin", ["Administrative Assistant", "Office Administrator"], ["Systems Administrator", "IT Services Administrator"]),
    ("Human Resources", ["HR Advisor", "People & Culture Coordinator"], ["HR Truck Driver"]),
    ("Project Manager", ["Manager, Projects", "IT Project Manager"], ["Project Finance Manager", "Product Manager"]),
    ("Business Analyst", ["Claims Business Analyst", "Business Systems Analyst"],
     ["Analyst - Business Bank", "Business Continuity & Operational Risk Analyst"]),
    ("Civil Engineer", ["Graduate Engineer, Civil", "Civil / Structural Engineer", "Engineer - Civil Infrastructure"],
     ["Structural Engineer", "Software Engineer"]),
    ("Architect", ["Project Architect"], ["Solution Architect", "Cloud Architect"]),
    ("Developer", ["Software Developer", "Web Developers"], ["Business Developer", "Property Developer"]),
    ("Work Health and Safety Advisor", ["HSE Advisor", "OHS Specialist"], ["AI Safety Researcher"]),
    # An industry finds every job in it.
    ("Trades", ["Locksmith", "Field Service Technician", "Carpenters"], ["Business Analyst"]),
    ("Hospitality", ["Commis Chef", "Guest Experience Expert"], ["Hospital Scientist"]),
])
def test_other_names_for_the_same_job(search, same_job, other_jobs):
    compiled = CompiledScanFilters(ScanFilters(roles=[search]))
    for title in same_job:
        assert compiled.matches_role({"title": title}), title
    for title in other_jobs:
        assert not compiled.matches_role({"title": title}), title


def test_a_specific_search_stays_specific():
    assert CompiledScanFilters(ScanFilters(roles=["Nurse"])).matches_role({"title": "Theatre Nurse"})
    assert not CompiledScanFilters(ScanFilters(roles=["Theatre Nurse"])).matches_role({"title": "Registered Nurse"})
    related = CompiledScanFilters(ScanFilters(roles=["Chef"], include_related_titles=True))
    assert related.matches_role({"title": "Kitchen Hand"})
    assert not CompiledScanFilters(ScanFilters(roles=["Chef"])).matches_role({"title": "Kitchen Hand"})


@pytest.mark.parametrize("text, words", [
    ("Boilermakers & Welders", "boilermaker welder"), ("Women's Health Physios", "women health physiotherapist"),
    ("Paramedics", "paramedic"), ("Accounts Officers", "accounts officer"), ("Account Managers", "account manager"),
    ("Tradesmen", "tradesperson"), ("C++ / C# Developer", "c++ c# developer"),
])
def test_titles_are_read_in_one_common_form(text, words):
    assert role_phrase(text) == f" {words} "


@pytest.mark.parametrize("title, sector, category", [
    ("Safety Advisor", "Product / tech", "Health & Safety"), ("Marketing Coordinator", "Product / tech", "Marketing"),
    ("Software Engineer", "Product / tech", "Software"), ("Software Engineer", "Trading / quant", "Quant & Finance"),
    ("Receptionist", "Trading / quant", "Administration"), ("Research Scientist", "AI lab", "AI / ML"),
    ("Mechanical Engineer", "Defence tech", "Defence & Intel"), ("Security Officer", "", "Public Safety"),
    ("Security Analyst", "", "Cyber Security"), ("Commercial Cleaner", "", "Cleaning"), ("Mystery Role", "", "Other"),
    ("Veterinary Nurse", "", "Healthcare"), ("Beekeeper", "", "Agriculture"),
])
def test_every_profession_has_a_category(title, sector, category):
    assert occupations.infer_track(title, sector) == category


@pytest.mark.parametrize("title, ad", [
    ("Apprentice Electrician", "Four year apprenticeship with a leading contractor."),
    ("Hairdresser", "Apprenticeship available for the right person."),
    ("Casual Retail Assistant", ""), ("Sales Assistant", "Retail experience is preferred but not essential."),
    ("Waiter", "You deliver an outstanding customer experience."), ("Barista", "Minimum 12 months experience."),
    ("Primary Teacher", "Beginning teachers are welcome."), ("Lawyer", "2+ years PQE in litigation."),
    ("Case Manager", "No previous experience is needed."), ("Lead Generation Consultant", "We will train you."),
    ("Provisional Psychologist - Internship", ""), ("Associate Software Engineer", ""),
    ("Team Member", "School leavers welcome."),
])
def test_beginners_are_recognised_in_every_profession(title, ad):
    compiled = CompiledScanFilters(ScanFilters(experience="entry_level"))
    assert compiled.assess_posting({"title": title}, ad)["level"] == "Early-career"


@pytest.mark.parametrize("title, ad", [
    ("Electrician", "Trade qualified. Completed apprenticeship. Supervise apprentices on site."),
    ("Sales Assistant", "Previous retail experience is essential."), ("Head Chef", ""), ("Site Foreman", ""),
    ("Warehouse Team Leader", ""), ("Lawyer", "3-5 years PQE in litigation."), ("Seasonal Clerkship Program", ""),
    ("Software Engineer", "You will mentor junior engineers."), ("Senior Associate Engineer", ""),
    ("Graduate Program Manager", "Run our graduate program."), ("Property Manager", "Look after 150 homes."),
])
def test_jobs_that_need_experience_are_left_out(title, ad):
    compiled = CompiledScanFilters(ScanFilters(experience="entry_level"))
    assert compiled.assess_posting({"title": title}, ad) is None


def test_experienced_searches_keep_managers_who_state_no_level():
    compiled = CompiledScanFilters(ScanFilters(experience="experienced"))
    assert compiled.assess_posting({"title": "Project Manager"}, "")
    assert compiled.assess_posting({"title": "Senior Nurse"}, "2+ years of experience.")["level"] == "Experienced"
    assert compiled.screen({"title": "Kitchenhand"}, "") == "experience"


@pytest.mark.parametrize("text, years", [
    ("Our three year graduate program with rotations", None), ("5 years program management experience", 5),
    ("A 2 year fixed term contract with a great team", None), ("Minimum 6 months' retail experience", 0),
    ("12 month contract with experience in Excel", None), ("Four years of post-qualification experience", 4),
])
def test_length_of_a_job_is_not_experience(text, years):
    assert years_required(text) == years


@pytest.mark.parametrize("text, years", [
    ("5 years of experience in sales roles, including at least 2 years with business customers.", 5),
    ("6+ years as an electrician, with 2+ years in mining and 1 year in a leading role.", 6),
    ("A bachelor's degree and 2+ years of nursing experience, or 4+ years of experience without a degree.", 2),
    ("4+ years of experience with a bachelor's degree. A master's degree and 2+ years of experience also counts.", 2),
    ("2+ years of teaching experience. Preferred: 5+ years of experience in a school.", 2),
    ("Our founder Clay spent 18 years at a large bank. She spent over nine years in health.", None),
    ("You've spent 8+ years in internal communications.", 8),
])
def test_only_the_experience_an_applicant_needs_counts(text, years):
    assert years_required(text) == years


@pytest.mark.parametrize("title, senior", [
    ("Staff Software Engineer", True), ("Staff+ Research Engineer", True), ("Staff Product Designer", True),
    ("Staff Nurse", False), ("Staff Accountant", False), ("Staff Development Coordinator", False),
    ("Member of Technical Staff, Software Engineer", False), ("Technical Staff Engineer", False),
])
def test_staff_is_only_a_senior_level_in_technology(title, senior):
    assert senior_title(title) == senior


@pytest.mark.parametrize("title, senior", [
    ("Clinical Nurse - Mental Health", True), ("Clinical Nurse Consultant, Safety & Quality Officer", True),
    ("Clinical Midwife (Talent Pool)", True), ("Nurse Educator", True), ("Nurse Practitioner", True), ("Staff Specialist", True),
    ("Leading Vocational Teacher", True), ("Registered Nurse - Clinical Trials", False), ("Enrolled Nurse", False),
    # These are open to a registered nurse or to another profession as well.
    ("Registered Nurse/Clinical Nurse - Ward B", False), ("Clinical Nurse or Social Worker", False),
    ("Teacher - Leading Independent School", False), ("Staff Training Specialist", False),
])
def test_grades_above_a_registered_nurse_are_senior(title, senior):
    assert senior_title(title) == senior


def test_suggestions_start_with_common_names():
    assert occupations.suggest_roles("nur")[0] == "Nursing"
    assert "Electrician" in occupations.suggest_roles("elec")
    assert "Registered Nurse" in occupations.suggest_roles("RN")
    names = [name for name in occupations.index().suggestions if name.endswith(" nec") or "(General)" in name]
    assert not names


def test_every_occupation_line_is_usable():
    index = occupations.index()
    categories = {category for category, *_ in occupations.job_lines()}
    assert {c for group in occupations.INDUSTRIES.values() for c in group} <= categories
    assert set(occupations.OSCA_CATEGORIES.values()) <= categories
    for name, jobs in occupations.FIELDS.items():
        for job in jobs:
            assert occupations.profession(job), (name, job)
    assert all(index.categories.values())
