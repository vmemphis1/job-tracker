import httpx
import pytest

from app import database as db
from app.schemas import ScanFilters, ScanTriggerRequest
from app.services import scanner, scheduler
from app.services.job_details import detail_url, page_description
from tests.test_api import _make_client
from tests.test_discovery import posting, source


@pytest.mark.parametrize("markup, expected", [
    ('<div id="job-content"><div>New</div> graduates <b>welcome</b></div>', "New graduates welcome"),
    ('<span itemprop="description"><p>Requires 3+ years’ experience.</p></span>', "Requires 3+ years’ experience."),
    ('''<script type="application/ld+json">{"@graph":[{"@type":"JobPosting",
       "description":"<p>Graduate role</p>","qualifications":"Civil engineering",
       "eligibilityToWorkRequirement":"Work rights required",
       "baseSalary":{"currency":"AUD","value":{"unitText":"YEAR","minValue":70000,"maxValue":85000}}
       }]}</script>''', "Graduate role Civil engineering Work rights required Annual salary AUD 70000–85000"),
])
def test_ad_text_excludes_navigation_and_related_jobs(markup, expected):
    page = "Home " + markup + "<aside>Related job requires 6 years of experience</aside>"
    assert page_description(page, "careers.pageuppeople.com") == expected


def test_only_supported_public_job_pages():
    for url in ("https://example.org/job/1", "https://careers.anz.com/settings",
                "https://user@careers.anz.com/job/role/123", "https://careers.anz.com:8443/job/role/123",
                "https://careers.anz.com/job/%2e%2e/123", "https://example.wd3.myworkdayjobs.com/login"):
        assert detail_url(url) is None
    assert detail_url("https://apply.workable.com/team/j/AB12/apply/?ref=x") == (
        "https://apply.workable.com/api/v2/accounts/team/jobs/AB12"
    )


def test_full_text_before_stream_experience_and_pay_checks(monkeypatch):
    base = "https://careers.anz.com/job/role/"
    calls = []
    def lookup(url):
        calls.append(url)
        return {
            base + "1": "Overview. " * 700 + "Civil Engineer stream. Annual salary AUD 85000.",
            base + "2": "Around 3+ years’ experience in construction.",
            base + "3": "Annual salary AUD 65000.",
        }[url]

    monkeypatch.setattr(scanner, "fetch_page_description", lookup)
    rows = [
        posting("1", title="Graduate Program", url=base + "1?ref=directory"),
        posting("2", url=base + "2"), posting("3", url=base + "3"),
        posting("4", title="New Graduate Nurse", url=base + "4"),
        posting("5", location="London, UK", url=base + "5"),
    ]
    result = scanner.scan_job_boards([source(rows), source([rows[0]], "searchtern")], set(),
        filters=ScanFilters(roles=["Civil Engineer"], location="Brisbane", experience="graduate",
                            min_annual_pay=80000, currency="AUD", include_unknown_pay=False))
    assert sorted(calls) == [base + str(i) for i in (1, 2, 3)]
    job, = result["flagged"]
    assert job["detail_loaded"] and "85000" in job["pay"] and len(job["description"]) > 6000
    assert result["counts"]["experience"] == result["counts"]["pay"] == 1
    assert result["counts"]["summary_only"] == 0


def test_rate_limit_preserves_summary_and_stops_requests_for_site(monkeypatch):
    calls = []
    def limited(url):
        calls.append(url)
        httpx.Response(429, request=httpx.Request("GET", url)).raise_for_status()

    monkeypatch.setattr(scanner, "fetch_board", limited)
    url = "https://jobs.lever.co/example/123"
    result = scanner.scan_job_boards([source([posting(url=url, desc="New graduates welcome")])], set())
    job, = result["flagged"]
    assert job["description"] == "New graduates welcome" and not job["detail_loaded"]
    assert result["counts"]["summary_only"] == 1 and "429" in result["errors"][0]["error"]
    details = scanner.ScanDetails()
    for job_id in ("1", "2"):
        assert "429" in details.load(("lever", "example", job_id))[1]
    assert len(calls) == 2
    assert scanner.fetch_saved_ad("feed:example:123", url, "Nurse", "Sydney") is None


