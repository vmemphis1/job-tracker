from __future__ import annotations

from app.schemas import ScanFilters
from app.services.scanner import CompiledScanFilters, key_for_link, years_required


def test_location_and_role_matching_use_scan_filters() -> None:
    compiled = CompiledScanFilters(ScanFilters(roles=["software engineer", "AI engineer"], location="Sydney, Australia"))

    assert compiled.matches_posting({"title": "Graduate Software Engineer", "location": "Sydney, NSW"})
    assert compiled.matches_posting({"title": "AI Engineer", "location": "Melbourne; AU - Sydney"})
    assert not compiled.matches_posting({"title": "Graduate Accountant", "location": "Sydney, NSW"})
    assert not compiled.matches_posting({"title": "Graduate Software Engineer", "location": "San Francisco, CA"})

    unrestricted = CompiledScanFilters(ScanFilters())
    assert unrestricted.matches_posting({"title": "Senior Research Engineer", "location": ""})
    assert unrestricted.matches_posting({"title": "Software Engineering Intern", "location": "London"})


def test_scan_matches_any_of_the_requested_locations() -> None:
    compiled = CompiledScanFilters(ScanFilters(location="London, UK; Sydney, Australia; APAC; Remote"))

    for location in ("London, England", "AU - Sydney", "APAC", "Remote within Canada"):
        assert compiled.matches_posting({"location": location})
    assert not compiled.matches_posting({"location": "London, Ontario, Canada"})
    assert not compiled.matches_posting({"location": "Melbourne, Australia"})


def test_years_required_and_assessment() -> None:
    assert years_required("We are looking for 2+ years of experience building Python systems.") == 2
    assert years_required("1-3 years developing distributed software") == 1
    assert years_required("Founded 10 years ago in London.") is None

    item = {"title": "Graduate Software Engineer", "sector": "AI lab"}
    high_experience = "Requires 5+ years of production software engineering experience."
    unrestricted = CompiledScanFilters(ScanFilters())
    assert unrestricted.assess_posting(item, high_experience) is not None

    graduate = CompiledScanFilters(ScanFilters(experience="graduate"))
    verdict = graduate.assess_posting(item, "No prior full-time experience required.")
    assert verdict is not None and verdict["level"] == "Early-career"
    assert graduate.assess_posting(item, high_experience) is None


def test_key_for_link_normalization() -> None:
    assert key_for_link("https://www.seek.com.au/job/12345678?ref=abc") == "seek:12345678"
    assert key_for_link("https://Example.com/jobs/123/") == "url:example.com/jobs/123"


def test_graduate_role_variants_and_program_streams() -> None:
    compiled = CompiledScanFilters(ScanFilters(
        roles=["Software engineer", "AI engineer"], experience="graduate", location="Australia",
    ))
    for title, desc in [
        ("Software Engineering Grad Program", ""),
        ("Graduate Software Developers", ""),
        ("Software Development Graduate (2027 Stores)", ""),
        ("SDE — New Grad", ""),
        ("Graduate Artificial Intelligence Engineer", ""),
        ("2027 Graduate Programme", "Choose a stream. Software engineering, marketing or finance."),
        ("Technology Graduate", "Work on our AI/ML engineering team."),
        ("Software Engineer", "Recent university graduates are welcome."),
        ("Software Engineer", "Graduating in December 2027? Apply now."),
    ]:
        item = {"title": title, "location": "Brisbane, QLD", "desc": desc}
        assert compiled.matches_posting(item), title
        assert compiled.assess_posting(item, desc), title
    for title, desc in [
        ("Graduate Accountant", "Work with our software engineers."),
        ("Graduate Retail Engineer", ""),
        ("Graduate Program", "Finance and operations streams."),
        ("Senior Software Engineer", "You will mentor new graduates."),
        ("Graduate Software Engineer", "Minimum five years of software engineering experience."),
        ("Software Engineer", "A graduate degree is preferred."),
    ]:
        item = {"title": title, "location": "Brisbane", "desc": desc}
        assert not (compiled.matches_posting(item) and compiled.assess_posting(item, desc)), title
    assert not compiled.matches_posting({"title": "Software Engineering Grad Program", "location": "London, UK"})
    assert CompiledScanFilters(ScanFilters(roles=["developer"])).matches_posting({"title": "Software developer"})


def test_graduate_program_stream_on_detail_only_board(monkeypatch) -> None:
    from app.services import scanner

    board = {"name": "Example", "id": 1, "ats": "smartrecruiters", "token": "example"}
    postings = [
        {"id": str(i), "title": title, "location": "Sydney", "url": "", "desc": None, "posted": None}
        for i, title in enumerate(["Graduate Program", "Graduate Accountant", "Graduate Software Engineer"])
    ]
    monkeypatch.setitem(scanner.FETCHERS, "smartrecruiters", lambda _: postings)
    requested = []

    def detail(company, job_id):
        requested.append(job_id)
        return "Streams include Software Engineering."

    monkeypatch.setattr(scanner, "fetch_description", detail)
    results = scanner.scan_job_boards(
        [board], {"smartrecruiters:example:2"},
        filters=ScanFilters(roles=["Software engineer"], experience="graduate", location="Sydney"),
    )
    assert requested == ["0"]
    assert [item["role"] for item in results["flagged"]] == ["Graduate Program"]
    assert results["counts"]["seen"] == 1
    assert results["counts"]["role"] == 1
    assert len(results["live_boards"]["smartrecruiters:example:"]) == 3
