"""The optional AI step, the automatic schedule and scans that were cut short."""
import json
import threading
from datetime import datetime

import httpx
import pytest

from app import database as db
from app.schemas import AiAssessmentResult, LlmConfig, ScanFilters, ScanTriggerRequest, ScheduleConfig, SearchProfile
from app.services import llm_service, scheduler
from tests.test_api import _make_client
from tests.test_discovery import posting, source

JOB = {"company": "Hospital", "role": "Registered Nurse", "location": "Brisbane", "track": "Healthcare", "description": "Care for patients"}


def service(monkeypatch, answer):
    """Stand in for an AI provider. Returns the requests it received."""
    requests, lock = [], threading.Lock()

    def respond(request):
        with lock:
            requests.append(request)
            number = len(requests)
        return answer(request, number)

    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(llm_service, "_client", lambda: client)
    return requests


def reply(**changes):
    text = json.dumps({"priority": "A", "fit": 5, "why_fits": "Recent placement", "watch_outs": "Needs registration",
                       "category": "Healthcare"} | changes)
    return httpx.Response(200, json={
        "choices": [{"message": {"content": text}}], "content": [{"type": "thinking"}, {"type": "text", "text": text}],
        "candidates": [{"content": {"parts": [{"text": text}]}}],
    })


@pytest.mark.parametrize("provider, address", [
    ("openai", "api.openai.com"), ("anthropic", "api.anthropic.com"), ("gemini", "generativelanguage.googleapis.com"),
    ("openai_compatible", "localhost"),
])
def test_each_provider_gets_a_request_it_accepts(monkeypatch, provider, address):
    requests = service(monkeypatch, lambda *_: reply())
    config = LlmConfig(provider=provider, api_key="secret", base_url="http://localhost:11434/v1" if address == "localhost" else "")
    result = llm_service.assess_job_with_llm(JOB, SearchProfile(), config)
    assert (result.priority, result.fit, result.track_or_theme) == ("A", 5, "Healthcare")
    request, = requests
    assert request.url.host == address and "secret" not in str(request.url)
    body = request.content.decode()
    assert llm_service.DEFAULT_MODELS[provider] in str(request.url) + body
    # Current hosted models turn away requests that set a temperature.
    assert ("temperature" in body) == (provider == "openai_compatible")


def test_an_unknown_category_keeps_the_one_from_the_scan(monkeypatch):
    service(monkeypatch, lambda *_: reply(category="Wizardry", fit="4 out of 5", priority="b"))
    result = llm_service.assess_job_with_llm(JOB, SearchProfile(), LlmConfig(provider="openai", api_key="secret"))
    assert (result.track_or_theme, result.fit, result.priority) == ("Healthcare", 4, "B")


def test_a_busy_service_is_asked_again_and_an_unusable_one_is_not(monkeypatch):
    waits = []
    monkeypatch.setattr(llm_service.time, "sleep", waits.append)
    config = LlmConfig(provider="openai", api_key="secret")
    requests = service(monkeypatch, lambda _, number: httpx.Response(429, headers={"retry-after": "7"}) if number == 1 else reply())
    results = list(llm_service.assess_jobs([JOB] * 6, SearchProfile(), config))
    assert len(results) == 6 and all(isinstance(result, AiAssessmentResult) for _, result in results)
    assert len(requests) == 7 and waits == [7]

    requests = service(monkeypatch, lambda *_: httpx.Response(401, text="Incorrect key secret"))
    with pytest.raises(llm_service.AiUnavailable) as failure:
        list(llm_service.assess_jobs([JOB] * 60, SearchProfile(), config))
    assert len(requests) < 20 and "secret" not in str(failure.value)

    # One reply that makes no sense only affects its own job.
    service(monkeypatch, lambda _, number: httpx.Response(200, json={}) if number == 1 else reply())
    results = [result for _, result in llm_service.assess_jobs([JOB] * 3, SearchProfile(), config)]
    assert sum(isinstance(result, Exception) for result in results) == 1


def test_withdrawn_default_models_are_replaced(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)

    def model(**config):
        with db.db_session() as conn:
            db.save_setting(conn, "llm_config", LlmConfig(**config).model_dump())
        return client.get("/api/settings").json()["llm_config"]["model"]

    for provider, name in db.OLD_MODELS:
        assert model(provider=provider, model=name) == ""
        assert model(provider=provider, model=name, base_url="https://proxy.example.org") == name
    assert model(provider="openai", model="my-own-choice") == "my-own-choice"


