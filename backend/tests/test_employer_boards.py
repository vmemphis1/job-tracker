import json

import httpx
import pytest

from app.services import employer_boards as boards, scanner
from app.schemas import ScanFilters


def test_amazon_paginates_and_reads_every_location(monkeypatch):
    def page(url):
        assert "normalized_country_code%5B%5D=AUS" in url
        first = "offset=0&" in url
        return {"hits": 2, "jobs": [{
            "id_icims": "1" if first else "2",
            "job_path": "/en/jobs/1" if first else "/en/jobs/2",
            "title": "Graduate Accountant" if first else "Software Development Graduate",
            "locations": [json.dumps({"city": city, "countryIso2a": "AU"}) for city in ("Sydney", "Brisbane")],
            "posted_date": "May  4, 2026", "description": "Build products", "basic_qualifications": "Final year of study",
        }]}

    monkeypatch.setattr(boards, "fetch_board", page)
    company = {"id": 1, "ats": "amazon", "token": "AUS", "name": "Amazon"}
    result = scanner.scan_job_boards([company], set(), filters=ScanFilters(
        roles=["Software engineer"], location="Brisbane", experience="graduate",
    ))
    assert result["live_boards"]["amazon:AUS:"] == {"amazon:AUS:1", "amazon:AUS:2"}
    job, = result["flagged"]
    assert job["link"] == "https://www.amazon.jobs/en/jobs/2"
    assert job["posted_date"] == "2026-05-04"
    assert "Brisbane, Australia" in job["location"]
    assert "Final year of study" in job["description"]
    monkeypatch.setattr(boards, "fetch_board", lambda _: page("offset=0&"))
    result = scanner.scan_job_boards([company], set())
    assert result["errors"] and not result["live_boards"]


@pytest.mark.parametrize("places, location", [
    ({"normalized_location": "Sydney, New South Wales, AUS"}, "Sydney, New South Wales, AUS"),
    ({"locations": [], "normalized_location": None}, "Australia"), ({}, "Australia"),
])
def test_an_amazon_job_without_a_list_of_cities_is_kept(monkeypatch, places, location):
    row = {"id_icims": "1", "job_path": "/en/jobs/1", "title": "Accountant", **places}
    monkeypatch.setattr(boards, "fetch_board", lambda _: {"hits": 1, "jobs": [row]})
    job, = boards.fetch_amazon({"token": "AUS"})
    assert job["location"] == location


def test_virgin_pagination_and_missing_page(monkeypatch):
    card = """<article aria-labelledby="link_job_title_1">
    <a id="link_job_title_1" href="https://careers.virginaustralia.com/jobs/slug">Graduate Integration Engineer</a>
    <span id="location_icon_text_1">Brisbane, QLD</span>
    <p id="summary_1">Build &amp; maintain services</p></article>"""
    pages = [card + '<a rel="next">Next</a>', card.replace("slug", "second")]
    monkeypatch.setattr(boards, "fetch_board", lambda url, text: pages.pop(0))
    items = boards.fetch_virgin({})
    assert [item["id"] for item in items] == ["slug", "second"]
    assert items[0]["location"] == "Brisbane, QLD"
    assert items[0]["desc"] == "Build & maintain services"
    pages.extend([card + '<a rel="next">Next</a>', "<html>Unavailable</html>"])
    with pytest.raises(ValueError):
        boards.fetch_virgin({})


def test_virgin_full_description_excludes_experienced_roles_and_refreshes_seen(monkeypatch):
    company = {"id": 1, "name": "Virgin Australia", "ats": "virgin", "token": "virgin"}
    card = """<article aria-labelledby="link_job_title_1">
    <a id="link_job_title_1" href="https://careers.virginaustralia.com/jobs/slug">Software Engineer</a>
    <span id="location_icon_text_1">Brisbane, QLD</span>
    <p id="summary_1">Build services</p></article>"""
    detail = """<script type="application/ld+json">
    {"@type":"JobPosting","description":"<li>Around <strong>3+ years’ experience</strong> in software engineering</li>"}
    </script>"""
    monkeypatch.setattr(boards, "fetch_board", lambda url, **kw: card if url.endswith("search") else detail)
    filters = ScanFilters(roles=["Software Engineer"], experience="entry_level", include_unknown_experience=True)
    result = scanner.scan_job_boards([company], set(), filters=filters)
    assert not result["flagged"] and result["counts"]["experience"] == 1
    job, = scanner.scan_job_boards([company], set())["flagged"]
    assert job["years_required"] == 3
    job["refresh_detail"] = True
    result = scanner.scan_job_boards([company], {job["dedupe_key"]}, filters=filters, saved_jobs=[job])
    refreshed, = result["refreshed"]
    assert refreshed["years"] == 3 and refreshed["description"] == job["description"]
    assert not result["flagged"]


