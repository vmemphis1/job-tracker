from __future__ import annotations

import httpx
import pytest

from app.services import boards


@pytest.mark.parametrize(
    "link, expected",
    [
        ("https://boards.greenhouse.io/stripe", ("greenhouse", "stripe", "")),
        ("https://job-boards.greenhouse.io/anthropic/jobs/4020305008", ("greenhouse", "anthropic", "4020305008")),
        ("job-boards.eu.greenhouse.io/helsing/jobs/123?gh_src=x", ("greenhouse", "helsing", "123")),
        ("https://boards.greenhouse.io/embed/job_board?for=acme&token=99", ("greenhouse", "acme", "99")),
        ("https://boards-api.greenhouse.io/v1/boards/acme/jobs", ("greenhouse", "acme", "")),
        ("https://jobs.lever.co/palantir", ("lever", "palantir", "")),
        ("https://jobs.lever.co/palantir/6ed76ce8-4156/apply", ("lever", "palantir", "6ed76ce8-4156")),
        ("https://jobs.eu.lever.co/acme/abc", ("lever", "acme", "abc")),
        ("https://jobs.ashbyhq.com/openai/8fb1615c-34bf", ("ashby", "openai", "8fb1615c-34bf")),
        ("https://jobs.ashbyhq.com/openai/8fb1615c-34bf/application", ("ashby", "openai", "8fb1615c-34bf")),
        ("https://jobs.smartrecruiters.com/Experian/744000167314579-client-onboarding", ("smartrecruiters", "Experian", "744000167314579")),
        ("https://careers.smartrecruiters.com/Visa", ("smartrecruiters", "Visa", "")),
        ("lever:palantir", ("lever", "palantir", "")),
    ],
)
def test_parse_board_link(link: str, expected: tuple[str, str, str]) -> None:
    parsed = boards.parse_board_link(link)
    assert parsed is not None
    assert (parsed["ats"], parsed["token"], parsed["job_id"]) == expected


@pytest.mark.parametrize("link", ["https://stripe.com/jobs", "https://www.seek.com.au/job/123", "Stripe", ""])
def test_unrecognised_links(link: str) -> None:
    assert boards.parse_board_link(link) is None


def test_candidate_tokens() -> None:
    assert boards.candidate_tokens("Acme Labs Inc.") == ["acmelabsinc", "acme-labs-inc", "acmelabs", "acme-labs", "acme"]
    assert boards.candidate_tokens("Stripe") == ["stripe"]


def test_only_job_board_apis_are_contacted() -> None:
    boards._check_destination(httpx.Request("GET", "https://api.lever.co/v0/postings/acme"))
    for url in (
        "http://api.lever.co/v0/postings/acme",
        "https://evil.example/steal",
        "https://169.254.169.254/latest/meta-data",
        "https://jobs.lever.co/acme",
    ):
        with pytest.raises(boards.DisallowedHostError):
            boards._check_destination(httpx.Request("GET", url))


def test_board_tokens_stay_one_path_segment() -> None:
    assert boards.seg("acme/../../x?y=1#z") == "acme%2F..%2F..%2Fx%3Fy%3D1%23z"


def test_normalisers() -> None:
    gh = boards._gh_posting({
        "id": 1, "title": " Software  Engineer ", "location": {"name": "Sydney, NSW"},
        "departments": [{"name": "1654 Platform"}], "absolute_url": "https://x/1",
        "first_published": "2026-01-01T10:00:00-05:00", "content": "&lt;p&gt;Hi&lt;/p&gt;",
    })
    assert (gh["title"], gh["department"], gh["posted_at"], gh["description"]) == (
        "Software Engineer", "Platform", "2026-01-01T15:00:00+00:00", "Hi")

    lever = boards._lever_posting({
        "id": "abc", "text": "Data Engineer", "hostedUrl": "https://jobs.lever.co/a/abc", "createdAt": 1767000000000,
        "categories": {"allLocations": ["London", "Remote"], "team": "Data", "commitment": "Full-time"},
        "workplaceType": "hybrid", "description": "<div>Intro</div>",
        "lists": [{"text": "You have", "content": "<li>SQL</li>"}],
        "salaryRange": {"currency": "GBP", "interval": "per-year-salary", "min": 50000, "max": 60000},
    })
    assert lever["location"] == "London; Remote"
    assert lever["description"] == "Intro\n\n## You have\n• SQL"
    assert (lever["workplace"], lever["employment_type"], lever["salary"]) == ("hybrid", "Full-time", "GBP 50,000 – 60,000 per year salary")

    ashby = boards._ashby_posting({
        "id": "u1", "title": "ML Engineer", "location": "San Francisco", "secondaryLocations": [{"location": "New York"}],
        "address": {"postalAddress": {"addressCountry": "United States"}}, "workplaceType": "Hybrid",
        "employmentType": "FullTime", "jobUrl": "https://jobs.ashbyhq.com/x/u1", "publishedAt": "2026-01-02T00:00:00Z",
        "descriptionHtml": "<p>Build models</p>", "compensation": {"scrapeableCompensationSalarySummary": "$200K - $250K"},
    })
    assert ashby["location"] == "San Francisco; New York, United States"
    assert (ashby["salary"], ashby["workplace"]) == ("$200K - $250K", "Hybrid")

    sr = boards._sr_posting("Experian", {
        "id": "7", "name": "Consultant", "releasedDate": "2026-01-03T00:00:00Z",
        "location": {"fullLocation": "Costa Mesa, CA, United States", "hybrid": True},
        "department": {"label": "Customer Service"}, "typeOfEmployment": {"label": "Full-time"},
        "experienceLevel": {"id": "mid_senior_level"},
    })
    assert (sr["url"], sr["workplace"], sr["description"]) == ("https://jobs.smartrecruiters.com/Experian/7", "hybrid", None)


def test_clean_location() -> None:
    assert boards.clean_location("London, , UNITED KINGDOM, United Kingdom") == "London, UNITED KINGDOM"
    assert boards.clean_location("Hyderabad, , India") == "Hyderabad, India"
    assert boards.clean_location("London; Remote; London") == "London; Remote"
    assert boards.clean_location("N/A") == ""
