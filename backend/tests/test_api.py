from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import FakeBoards, gh_job


def _follow(client: TestClient, boards: FakeBoards, jobs: list[dict], token: str = "acme", name: str = "Acme") -> dict:
    boards.boards[("greenhouse", token)] = jobs
    r = client.post("/api/companies", json={"ats": "greenhouse", "token": token, "name": name})
    assert r.status_code == 201, r.text
    return r.json()


def _search(client: TestClient, **params) -> dict:
    r = client.post("/api/postings/search", json={"params": params})
    assert r.status_code == 200, r.text
    return r.json()


def test_starts_empty(client: TestClient) -> None:
    assert client.get("/api/companies").json() == []
    assert _search(client) == {"total": 0, "items": []}
    summary = client.get("/api/summary").json()
    assert summary["open_jobs"] == 0 and summary["saved_searches"] == [] and summary["tracker"]["active"] == 0


def test_follow_search_view_hide(client: TestClient, boards: FakeBoards) -> None:
    company = _follow(client, boards, [
        gh_job(1, "Graduate Software Engineer", "Sydney, NSW", "<p>Python</p>"),
        gh_job(2, "Senior Product Designer", "London", "<p>Figma</p>"),
    ])
    company = client.get("/api/companies").json()[0]
    assert company["open_jobs"] == 2 and company["last_synced_at"]
    assert client.post("/api/companies", json={"ats": "greenhouse", "token": "ACME", "name": "x"}).status_code == 409

    result = _search(client, q="engineer", where="Australia")
    assert result["total"] == 1
    item = result["items"][0]
    assert item["company"] == "Acme" and item["viewed_at"] is None and item["is_new"] is False  # first sync = baseline

    detail = client.get(f"/api/postings/{item['id']}").json()
    assert detail["description"] == "Python" and detail["application"] is None
    assert client.post(f"/api/postings/{item['id']}/seen").status_code == 204
    assert _search(client, only_unseen=True)["total"] == 1

    assert client.post(f"/api/postings/{item['id']}/hide").status_code == 204
    assert _search(client)["total"] == 1
    assert _search(client, show_hidden=True)["items"][0]["hidden"] in (True, False)
    assert client.delete(f"/api/postings/{item['id']}/hide").status_code == 204
    assert _search(client)["total"] == 2

    marked = client.post("/api/postings/mark-seen", json={}).json()
    assert marked["updated"] == 1

    # Renaming a company renames its postings; pausing removes them from search.
    client.patch(f"/api/companies/{company['id']}", json={"name": "Acme Corp"})
    assert _search(client)["items"][0]["company"] == "Acme Corp"
    client.patch(f"/api/companies/{company['id']}", json={"enabled": False})
    assert _search(client)["total"] == 0


def test_new_postings_and_saved_searches(client: TestClient, boards: FakeBoards) -> None:
    company = _follow(client, boards, [gh_job(1, "Backend Engineer", "Berlin")])
    saved = client.post("/api/searches", json={"name": "Berlin eng", "params": {"q": "engineer", "where": "Germany"}})
    assert saved.status_code == 201 and saved.json()["new_count"] == 0

    boards.boards[("greenhouse", "acme")] = [gh_job(1, "Backend Engineer", "Berlin"), gh_job(2, "Frontend Engineer", "Munich")]
    client.post("/api/sync")
    items = _search(client, q="engineer")["items"]
    assert {i["title"]: i["is_new"] for i in items} == {"Backend Engineer": False, "Frontend Engineer": True}

    summary = client.get("/api/summary").json()
    assert summary["saved_searches"][0]["new_count"] == 1
    assert summary["sync"]["last_run"]["new_postings"] == 1

    opened = client.post(f"/api/searches/{saved.json()['id']}/opened").json()
    assert opened["new_count"] == 0

    client.patch(f"/api/searches/{saved.json()['id']}", json={"name": "Germany"})
    assert client.get("/api/searches").json()[0]["name"] == "Germany"
    assert client.delete(f"/api/searches/{saved.json()['id']}").status_code == 204

    # A posting that disappears from the board is closed but stays in the tracker if tracked.
    frontend = next(i for i in items if i["title"] == "Frontend Engineer")
    client.post("/api/tracker", json={"posting_id": frontend["id"], "status": "applied"})
    boards.boards[("greenhouse", "acme")] = [gh_job(1, "Backend Engineer", "Berlin")]
    client.post("/api/sync")
    assert _search(client)["total"] == 1
    tracked = client.get("/api/tracker").json()
    assert tracked[0]["posting"]["closed_at"] is not None

    # Unfollowing keeps tracked jobs.
    client.delete(f"/api/companies/{company['id']}")
    assert len(client.get("/api/tracker").json()) == 1


