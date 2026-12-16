from __future__ import annotations

from app.services.text import (
    extract_salary,
    format_lever_salary,
    html_to_text,
    infer_employment_type,
    infer_seniority,
    infer_workplace,
    to_utc_iso,
    years_required,
)


def test_html_to_text_keeps_structure_and_drops_markup() -> None:
    html = (
        "&lt;h3&gt;About the role&lt;/h3&gt;&lt;p&gt;Build things &amp;amp; ship.&lt;/p&gt;"
        "&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;SQL&lt;/li&gt;&lt;/ul&gt;"
        "&lt;script&gt;alert(1)&lt;/script&gt;&lt;p&gt;&lt;strong&gt;Benefits:&lt;/strong&gt;&lt;/p&gt;"
    )
    text = html_to_text(html)
    assert text.splitlines() == ["## About the role", "Build things & ship.", "", "• Python", "• SQL", "", "## Benefits"]
    assert "alert" not in text and "<" not in text


def test_seniority() -> None:
    assert infer_seniority("Software Engineering Intern") == "intern"
    assert infer_seniority("Graduate Software Engineer") == "entry"
    assert infer_seniority("Junior Data Analyst") == "entry"
    assert infer_seniority("Software Engineer") == "mid"
    assert infer_seniority("Software Engineer II") == "mid"
    assert infer_seniority("Senior Backend Engineer") == "senior"
    assert infer_seniority("Software Engineer III") == "senior"
    assert infer_seniority("Staff Engineer") == "lead"
    assert infer_seniority("Member of Technical Staff") == "mid"
    assert infer_seniority("Engineering Manager, Payments") == "lead"
    assert infer_seniority("Product Manager") == "mid"
    assert infer_seniority("Associate Director, Finance") == "lead"
    assert infer_seniority("Client Onboarding Consultant", "entry_level") == "entry"


def test_workplace_and_employment_type() -> None:
    assert infer_workplace("Remote", "", "", "") == "remote"
    assert infer_workplace("OnSite", "", "", "") == "onsite"
    assert infer_workplace("", "Remote - US", "Engineer", "") == "remote"
    assert infer_workplace("", "London (Hybrid)", "Engineer", "") == "hybrid"
    assert infer_workplace("", "London", "Engineer", "We work 3 days a week in the office.") == "hybrid"
    assert infer_workplace("", "London", "Engineer", "Great snacks.") == "onsite"
    assert infer_employment_type("FullTime", "Engineer", "mid") == "full_time"
    assert infer_employment_type("Intern", "Engineer", "mid") == "internship"
    assert infer_employment_type("", "Contract Data Engineer", "mid") == "contract"
    assert infer_employment_type("", "Barista (Part-time)", "mid") == "part_time"


def test_salary_extraction() -> None:
    assert extract_salary("The base salary range is $150,000 - $200,000 USD per year.") == "$150,000 - $200,000 USD per year"
    assert extract_salary("Pay: £45k–£55k") == "£45k–£55k"
    assert extract_salary("A$120,000 to A$140,000 plus super") == "A$120,000 to A$140,000"
    assert extract_salary("$25 - $30 per hour") == "$25 - $30 per hour"
    assert extract_salary("We have raised $10 - 20 in snacks") == ""
    assert extract_salary("No pay info here") == ""
    assert format_lever_salary({"currency": "USD", "interval": "per-year-salary", "min": 100000, "max": 120000}) == (
        "USD 100,000 – 120,000 per year salary"
    )


def test_years_required() -> None:
    assert years_required("We are looking for 2+ years of experience building Python systems.") == 2
    assert years_required("1-3 years developing distributed software") == 1
    assert years_required("Founded 10 years ago in London.") is None
    assert years_required("Requires 5+ years of experience; 3 years with Go is a plus.") == 3


def test_to_utc_iso() -> None:
    assert to_utc_iso("2026-01-10T09:00:00-05:00") == "2026-01-10T14:00:00+00:00"
    assert to_utc_iso(1767000000000) == "2025-12-29T09:20:00+00:00"
    assert to_utc_iso("2026-01-10") == "2026-01-10T00:00:00+00:00"
    assert to_utc_iso("garbage") is None