def test_atlassian_locations_and_graduate_category(monkeypatch):
    fields = {"title": "Software Engineer", "id": "1", "category": "Graduates",
              "locations": ["Sydney - Australia - Sydney, NSW", "Remote - Remote"]}
    items = [{"fields": fields}, {"fields": {**fields, "id": "2", "locations": None}}]
    page = '"careersGallery","parameters":{"data":{"type":"json","value":' + json.dumps(items) + "}}"
    monkeypatch.setattr(boards, "fetch_board", lambda url, text: page)
    monkeypatch.setattr(scanner, "fetch_page_description", lambda url: "Graduate program details")
    result = scanner.scan_job_boards(
        [{"id": 1, "name": "Atlassian", "ats": "atlassian", "token": "atlassian"}], set(),
        filters=ScanFilters(experience="graduate", location="Australia"),
    )
    assert [job["location"] for job in result["flagged"]] == ["Sydney, Australia; Remote"]


def test_workday_uses_complete_country_snapshot_and_resolves_multi_city(monkeypatch):
    def respond(request):
        if request.method == "GET":
            return httpx.Response(200)
        params = json.loads(request.content)
        assert params["appliedFacets"] == {"locationCountry": [boards.WORKDAY_AU]}
        index = params["offset"]
        return httpx.Response(200, json={"total": 2 if index == 0 else 0, "jobPostings": [{
            "title": "Graduate Software Engineer", "locationsText": "2 Locations",
            "externalPath": f"/job/au/grad_{index}",
        }]})

    monkeypatch.setattr(boards, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(boards, "fetch_board", lambda url: {"jobPostingInfo": {
        "location": "Sydney, NSW", "additionalLocations": ["Brisbane, QLD"],
        "canApply": url.endswith("_1"), "jobDescription": "<p>New graduates welcome</p>",
    }})
    company = {"id": 1, "name": "KION", "ats": "workday", "token": "kiongroup"}
    result = scanner.scan_job_boards([company], set(), filters=ScanFilters(
        roles=["Software engineering"], location="Brisbane", experience="graduate",
    ))
    assert result["counts"]["closed"] == 1
    job, = result["flagged"]
    assert job["link"].endswith("/job/au/grad_1")
    assert job["description"] == "New graduates welcome"


@pytest.mark.parametrize("delay, offsets", [("3", [0, 1, 1]), ("120", [0, 1])])
def test_workday_rate_limit_mid_page(monkeypatch, delay, offsets):
    from types import SimpleNamespace

    waits = []
    monkeypatch.setattr(boards, "time", SimpleNamespace(monotonic=lambda: sum(waits), sleep=waits.append))
    monkeypatch.setitem(boards._workday_requests, "cba", boards.WorkdayRequests())
    pages = []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(200)
        index = json.loads(request.content)["offset"]
        pages.append(index)
        if len(pages) == 2:
            return httpx.Response(429, headers={"Retry-After": delay})
        return httpx.Response(200, json={"total": 2, "jobPostings": [{
            "title": "Analyst", "locationsText": "Sydney", "externalPath": f"/job/au/{index}",
        }]})

    monkeypatch.setattr(boards, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    company = {"id": 1, "name": "Commonwealth Bank", "ats": "workday", "token": "cba"}
    result = scanner.scan_job_boards([company], set(), filters=ScanFilters(roles=["Nurse"]))
    assert pages == offsets
    if delay == "3":
        assert waits[-1] == 3
        assert not result["errors"]
        assert len(result["live_boards"]["workday:cba:"]) == 2
    else:
        assert "429" in result["errors"][0]["error"]
        assert "workday:cba:" not in result["live_boards"]
        with pytest.raises(ValueError, match="rate limit"):
            boards.fetch_workday(company)
        assert pages == offsets