def test_a_key_only_goes_to_the_provider_it_was_entered_for(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    requests = service(monkeypatch, lambda *_: reply())
    config = client.put("/api/settings/llm", json={"enabled": True, "provider": "anthropic", "api_key": "secret"}).json()
    assert client.post("/api/settings/llm/test", json=config).json()["ok"]
    assert requests.pop().headers["x-api-key"] == "secret"
    changed = config | {"provider": "openai"}
    assert "No API key configured" in client.post("/api/settings/llm/test", json=changed).json()["detail"]
    assert client.put("/api/settings/llm", json=changed).json()["has_api_key"] is False
    assert not requests


def scan(client, **options):
    with db.db_session() as conn:
        run_id = conn.execute("INSERT INTO scan_runs (started_at,status,trigger) VALUES ('2026-01-01','running','manual')").lastrowid
    scheduler.ScanManager()._run_scan_worker(run_id, ScanTriggerRequest(filters=ScanFilters(), **options))
    run = client.get("/api/scans?limit=1").json()[0]
    assert run["status"] == "completed", run["log_text"]
    return run["summary"]


def test_jobs_are_saved_before_the_ai_reads_them(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    client.put("/api/settings/llm", json={"enabled": True, "provider": "openai", "api_key": "secret"})
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
    rows = [posting("1", "One", "Nurse"), posting("2", "Two", "Teacher"), posting("3", "Three", "Chef")]
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source(rows)])

    def assess(jobs, *_):
        saved = {job["company"]: job for job in client.get("/api/jobs?bucket=new_find").json()}
        assert set(saved) == {"One", "Two", "Three"}
        monkeypatch.setattr("app.routers.jobs.utc_now_iso", lambda: "2030-01-01T00:00:00+00:00")
        client.patch(f"/api/jobs/{saved['Two']['id']}", json={"why_fits": "My own words"})
        result = AiAssessmentResult(priority="A", fit=5, why_fits="Recent placement", watch_outs="", track_or_theme="Healthcare")
        yield jobs[0], result
        yield jobs[1], result
        raise llm_service.AiUnavailable("The AI service did not accept the API key (401).")

    monkeypatch.setattr(scheduler, "assess_jobs", assess)
    summary = scan(client, auto_assess_ai=True)
    assert summary["ai_assessed"] == 2 and "Assessment stopped" in summary["ai_errors"][0]
    jobs = {job["company"]: (job["why_fits"], job["fit"]) for job in client.get("/api/jobs?bucket=new_find").json()}
    assert jobs["One"] == ("Recent placement", 5) and jobs["Two"] == ("My own words", None)
    assert jobs["Three"][1] is None


def test_a_wide_search_only_asks_about_the_best_jobs(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    client.put("/api/settings/llm", json={"enabled": True, "provider": "openai", "api_key": "secret"})
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
    monkeypatch.setattr(scheduler, "ASSESSED_JOBS", 2)
    rows = [posting(str(n), f"Clinic {n}", "Nurse") for n in range(5)]
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source(rows)])
    asked = []
    monkeypatch.setattr(scheduler, "assess_jobs", lambda jobs, *_: asked.extend(jobs) or iter(()))
    scan(client, auto_assess_ai=True)
    priorities = [job["priority"] for job in client.get("/api/jobs?bucket=new_find").json()]
    assert len(priorities) == 5 and [job["priority"] for job in asked] == sorted(priorities)[:2]


@pytest.mark.parametrize("since, now, due", [
    ("2026-12-21 08:29", "2026-12-21 08:30", True),  # A Monday
    ("2026-12-21 08:30", "2026-12-21 08:31", False),  # It started a minute ago.
    ("2026-12-21 08:00", "2026-12-21 08:29", False),
    ("2026-12-20 22:00", "2026-12-21 10:15", True),  # The computer was asleep at the time.
    ("2026-12-21 09:00", "2026-12-23 09:00", False),  # Only Mondays are chosen.
    ("2026-12-21 09:00", "2026-12-28 08:45", True),
])
def test_a_scheduled_scan_starts_once_and_catches_up_after_sleep(since, now, due):
    schedule = ScheduleConfig(enabled=True, days_of_week=[0], hour=8, minute=30)
    assert scheduler.scan_due(schedule, datetime.fromisoformat(since), datetime.fromisoformat(now)) is due


def test_a_scan_that_the_app_took_down_with_it_is_closed(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.executemany("INSERT INTO scan_runs (started_at, status, trigger) VALUES ('2026-01-01', ?, 'manual')", [("running",), ("completed",)])
    scheduler.close_interrupted_scans()
    runs = client.get("/api/scans").json()
    assert [run["status"] for run in runs] == ["completed", "failed"]
    assert runs[1]["log_text"] == "The app closed before this scan finished."


def test_the_history_of_a_large_scan_stays_short(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source([posting(str(n), f"Clinic {n}", "Nurse") for n in range(250)])])
    summary = scan(client)
    assert len(summary["flagged_job_items"]) == scheduler.LISTED_JOBS
    assert client.get("/api/scans?limit=1").json()[0]["flagged_jobs"] == len(client.get("/api/jobs?bucket=new_find").json()) == 250
