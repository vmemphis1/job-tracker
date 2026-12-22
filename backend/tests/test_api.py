from __future__ import annotations

import io
import json
import time
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

import app.config as cfg
import app.database as db
from tests.test_excel_io import _make_sample_workbook


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    db_file = tmp_path / "api_test.db"
    monkeypatch.setattr(cfg, "DB_PATH", db_file)
    monkeypatch.setattr(db, "DB_PATH", db_file)
    db.init_db(db_file, seed_companies=True)
    # Network sources are exercised separately using fixture responses.
    monkeypatch.setattr("app.services.scheduler.sources", lambda filters, credentials: [])
    from app.main import app

    # Requests must be addressed to this machine, so use a local base URL rather than "testserver".
    return TestClient(app, base_url="http://127.0.0.1")


def test_jobs_watchlist_and_settings_crud(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    # Health & SPA root
    assert client.get("/api/health").json() == {"status": "ok"}

    # Starter companies were seeded
    r_cos = client.get("/api/companies")
    assert r_cos.status_code == 200
    assert len(r_cos.json()) == len(json.loads(cfg.STARTER_COMPANIES_PATH.read_text()))

    # Create a new find and promote it to tracked Applications
    r_create = client.post(
        "/api/jobs",
        json={
            "bucket": "new_find",
            "priority": "A",
            "company": "Stripe",
            "role": "Software Engineer, New Grad",
            "location": "London",
            "region": "United Kingdom",
            "link": "https://boards.greenhouse.io/stripe/jobs/12345",
        },
    )
    assert r_create.status_code == 201
    job_id = r_create.json()["id"]

    r_promote = client.post(
        f"/api/jobs/{job_id}/promote",
        json={"region": "United Kingdom", "status": "Applied", "fit": 5},
    )
    assert r_promote.status_code == 200
    promoted = r_promote.json()
    assert promoted["bucket"] == "tracked"
    assert promoted["status"] == "Applied"
    assert promoted["applied_at"] is not None

    # Bulk status update
    r_bulk = client.post(
        "/api/jobs/bulk",
        json={"ids": [job_id], "action": "set_status", "status": "Interviewing"},
    )
    assert r_bulk.status_code == 200
    assert r_bulk.json()["affected"] == 1
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "Interviewing"

    # Watchlist create + promote to Job Listings
    r_w = client.post(
        "/api/watchlist",
        json={
            "priority": "A",
            "company": "Example Corp",
            "program": "Graduate Engineering Program 2028",
            "expected_open": "Early 2027",
        },
    )
    assert r_w.status_code == 201
    w_id = r_w.json()["id"]
    r_wp = client.post(f"/api/watchlist/{w_id}/promote", json={"region": "Australia"})
    assert r_wp.status_code == 200
    assert r_wp.json()["company"] == "Example Corp"
    assert r_wp.json()["status"] == "Not started"

    # Dashboard reflects separated Applications vs Listings KPIs
    dash = client.get("/api/dashboard").json()
    assert dash["kpis"]["tracked_total"] == 1
    assert dash["kpis"]["applications_total"] == 1
    assert dash["kpis"]["listings_total"] == 0
    assert dash["kpis"]["applied_count"] == 1
    assert dash["kpis"]["interviewing_count"] == 1
    assert dash["has_imported"] is False

    # Settings read + update + schedule update
    settings = client.get("/api/settings").json()
    settings["search_profile"]["candidate_name"] = "Jordan"
    r_set = client.put("/api/settings/profile", json=settings["search_profile"])
    assert r_set.status_code == 200
    assert r_set.json()["candidate_name"] == "Jordan"

    r_sched = client.put(
        "/api/settings/schedule",
        json={
            "enabled": True,
            "days_of_week": [0, 3],
            "hour": 8,
            "minute": 0,
            "include_jobs": True,
            "include_phd": False,
            "auto_assess_ai": False,
        },
    )
    assert r_sched.status_code == 200
    assert r_sched.json()["enabled"] is True


def test_applications_listings_and_new_finds_review(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    # A newly added role goes to New Finds even if the create call requests tracked.
    r_listing = client.post(
        "/api/jobs",
        json={
            "bucket": "tracked",
            "company": "Alpha Co",
            "role": "Backend Engineer",
            "region": "United States",
            "status": "Not started",
            "link": "https://example.com/alpha",
        },
    )
    assert r_listing.status_code == 201
    listing_id = r_listing.json()["id"]

    assert client.get("/api/jobs?view=listings").json() == []
    assert client.post(f"/api/jobs/{listing_id}/add-to-listings").status_code == 200
    assert [j["id"] for j in client.get("/api/jobs?view=listings").json()] == [listing_id]
    assert client.get("/api/jobs?view=applications").json() == []

    # Moving status to In progress / Applied moves it into applications and out of listings
    client.patch(f"/api/jobs/{listing_id}", json={"status": "In progress"})
    assert client.get("/api/jobs?view=listings").json() == []
    assert [j["id"] for j in client.get("/api/jobs?view=applications").json()] == [listing_id]

    client.patch(f"/api/jobs/{listing_id}", json={"status": "Applied"})
    assert [j["id"] for j in client.get("/api/jobs?view=applications").json()] == [listing_id]

    # 2. Rejected job stays in view=applications, excluded from applications_total, counted in rejected_count
    r_rej = client.post(
        "/api/jobs",
        json={
            "bucket": "tracked",
            "company": "Beta Co",
            "role": "SWE",
            "status": "Rejected",
            "link": "https://example.com/beta",
        },
    )
    assert r_rej.status_code == 201
    rej_id = r_rej.json()["id"]

    apps_ids = {j["id"] for j in client.get("/api/jobs?view=applications").json()}
    assert apps_ids == {listing_id, rej_id}

    # Old discoveries stay in the queue until reviewed.
    r_nf_today = client.post(
        "/api/jobs",
        json={
            "bucket": "new_find",
            "company": "Gamma Co",
            "role": "ML Engineer",
            "found_date": today,
            "status": "Not started",
            "link": "https://example.com/gamma",
        },
    )
    assert r_nf_today.status_code == 201
    nf_today_id = r_nf_today.json()["id"]

    r_nf_old = client.post(
        "/api/jobs",
        json={
            "bucket": "new_find",
            "company": "Delta Co",
            "role": "Data Engineer",
            "found_date": yesterday,
            "status": "Not started",
            "link": "https://example.com/delta",
        },
    )
    assert r_nf_old.status_code == 201
    nf_old_id = r_nf_old.json()["id"]

    assert {j["id"] for j in client.get("/api/jobs?view=new_finds").json()} == {nf_today_id, nf_old_id}
    assert client.get("/api/jobs?view=listings").json() == []
    assert client.post(f"/api/jobs/{nf_old_id}/add-to-listings").status_code == 200
    assert client.post(f"/api/jobs/{nf_old_id}/add-to-listings").status_code == 409

    dash = client.get("/api/dashboard").json()
    assert dash["kpis"]["applications_total"] == 1
    assert dash["kpis"]["rejected_count"] == 1
    assert dash["kpis"]["listings_total"] == 1
    assert dash["kpis"]["recent_count"] == 1

    previously_applied = client.post("/api/jobs", json={
        "company": "Example Co", "role": "Graduate Analyst", "status": "Applied",
        "link": "https://example.com/previous-application",
    }).json()
    assert client.patch(f"/api/jobs/{previously_applied['id']}", json={"status": "Not started"}).status_code == 200

    assert client.delete("/api/settings/listings-and-new-finds").json() == {"cleared": 3}
    assert client.get("/api/jobs?view=available").json() == []
    assert client.get("/api/jobs?view=recent").json() == []
    assert {j["id"] for j in client.get("/api/jobs?view=applications").json()} == apps_ids
    history = client.get(f"/api/jobs/{previously_applied['id']}").json()
    assert history["bucket"] == "archived"
    assert history["applied_at"] == previously_applied["applied_at"]
    assert client.delete("/api/settings/listings-and-new-finds").json() == {"cleared": 0}


def test_expired_unapplied_jobs_removed_and_applied_preserved(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    # Unapplied expired statuses should be deleted and dedupe_keys kept in seen_keys
    expired_unapplied = []
    for idx, status in enumerate(("Not started", "Shortlisted", "In progress", "Skipped")):
        r = client.post(
            "/api/jobs",
            json={
                "bucket": "tracked",
                "company": f"ExpiredCo{idx}",
                "role": "Engineer",
                "status": status,
                "closes_date": yesterday,
                "link": f"https://example.com/expired/{idx}",
                "dedupe_key": f"greenhouse:expired:{idx}",
            },
        )
        assert r.status_code == 201
        expired_unapplied.append(r.json()["id"])

    # Protected applied statuses with past deadline must be preserved
    preserved_applied = []
    for idx, status in enumerate(("Applied", "Online assessment", "Interviewing", "Offer", "Rejected")):
        r = client.post(
            "/api/jobs",
            json={
                "bucket": "tracked",
                "company": f"AppliedCo{idx}",
                "role": "Engineer",
                "status": status,
                "closes_date": yesterday,
                "link": f"https://example.com/applied/{idx}",
            },
        )
        assert r.status_code == 201
        preserved_applied.append(r.json()["id"])

    # Closing today or no closing date must be preserved
    r_today = client.post(
        "/api/jobs",
        json={
            "bucket": "tracked",
            "company": "TodayCo",
            "role": "Engineer",
            "status": "Not started",
            "closes_date": today,
            "link": "https://example.com/today",
        },
    )
    r_open = client.post(
        "/api/jobs",
        json={
            "bucket": "tracked",
            "company": "OpenCo",
            "role": "Engineer",
            "status": "Not started",
            "closes_date": None,
            "link": "https://example.com/open",
        },
    )
    r_future = client.post(
        "/api/jobs",
        json={
            "bucket": "tracked",
            "company": "FutureCo",
            "role": "Engineer",
            "status": "Not started",
            "closes_date": tomorrow,
            "link": "https://example.com/future",
        },
    )
    today_id = r_today.json()["id"]
    open_id = r_open.json()["id"]
    future_id = r_future.json()["id"]

    for job_id in (today_id, open_id, future_id):
        assert client.post(f"/api/jobs/{job_id}/add-to-listings").status_code == 200

    # Trigger lifecycle sync via listings & applications endpoints
    listing_ids = {j["id"] for j in client.get("/api/jobs?view=listings").json()}
    app_ids = {j["id"] for j in client.get("/api/jobs?view=applications").json()}

    assert listing_ids == {today_id, open_id, future_id}
    assert app_ids == set(preserved_applied)
    for eid in expired_unapplied:
        assert client.get(f"/api/jobs/{eid}").status_code == 404

    # Verify seen_keys preserved for deleted expired jobs
    with db.db_session() as conn:
        for idx in range(4):
            row = conn.execute(
                "SELECT 1 FROM seen_keys WHERE kind='job' AND key=?",
                (f"greenhouse:expired:{idx}",),
            ).fetchone()
            assert row is not None

    # upcoming_deadlines only shows non-expired unapplied jobs
    dash = client.get("/api/dashboard").json()
    dl_ids = {d["id"] for d in dash["upcoming_deadlines"]}
    assert dl_ids == {today_id, future_id}


def test_excel_and_seen_http_endpoints_and_has_imported_flag(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    assert client.get("/api/dashboard").json()["has_imported"] is False

    sample = _make_sample_workbook()

    r_imp = client.post(
        "/api/excel/import",
        files={
            "file": (
                "sample_tracker.xlsx",
                io.BytesIO(sample),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert r_imp.status_code == 200
    stats = r_imp.json()
    assert stats["jobs_added"] == 1
    assert stats["new_finds_added"] == 1
    assert stats["watchlist_added"] == 1
    assert client.get("/api/dashboard").json()["has_imported"] is True

    # Export workbook
    r_exp = client.get("/api/excel/export")
    assert r_exp.status_code == 200
    assert len(r_exp.content) > 2000

    # Import seen_jobs.json
    seen_payload = json.dumps({"keys": {"greenhouse:stripe:1": "2026-12-01", "lever:palantir:2": "2026-12-02"}}).encode()
    r_seen = client.post(
        "/api/scans/import-seen?kind=job",
        files={"file": ("seen_jobs.json", io.BytesIO(seen_payload), "application/json")},
    )
    assert r_seen.status_code == 200
    assert r_seen.json()["imported"] == 2
    assert client.get("/api/scans/seen-stats").json()["job"] >= 2


def test_program_dates_and_application(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    item = client.post("/api/watchlist", json={
        "company": "Sample", "program": "Graduate intake",
        "expected_open": "March 2030", "closes_date": "2030-04-30",
    }).json()
    path = f"/api/watchlist/{item['id']}"
    job = client.post(path + "/promote", json={}).json()
    assert job["closes_date"] == "2030-04-30"
    client.patch(path, json={"status": "Applied", "closes_date": "2030-05-01"})
    apps = client.get("/api/jobs?view=applications").json()
    assert len(apps) == 1 and apps[0]["applied_at"]
    assert apps[0]["closes_date"] == "2030-05-01"
    assert client.get("/api/jobs?view=available").json() == []


def test_board_search_and_withdrawals(tmp_path: Path, monkeypatch) -> None:
    from app.services.scanner import FETCHERS
    from app.services.scheduler import ScanManager
    from app.schemas import ScanFilters, ScanTriggerRequest

    client = _make_client(tmp_path, monkeypatch)
    boards = client.get("/api/companies").json()
    target = boards[0]
    other = next(board for board in boards[1:] if board["ats"] == target["ats"])
    avoided = next(board for board in boards if board["id"] not in (target["id"], other["id"]) and board["ats"] == target["ats"])
    with db.db_session() as conn:
        conn.execute(
            "UPDATE companies SET enabled=0 WHERE id NOT IN (?, ?, ?)",
            (target["id"], other["id"], avoided["id"]),
        )
    for company, preference in ((target, "favourite"), (avoided, "avoid")):
        assert client.put("/api/companies/preferences", json={
            "name": company["name"], "preference": preference,
        }).status_code == 204
    jobs = [
        {"id": str(i), "title": "Graduate Accountant", "location": "Lisbon",
         "desc": desc, "url": f"https://example.org/{i}", "posted": None}
        for i, desc in enumerate(["5 years experience preferred", "Requires five years of experience",
                                  "Training provided", "No minimum", "Flexible"])
    ]

    def fetch(company):
        assert company['id'] in (target['id'], other['id'])
        if not jobs:
            raise ValueError("Board unavailable")
        return jobs

    monkeypatch.setitem(FETCHERS, target["ats"], fetch)
    manager = ScanManager()
    request = ScanTriggerRequest(title_query="graduate accountant", filters=ScanFilters(experience="graduate"))
    manager._run_scan_worker(1, request)
    listing = client.get("/api/jobs?view=available").json()
    recent = client.get("/api/jobs?view=recent").json()
    assert len(listing) == len(recent) == 4
    assert {job["company"] for job in listing} == {target["name"]}
    assert {job["company"] for job in recent} == {other["name"]}
    reviewed_links = {role["link"] for role in recent[:2]}
    reviewed = [job for job in jobs if job["url"] in reviewed_links]
    for role, status in zip(recent, ("Skipped", "Applied")):
        client.patch(f"/api/jobs/{role['id']}", json={"status": status})
    remaining = next(job for job in jobs if job["url"] == recent[-1]["link"])
    jobs.clear()
    manager._run_scan_worker(2, request)
    assert len(client.get("/api/jobs?view=recent").json()) == 2
    jobs.append(remaining)
    manager._run_scan_worker(3, ScanTriggerRequest(title_query="designer"))
    assert len(client.get("/api/jobs?view=recent").json()) == 1
    assert len(client.get("/api/jobs?view=available").json()) == 1
    assert len(client.get("/api/jobs?view=applications").json()) == 1

    client.put("/api/companies/preferences", json={"name": other["name"], "preference": "favourite"})
    manager._run_scan_worker(4, ScanTriggerRequest(title_query="designer"))
    assert len(client.get("/api/jobs?view=recent").json()) == 1
    manager._run_scan_worker(5, request)
    assert client.get("/api/jobs?view=recent").json() == []
    assert len(client.get("/api/jobs?view=available").json()) == 2

    cached_match = {**remaining, "id": "cached-match", "url": "https://example.org/cached-match"}
    cached_other = {**remaining, "id": "cached-other", "title": "Graduate Designer", "url": "https://example.org/cached-other"}
    jobs.extend([cached_match, cached_other, *reviewed])
    seen_before = client.get("/api/scans/seen-stats").json()["job"]
    manager._run_scan_worker(6, ScanTriggerRequest(mark_seen_only=True))
    assert client.get("/api/scans/seen-stats").json() == {"job": seen_before + 4}
    assert client.delete("/api/settings/listings-and-new-finds").json() == {"cleared": 2}
    assert client.get("/api/scans/seen-stats").json() == {"job": 0}
    assert client.put("/api/companies/preferences", json={"name": other["name"], "preference": None}).status_code == 204
    assert client.put("/api/settings/scan-filters", json={"roles": ["graduate accountant"]}).status_code == 200
    manager._run_scan_worker(7, ScanTriggerRequest())
    assert {(job["company"], job["link"]) for job in client.get("/api/jobs?view=available").json()} == {
        (target["name"], remaining["url"]), (target["name"], cached_match["url"]),
    }
    assert {(job["company"], job["link"]) for job in client.get("/api/jobs?view=recent").json()} == {
        (other["name"], remaining["url"]), (other["name"], cached_match["url"]),
    }
    assert len(client.get("/api/jobs?view=applications").json()) == 1


def test_structured_scan_combines_experience_roles_location_and_pay(tmp_path: Path, monkeypatch) -> None:
    from app.schemas import ScanTriggerRequest
    from app.services.scanner import FETCHERS
    from app.services.scheduler import scan_manager

    client = _make_client(tmp_path, monkeypatch)
    monkeypatch.setattr("app.services.exchange_rates.fetch_rates", lambda: {
        "date": "2026-12-17", "rates": {"USD": 1.0, "AUD": 1.5},
    })
    board = client.get("/api/companies").json()[0]
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled = id=?", (board["id"],))

    fixtures = [
        ("Graduate Software Engineer", "Sydney, NSW", "Training provided.", "A$85k–A$110k"),
        ("AI Engineer", "Melbourne; AU - Sydney", "Our graduate program offers annual salary of AUD $105,000.", ""),
        ("Graduate Accountant", "Sydney, Australia", "Training provided.", "AUD 105k"),
        ("Software Engineer", "Sydney, Australia", "Experienced hire.", "AUD 105k"),
        ("Graduate AI Engineer", "Sydney, Australia", "Requires five years of experience.", "AUD 105k"),
        ("Graduate AI Engineer", "Melbourne, Australia", "Training provided.", "AUD 105k"),
        ("Graduate AI Engineer", "Sydney, Australia", "Training provided.", "A$70k–A$80k"),
        ("Graduate AI Engineer", "Sydney, Australia", "Base salary: USD $120K–$155K.", ""),
        ("Graduate AI Engineer", "Sydney, Australia", "Pay: AUD $70 per hour.", ""),
        ("Graduate AI Engineer", "Sydney, Australia", "Training provided.", ""),
    ]
    postings = [
        {"id": str(i), "title": title, "location": location, "desc": desc,
         "comp": comp, "url": f"https://example.org/search/{i}", "posted": None}
        for i, (title, location, desc, comp) in enumerate(fixtures)
    ]
    monkeypatch.setitem(FETCHERS, board["ats"], lambda _board: postings)
    with db.db_session() as conn:
        db.save_setting(conn, "search_profile", {
            "candidate_summary": "Example candidate",
            "restrict_locations": True,
            "regions": [{"name": "United States", "patterns": ["United States"]}],
            "role_include_keywords": ["accountant"],
            "role_exclude_keywords": ["engineer"],
            "excluded_employers": [board["name"]],
        })
    assert "role_exclude_keywords" not in client.get("/api/settings").json()["search_profile"]

    filters = {"roles": ["Software engineer", "AI engineer"], "experience": "graduate",
               "location": "Sydney, Australia", "min_annual_pay": 100_000, "currency": "AUD",
               "include_unknown_pay": False, "include_unknown_experience": False, "include_related_titles": False}
    assert client.post("/api/scans/trigger", json={"filters": {**filters, "currency": None}}).status_code == 422
    response = client.post("/api/scans/trigger", json={"filters": filters, "save_filters": True})
    assert response.status_code == 200
    deadline = time.monotonic() + 5
    while client.get("/api/scans/status").json()["is_running"]:
        assert time.monotonic() < deadline, "Test scan did not finish"
        time.sleep(0.01)

    run = client.get("/api/scans?limit=1").json()[0]
    assert run["status"] == "completed"
    assert run["summary"]["filters"] == filters
    assert client.get("/api/settings").json()["scan_filters"] == filters
    results = client.get("/api/jobs?view=recent").json()
    assert run["summary"]["exchange_rate_date"] == "2026-12-17"
    assert {job["link"] for job in results} == {postings[0]["url"], postings[1]["url"], postings[7]["url"]}
    assert {job["pay"] for job in results} == {"A$85k–A$110k", "AUD $105,000", "USD $120K–$155K"}

    scheduled_posting = {**postings[0], "id": "scheduled", "url": "https://example.org/search/scheduled"}
    postings.append(scheduled_posting)
    scan_manager.start_scan(ScanTriggerRequest(), trigger="scheduled")
    deadline = time.monotonic() + 5
    while client.get("/api/scans/status").json()["is_running"]:
        assert time.monotonic() < deadline, "Scheduled test scan did not finish"
        time.sleep(0.01)
    scheduled_run = client.get("/api/scans?limit=1").json()[0]
    assert scheduled_run["trigger"] == "scheduled"
    assert scheduled_run["summary"]["filters"] == filters
    assert {job["link"] for job in client.get("/api/jobs?view=recent").json()} == {
        postings[0]["url"], postings[1]["url"], postings[7]["url"], scheduled_posting["url"],
    }


def test_resume_check(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    resume = (
        "Contact: sample@example.org · +61 412 345 678\n"
        "EDUCATION\nExample University\nBachelor of Engineering\n"
        "PROFESSIONAL EXPERIENCE\nGraduate Engineer at Example Company\n"
        "TECHNICAL SKILLS: SQL, Python\n"
        "REFERENCES\nAvailable on request"
    )
    response = client.post("/api/resume/check", files={
        "file": ("resume.txt", resume.encode())
    })
    assert response.json() == {
        "checks": {
            "Readable text": False,
            "Email address": True,
            "Phone number": True,
            "Education": True,
            "Experience or projects": True,
            "Skills": True,
        },
        "findings": {
            "Readable text": [f"{len(resume.split())} words extracted"],
            "Email address": ["sample@example.org"],
            "Phone number": ["+61 412 345 678"],
            "Education": ["Example University", "Bachelor of Engineering"],
            "Experience or projects": ["Graduate Engineer at Example Company"],
            "Skills": ["SQL, Python"],
        },
        "text": resume,
        "comparison": None,
    }
    assert client.post("/api/resume/check", files={"file": ("bad.pdf", b"broken")}).status_code == 422


def test_pdf_agreement_requires_three_readable_extracts(tmp_path: Path, monkeypatch) -> None:
    from app.routers.resume import PDF_PARSERS
    from pypdf import PdfWriter

    client = _make_client(tmp_path, monkeypatch)
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    data = io.BytesIO()
    writer.write(data)

    def check():
        return client.post("/api/resume/check", files={"file": ("resume.pdf", data.getvalue())}).json()

    monkeypatch.setitem(PDF_PARSERS, "PyMuPDF", lambda data: "Skills SQL Python")
    monkeypatch.setitem(PDF_PARSERS, "pdfplumber", lambda data: "Skills\nSQL Python")
    monkeypatch.setitem(PDF_PARSERS, "Poppler", lambda data: "Skills  SQL Python")
    result = check()
    assert result["comparison"] == {"agreement": "agree", "reports": [], "errors": {}}
    assert result["text"] == "Skills SQL Python"
    assert result["checks"]["Skills"]
    monkeypatch.setitem(PDF_PARSERS, "Poppler", lambda data: "Python SQL Skills")
    result = check()
    assert result["comparison"]["agreement"] == "differ"
    assert len(result["comparison"]["reports"]) == 3
    assert not result["text"]
    monkeypatch.setitem(PDF_PARSERS, "Poppler", lambda data: "SQL")
    result = check()
    assert not result["checks"]["Skills"]
    assert result["comparison"]["reports"][-1]["checks"]["Skills"] is False
    assert result["findings"]["Skills"] == ["Skills", "SQL Python"]

    def unavailable(data):
        raise FileNotFoundError()

    for parser in (unavailable, lambda data: " "):
        monkeypatch.setitem(PDF_PARSERS, "Poppler", parser)
        result = check()
        assert result["comparison"]["agreement"] == "incomplete"
        assert result["comparison"]["errors"]["Poppler"]
        assert not result["comparison"]["reports"]
        assert result["text"] == "Skills SQL Python"


def test_resume_draft_and_candidate_settings_are_independent_of_scan_filters(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    initial = client.get("/api/settings").json()["search_profile"]
    resume = (
        "SUMMARY: Engineering graduate interested in data analysis. sample@example.org\n"
        "EDUCATION\nExample University\nBachelor of Engineering\n"
        "PROJECTS\nBuilt a dashboard for public transit data.\n"
        "TECHNICAL SKILLS: SQL, Python\nPython | Excel\n"
        "TARGET ROLES: Graduate Analyst, Data Analyst\n"
        "REFERENCES\nAvailable on request"
    )
    draft = client.post("/api/resume/profile-draft", files={"file": ("resume.txt", resume.encode())})
    assert draft.status_code == 200
    assert draft.json() == {
        "profile": {
            "candidate_summary": (
                "Engineering graduate interested in data analysis.\n\n"
                "Education\nExample University\nBachelor of Engineering\n\n"
                "Experience or projects\nBuilt a dashboard for public transit data."
            ),
            "candidate_skills": ["SQL", "Python", "Excel"],
            "target_roles": ["Graduate Analyst", "Data Analyst"],
        },
        "review_extraction": False,
    }
    assert client.post("/api/resume/profile-draft", files={"file": ("empty.txt", b" ")}).status_code == 422
    assert client.get("/api/settings").json()["search_profile"] == initial

    draft_fields = draft.json()["profile"]
    filters = client.put("/api/settings/scan-filters", json={"roles": ["analytics"], **draft_fields}).json()
    assert client.get("/api/settings").json()["search_profile"]["candidate_skills"] == initial["candidate_skills"]

    edited = {**draft_fields, "target_roles": ["Business Analyst"]}
    assert client.put("/api/settings/candidate-profile", json=edited).json() == edited
    settings = client.get("/api/settings").json()
    assert settings["scan_filters"] == filters
    assert settings["search_profile"] == {**initial, **edited}


def test_job_countries_and_cities_come_from_posting_locations(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    for role, location, legacy in [
        ("Multisite", "Hawthorne, CA; Windsor, Brisbane; London, Ontario, CAN", "US (Citizen)"),
        ("Travel", "Bengaluru, Karnataka, India; Paris, TX", "Australia (Relocate)"),
        ("Unspecified", "", "US (Citizen)"),
        ("Australian Offices", "AU - Melbourne; AU - Sydney (Australia)", ""),
        ("Australian Headquarters", "AU - HQ - NSW", ""),
        ("Remote", "Remote within Canada or United States", "Remote"),
    ]:
        response = client.post("/api/jobs", json={
            "company": "Example", "role": role, "location": location, "region": legacy,
        })
        assert response.status_code == 201

    jobs = {job["role"]: job["locations"] for job in client.get("/api/jobs?view=recent").json()}
    assert [(place["country"], place["city"]) for place in jobs["Multisite"]] == [
        ("United States", "Hawthorne"), ("Australia", "Brisbane"), ("Canada", "London"),
    ]
    assert [(place["country"], place["city"]) for place in jobs["Travel"]] == [
        ("India", "Bengaluru"), ("United States", "Paris"),
    ]
    assert jobs["Unspecified"] == []
    assert [(place["country"], place["city"]) for place in jobs["Australian Offices"]] == [
        ("Australia", "Melbourne"), ("Australia", "Sydney"),
    ]
    assert jobs["Australian Headquarters"] == [
        {"country": "Australia", "city": None, "remote": False},
    ]
    assert jobs["Remote"] == [
        {"country": "Canada", "city": None, "remote": True},
        {"country": "United States", "city": None, "remote": True},
    ]
    assert client.get("/api/jobs/facets").json()["regions"] == [
        "Australia", "Canada", "India", "United States",
    ]


def test_watchlist_dates_distinguish_confirmed_estimated_and_unlisted(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    today = date.today()
    previous = today - timedelta(days=150)
    confirmed = today + timedelta(days=45)
    source = "https://example.org/previous-intake"

    legacy = client.post("/api/watchlist", json={
        "company": "Example", "program": "Graduate program",
        "expected_open": "Check next February",
    }).json()
    assert legacy["opening"] is None

    url = f"/api/watchlist/{legacy['id']}"
    estimate = client.patch(url, json={
        "previous_open_date": previous.isoformat(), "previous_open_source": source,
    }).json()
    assert estimate["opening"] == {
        "kind": "estimated", "date": previous.replace(year=previous.year + 1).isoformat(),
        "source": source,
    }
    item = client.patch(url, json={"confirmed_open_date": confirmed.isoformat()}).json()
    assert item["opening"] == {"kind": "confirmed", "date": confirmed.isoformat(), "source": ""}
    assert client.get("/api/dashboard").json()["watchlist_highlights"][0]["opening"] == item["opening"]

    expired = client.patch(url, json={
        "confirmed_open_date": None, "previous_open_date": "2020-02-29",
    }).json()
    assert expired["opening"] is None
    assert expired["expected_open"] == "Check next February"


def test_existing_listings_move_to_review_only_once(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    board = client.get("/api/companies").json()[0]
    client.patch(f"/api/companies/{board['id']}", json={"targeted": True})
    job = client.post("/api/jobs", json={"company": "Other", "role": "Unreviewed"}).json()
    target = client.post("/api/jobs", json={
        "company": board["name"], "role": "Targeted role",
        "dedupe_key": f"{board['ats']}:{board['token']}:test",
    }).json()

    with db.db_session() as conn:
        conn.execute("UPDATE jobs SET bucket='tracked' WHERE id IN (?, ?)", (job["id"], target["id"]))
        conn.execute("DELETE FROM settings WHERE key='_listing_review_enabled'")

    db.init_db(db.DB_PATH)
    assert [row["id"] for row in client.get("/api/jobs?view=available").json()] == [target["id"]]
    assert client.post(f"/api/jobs/{job['id']}/add-to-listings").status_code == 200
    db.init_db(db.DB_PATH)
    assert {row["id"] for row in client.get("/api/jobs?view=available").json()} == {job["id"], target["id"]}


def test_employer_preferences_hide_existing_finds_without_losing_them(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    prefs = "/api/companies/preferences"
    catalog = client.get("/api/companies").json()
    assert client.get(prefs).json() == []
    assert len(catalog) == len(json.loads(cfg.STARTER_COMPANIES_PATH.read_text()))
    assert client.put(prefs, json={"name": "  Example   Labs ", "preference": "avoid"}).status_code == 204
    found = client.post("/api/jobs", json={"company": "EXAMPLE LABS", "role": "Graduate Engineer"}).json()
    applied = client.post("/api/jobs", json={
        "company": "Example Labs", "role": "Previous application", "status": "Applied",
    }).json()
    assert client.get("/api/jobs?view=recent").json() == []
    assert client.get("/api/jobs?bucket=new_find").json() == []
    assert client.get("/api/dashboard").json()["kpis"]["recent_count"] == 0
    assert client.get("/api/dashboard").json()["recent_new_finds"] == []
    assert client.post(f"/api/jobs/{found['id']}/add-to-listings").status_code == 409
    assert [job["id"] for job in client.get("/api/jobs?view=applications").json()] == [applied["id"]]

    assert client.put(prefs, json={"name": "example labs", "preference": None}).status_code == 204
    assert [job["id"] for job in client.get("/api/jobs?view=recent").json()] == [found["id"]]
    assert client.put(prefs, json={
        "name": "Example Labs", "preference": "favourite",
        "board": {"ats": "greenhouse", "token": "example-labs"},
    }).status_code == 204
    assert client.get(prefs).json() == [{"name": "Example Labs", "preference": "favourite"}]
    board = next(board for board in client.get("/api/companies").json() if board["token"] == "example-labs")
    assert board["enabled"] and board["targeted"]
    assert client.put(prefs, json={"name": "Example Labs", "preference": None}).status_code == 204
    restored = next(c for c in client.get("/api/companies").json() if c["id"] == board["id"])
    assert restored["enabled"] and not restored["targeted"]


def test_source_upgrade_respects_previous_choices(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("DELETE FROM companies WHERE name IN ('Amazon', 'Maincode', 'Optiver')")
        conn.execute("DELETE FROM settings WHERE key='_board_catalog'")
    client.put("/api/companies/preferences", json={"name": "Amazon", "preference": "avoid"})
    client.put("/api/companies/preferences", json={"name": "Maincode", "preference": "favourite"})
    for _ in range(2):
        db.init_db(tmp_path / "api_test.db")
    with db.db_session() as conn:
        enabled = {row["name"]: row["targeted"] for row in db.scan_companies(conn)}
    assert "Amazon" not in enabled and "Optiver" not in enabled
    assert enabled["Maincode"] is True
    assert len(client.get("/api/companies/preferences").json()) == 2


def test_new_starter_employers_are_added_once_to_an_existing_list(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    def names():
        db.init_db(tmp_path / "api_test.db")
        return {company["name"] for company in client.get("/api/companies").json()}

    with db.db_session() as conn:
        conn.execute("DELETE FROM companies WHERE ats='pageup' OR name='Optiver'")
        db.save_setting(conn, "_board_catalog", {"version": 2})
    assert {"Calvary Health Care", "Adobe"} <= names() and "Optiver" not in names()
    with db.db_session() as conn:
        conn.execute("DELETE FROM companies WHERE name='Calvary Health Care'")
    assert "Calvary Health Care" not in names()


def test_scan_reports_applications_without_duplicating_or_hiding_new_rounds(tmp_path: Path, monkeypatch) -> None:
    from app.schemas import ScanFilters, ScanTriggerRequest
    from app.services.scanner import FETCHERS
    from app.services.scheduler import ScanManager

    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled = (ats='virgin')")
        conn.execute("INSERT INTO scan_runs (started_at, status, trigger) VALUES ('2027-01-01','running','manual')")
    title = "Graduate Integration Engineer"
    for link, role in [("https://www.seek.com.au/job/123", title),
                       ("https://example.org/jobs/1?ref=email", "Graduate Software Engineer")]:
        response = client.post("/api/jobs", json={
            "company": "Virgin Australia", "role": role, "link": link,
            "status": "Applied", "location": "Brisbane (hybrid)",
        })
        assert response.status_code == 201

    def postings(_):
        return [
            {"id": str(i), "title": role, "location": city, "posted": posted, "desc": "",
             "url": f"https://example.org/jobs/{i}"}
            for i, (role, city, posted) in enumerate([
                (title, "Brisbane, QLD", None),
                ("Graduate Software Engineer", "Brisbane", None),
                (title, "Brisbane, QLD", "2099-01-01"),
                (title, "Sydney", None),
                ("Integration Engineer", "Sydney", None),
            ])
        ]

    monkeypatch.setitem(FETCHERS, "virgin", postings)
    request = ScanTriggerRequest(filters=ScanFilters(experience="graduate", location="Australia"))
    ScanManager()._run_scan_worker(1, request)
    run = client.get("/api/scans?limit=1").json()[0]
    assert run["status"] == "completed"
    assert run["summary"]["counts"]["postings"] == 5
    assert run["summary"]["counts"]["experience"] == 1
    assert [m["basis"] for m in run["summary"]["applied_matches"]] == ["employer_title_city", "posting"]
    assert {job["link"] for job in client.get("/api/jobs?view=recent").json()} == {
        "https://example.org/jobs/2", "https://example.org/jobs/3",
    }
    assert len(client.get("/api/jobs?view=applications").json()) == 2


def test_restart_starts_no_scan_and_keeps_new_finds(tmp_path, monkeypatch):
    from threading import Event
    from app.services.scanner import FETCHERS

    client = _make_client(tmp_path, monkeypatch)
    release = Event()

    def fetch(company):
        if company["id"] == 1:
            release.wait(5)
        return []

    monkeypatch.setitem(FETCHERS, "greenhouse", fetch)
    monkeypatch.setattr("app.services.scheduler.scan_companies", lambda conn: [
        {"id": i, "ats": "greenhouse", "name": str(i), "token": str(i), "targeted": False} for i in (1, 2)
    ])
    with db.db_session() as conn:
        db.save_setting(conn, "scan_filters", {"roles": ["Teacher"], "location": "Brisbane"})
        conn.execute("""INSERT INTO scan_runs (started_at, finished_at, status, trigger)
                        VALUES ('2026-01-01T01:00:00Z','2026-01-01T01:01:00Z','completed','manual')""")
        for key, bucket, status, applied in [
            ("pending", "new_find", "Not started", None),
            ("listing", "tracked", "Not started", None),
            ("skipped", "new_find", "Skipped", None),
            ("application", "tracked", "Applied", "2026-10-01"),
            ("returned", "new_find", "Not started", "2026-10-01"),
        ]:
            conn.execute(
                """INSERT INTO jobs (dedupe_key, company, role, bucket, status, applied_at, created_at, updated_at)
                   VALUES (?, 'Company', 'Graduate', ?, ?, ?, '2026-10-01', '2026-10-01')""",
                (key, bucket, status, applied),
            )
            conn.execute("INSERT INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, '2026-10-01')", (key,))
    with client:
        assert not client.get("/api/scans/status").json()["is_running"]
        assert [run["trigger"] for run in client.get("/api/scans").json()] == ["manual"]
        assert client.post("/api/scans/trigger", json={}).status_code == 200
        try:
            for _ in range(100):
                status = client.get("/api/scans/status").json()
                if status["completed"] == 1:
                    break
                time.sleep(0.01)
            assert status["phase"] == "boards" and status["total"] == 2 and status["completed"] == 1
            assert 0 < status["remaining_seconds"] <= 60
        finally:
            release.set()
        for _ in range(100):
            if not client.get("/api/scans/status").json()["is_running"]:
                break
            time.sleep(0.01)
        latest, previous = client.get("/api/scans").json()
        assert latest["trigger"] == "manual" and latest["status"] == "completed"
        assert latest["summary"]["filters"]["roles"] == ["Teacher"]
        assert latest["summary"]["filters"]["location"] == "Brisbane"
        with db.db_session() as conn:
            assert dict(conn.execute("SELECT dedupe_key, bucket FROM jobs")) == {
                "pending": "new_find", "listing": "tracked", "skipped": "new_find",
                "application": "tracked", "returned": "new_find",
            }
            assert {row[0] for row in conn.execute("SELECT key FROM seen_keys")} == {
                "pending", "listing", "skipped", "application", "returned",
            }