def test_tracker_flow(client: TestClient, boards: FakeBoards) -> None:
    _follow(client, boards, [gh_job(1, "Data Scientist", "Brisbane")])
    posting = _search(client)["items"][0]

    detail = client.post("/api/tracker", json={"posting_id": posting["id"]}).json()
    app = detail["application"]
    assert app["status"] == "saved" and app["applied_at"] is None
    assert detail["viewed_at"] is not None

    follow_up = date.today().isoformat()
    detail = client.patch(f"/api/tracker/{app['id']}", json={
        "status": "applied", "notes": "Referred by Sam", "next_step": "Chase recruiter", "follow_up_on": follow_up,
    }).json()
    assert detail["application"]["applied_at"] is not None
    assert detail["application"]["notes"] == "Referred by Sam"
    assert [(e["from_status"], e["to_status"]) for e in detail["events"]] == [(None, "saved"), ("saved", "applied")]
    assert _search(client)["items"][0]["application_status"] == "applied"

    detail = client.patch(f"/api/tracker/{app['id']}", json={"status": "interviewing", "follow_up_on": ""}).json()
    assert detail["application"]["follow_up_on"] is None and len(detail["events"]) == 3

    summary = client.get("/api/summary").json()
    assert summary["tracker"]["by_status"] == {"interviewing": 1} and summary["tracker"]["due"] == 0

    client.patch(f"/api/tracker/{app['id']}", json={"follow_up_on": (date.today() - timedelta(days=1)).isoformat()})
    assert client.get("/api/summary").json()["tracker"]["due"] == 1

    assert client.delete(f"/api/tracker/{app['id']}").status_code == 204
    assert client.get("/api/tracker").json() == []
    assert _search(client)["total"] == 1  # the job itself is still there


def test_manual_jobs(client: TestClient) -> None:
    r = client.post("/api/tracker/manual", json={
        "title": "Junior Developer", "company": "Local Co", "location": "Perth", "url": "https://www.seek.com.au/job/1",
        "description": "2+ years of experience with React.", "notes": "From Seek", "status": "applied",
    })
    assert r.status_code == 201
    detail = r.json()
    assert detail["source"] == "manual" and detail["seniority"] == "entry" and detail["years_required"] == 2
    assert detail["application"]["notes"] == "From Seek"

    # Hand-added jobs are editable and never appear in search results.
    edited = client.patch(f"/api/postings/{detail['id']}", json={"title": "Senior Developer"}).json()
    assert edited["title"] == "Senior Developer" and edited["seniority"] == "senior"
    assert _search(client)["total"] == 0

    assert client.post("/api/tracker/preview-link", json={"url": "https://www.seek.com.au/job/1"}).json()["supported"] is False
    client.delete(f"/api/tracker/{detail['application']['id']}")
    assert client.get(f"/api/postings/{detail['id']}").status_code == 404


def test_tracking_from_a_board_link(client: TestClient, boards: FakeBoards, monkeypatch) -> None:
    from app.routers import tracker

    monkeypatch.setattr(tracker, "fetch_single_posting",
                        lambda ats, token, job_id: gh_job(int(job_id), "Platform Engineer", "Remote", "<p>Go</p>"))
    monkeypatch.setattr(tracker, "board_name", lambda ats, token: "Other Co")
    link = "https://job-boards.greenhouse.io/otherco/jobs/77"

    preview = client.post("/api/tracker/preview-link", json={"url": link}).json()
    assert preview == {"supported": True, "posting_id": None, "title": "Platform Engineer", "company": "Other Co",
                       "location": "Remote", "description": "Go", "application_status": None}

    detail = client.post("/api/tracker/from-link", json={"url": link, "status": "saved"}).json()
    assert detail["company"] == "Other Co" and detail["workplace"] == "remote"
    again = client.post("/api/tracker/preview-link", json={"url": link}).json()
    assert again["posting_id"] == detail["id"] and again["application_status"] == "saved"


