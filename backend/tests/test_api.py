from __future__ import annotations

import io
import json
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
    assert len(r_cos.json()) == 134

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
    assert dash["kpis"]["tracked_total"] == 2
    assert dash["kpis"]["applications_total"] == 1
    assert dash["kpis"]["listings_total"] == 1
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


def test_applications_vs_listings_and_new_finds_rollover(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    # 1. Tracked 'Not started' belongs in listings, not applications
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

    # 3. New find today stays in view=new_finds; new find from yesterday rolls over into view=listings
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

    assert [j["id"] for j in client.get("/api/jobs?view=new_finds").json()] == [nf_today_id]
    assert [j["id"] for j in client.get("/api/jobs?view=listings").json()] == [nf_old_id]

    dash = client.get("/api/dashboard").json()
    assert dash["kpis"]["applications_total"] == 1
    assert dash["kpis"]["rejected_count"] == 1
    assert dash["kpis"]["listings_total"] == 1
    assert dash["kpis"]["new_finds_unreviewed"] == 1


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