def test_later_scan_retries_missing_details_without_touching_applications(tmp_path, monkeypatch):
    _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
    urls = ["https://careers.anz.com/job/role/1", "https://careers.anz.com/job/role/2"]
    rows = [posting(str(i), company=str(i), url=url, desc="Summary") for i, url in enumerate(urls)]
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source(rows)])
    calls = []
    def lookup(url):
        calls.append(url)
        return "" if len(calls) <= 2 else "Requires 1 year of experience. Annual salary AUD 72000."
    monkeypatch.setattr(scanner, "fetch_page_description", lookup)

    def scan():
        with db.db_session() as conn:
            run_id = conn.execute("INSERT INTO scan_runs (started_at,status,trigger) VALUES ('2026-01-01','running','manual')").lastrowid
        scheduler.ScanManager()._run_scan_worker(run_id, ScanTriggerRequest(filters=ScanFilters()))
        with db.db_session() as conn:
            run = conn.execute("SELECT status,log_text FROM scan_runs WHERE id=?", (run_id,)).fetchone()
            assert run["status"] == "completed", run["log_text"]

    scan()
    with db.db_session() as conn:
        assert conn.execute("SELECT count(*) FROM jobs WHERE detail_loaded=0").fetchone()[0] == 2
        conn.execute("UPDATE jobs SET bucket='tracked', status='Applied' WHERE link=?", (urls[1],))
    scan()
    scan()
    assert len(calls) == 3 and calls[-1] == urls[0]
    with db.db_session() as conn:
        saved, applied = conn.execute("SELECT * FROM jobs ORDER BY link").fetchall()
        assert saved["detail_loaded"] and saved["years_required"] == 1 and "72000" in saved["pay"]
        assert applied["description"] == "Summary" and applied["status"] == "Applied"



def test_a_list_leaves_out_the_ads_and_opening_a_job_loads_its_ad(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    ad = "Requires 2 years of experience. Annual salary AUD 82000."
    links = {name: f"https://jobs.lever.co/clinic/{name}" for name in ("new", "applied", "gone")}
    with db.db_session() as conn:
        for name, link in links.items():
            conn.execute(
                """INSERT INTO jobs (bucket, status, dedupe_key, company, role, location, link, description, pay, detail_loaded,
                   created_at, updated_at) VALUES (?, ?, ?, ?, 'Nurse', 'Brisbane, Australia', ?, 'Summary', 'Not stated', 0, '2026-01-01', '2026-01-01')""",
                ("tracked" if name == "applied" else "new_find", "Applied" if name == "applied" else "Not started",
                 f"lever:clinic:{name}", name, link),
            )
    calls = []

    def lookup(url):
        calls.append(url)
        if url.endswith("gone"):
            httpx.Response(404, request=httpx.Request("GET", url)).raise_for_status()
        return {"descriptionPlain": ad}

    monkeypatch.setattr(scanner, "fetch_board", lookup)
    listed = {job["company"]: job for job in client.get("/api/jobs?bucket=all").json()}
    assert len(listed) == 3 and not calls and all(job["description"] == "" for job in listed.values())

    def opened(name):
        return client.post(f"/api/jobs/{listed[name]['id']}/open").json()

    job = opened("new")
    assert (job["description"], job["years_required"], job["updated_at"]) == (ad, 2, "2026-01-01") and "82,000" in job["pay"].replace("82000", "82,000")
    # Applications keep the facts they were saved with, and an ad that is gone leaves the summary.
    applied = opened("applied")
    assert (applied["description"], applied["years_required"], applied["pay"]) == (ad, None, "Not stated")
    assert opened("gone")["description"] == "Summary"
    before = len(calls)
    assert opened("new")["description"] == opened("applied")["description"] == ad and len(calls) == before
    assert client.post("/api/jobs/9999/open").status_code == 404