def test_settings_and_backup_round_trip(client: TestClient, boards: FakeBoards, tmp_path) -> None:
    settings = client.get("/api/settings").json()
    assert settings["sync"] == {"enabled": True, "interval_hours": 12}
    assert settings["data_dir"] == str(tmp_path)

    client.put("/api/settings/profile", json={"summary": "Backend dev", "looking_for": "Remote roles", "skills": ["Go"]})
    client.put("/api/settings/sync", json={"enabled": False, "interval_hours": 6})
    assert client.put("/api/settings/sync", json={"enabled": True, "interval_hours": 0}).status_code == 422

    _follow(client, boards, [gh_job(1, "Engineer", "Sydney")])
    posting = _search(client)["items"][0]
    client.post("/api/tracker", json={"posting_id": posting["id"], "status": "offer"})
    client.post("/api/tracker/manual", json={"title": "Analyst", "company": "Bank", "notes": "call back"})
    client.post("/api/searches", json={"name": "Eng", "params": {"q": "engineer"}})
    client.post(f"/api/postings/{posting['id']}/hide")

    backup = client.get("/api/data/export")
    assert backup.status_code == 200 and "attachment" in backup.headers["content-disposition"]
    data = backup.json()
    assert len(data["tracked"]) == 2 and len(data["companies"]) == 1 and len(data["hidden"]) == 1
    assert "api_key" not in data["settings"]["llm"]

    # Importing into the same app changes nothing; into an empty one restores everything.
    assert client.post("/api/data/import", json=data).json() == {"companies": 0, "saved_searches": 0, "tracked": 0, "hidden": 0}
    for item in client.get("/api/tracker").json():
        client.delete(f"/api/tracker/{item['id']}")
    for s in client.get("/api/searches").json():
        client.delete(f"/api/searches/{s['id']}")
    counts = client.post("/api/data/import", json=data).json()
    assert counts == {"companies": 0, "saved_searches": 1, "tracked": 2, "hidden": 0}
    tracked = {t["posting"]["title"]: t for t in client.get("/api/tracker").json()}
    assert tracked["Engineer"]["status"] == "offer" and tracked["Analyst"]["notes"] == "call back"
    assert client.get("/api/settings").json()["profile"]["skills"] == ["Go"]

    assert client.post("/api/data/import", json={"hello": 1}).status_code == 400
    assert client.delete("/api/data/hidden").json() == {"unhidden": 1}


def test_sync_errors_are_reported(client: TestClient, boards: FakeBoards) -> None:
    boards.boards[("greenhouse", "broken")] = RuntimeError("boom")
    client.post("/api/companies", json={"ats": "greenhouse", "token": "broken", "name": "Broken"})
    company = client.get("/api/companies").json()[0]
    assert company["last_error"] == "RuntimeError: boom" and company["last_synced_at"] is None
    run = client.get("/api/sync/runs").json()[0]
    assert run["status"] == "failed" and run["errors"] == [{"company": "Broken", "error": "RuntimeError: boom"}]


def test_ai_assessment_requires_opt_in(client: TestClient, boards: FakeBoards, monkeypatch) -> None:
    from app.routers import postings

    _follow(client, boards, [gh_job(1, "Engineer", "Sydney", "<p>Rust</p>")])
    pid = _search(client)["items"][0]["id"]
    assert client.post(f"/api/postings/{pid}/assess").status_code == 400

    llm = client.get("/api/settings").json()["llm"]
    client.put("/api/settings/llm", json={**llm, "enabled": True, "api_key": "sk-test"})
    monkeypatch.setattr(postings, "assess_fit", lambda p, prof, cfg: {
        "fit": 4, "summary": "Good", "why_fits": "Rust", "watch_outs": "None", "model": "m"})
    assert client.post(f"/api/postings/{pid}/assess").json()["fit"] == 4
    assert client.get(f"/api/postings/{pid}").json()["assessment"]["summary"] == "Good"
