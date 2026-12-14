from __future__ import annotations

from app.seed_data import default_search_profile
from app.services.scanner import CompiledProfile, key_for_link, years_required


def test_region_matching_and_classification() -> None:
    profile = default_search_profile()
    compiled = CompiledProfile(profile)

    au = compiled.classify_job({"title": "Graduate Software Engineer", "location": "Sydney, Australia"})
    assert au is not None
    assert au["region_rule"].name == "Australia"
    assert au["level"] == "Early-career"

    us_senior = compiled.classify_job({"title": "Senior Staff Software Engineer", "location": "San Francisco, CA"})
    assert us_senior is None

    intern = compiled.classify_job({"title": "Software Engineering Intern 2027", "location": "Sydney, Australia"})
    assert intern is None

    remote = compiled.classify_job({"title": "New Grad Machine Learning Engineer", "location": "Remote - Global"})
    assert remote is not None
    assert remote["region_rule"].name == "Remote"


def test_years_required_and_assessment() -> None:
    assert years_required("We are looking for 2+ years of experience building Python systems.") == 2
    assert years_required("1-3 years developing distributed software") == 1
    assert years_required("Founded 10 years ago in London.") is None

    profile = default_search_profile()
    profile.excluded_employers = ["BlockedCorp"]
    compiled = CompiledProfile(profile)

    cls = compiled.classify_job({"title": "Graduate Software Engineer", "location": "Sydney, Australia"})
    assert cls is not None
    item = {
        "company": "Anthropic",
        "title": "Graduate Software Engineer",
        "sector": "AI lab",
        "level": cls["level"],
        "region_rule": cls["region_rule"],
    }
    verdict = compiled.assess_posting(item, "No prior full-time experience required.")
    assert verdict is not None
    assert verdict["priority"] == "A"

    # Excluded employer returns None
    blocked_item = dict(item, company="BlockedCorp")
    assert compiled.assess_posting(blocked_item, "No prior experience required.") is None

    # Too many years rejected
    assert compiled.assess_posting(item, "Requires 5+ years of production software engineering experience.") is None


def test_key_for_link_normalization() -> None:
    assert key_for_link("https://www.seek.com.au/job/12345678?ref=abc") == "seek:12345678"
    assert key_for_link("https://Example.com/jobs/123/") == "url:example.com/jobs/123"
