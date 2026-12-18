from __future__ import annotations

from pathlib import Path

import httpx
import pytest

import app.database as db
from app.services import scanner
from tests.test_api import _make_client


def test_rejects_requests_not_addressed_to_this_machine(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"host": "localhost:8000"}).status_code == 200
    # A rebinding attack arrives with the attacker's own host name.
    assert client.get("/api/settings", headers={"host": "evil.example"}).status_code == 400


def test_rejects_writes_from_other_websites(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    hostile = client.post("/api/jobs", json={"company": "x", "role": "y"}, headers={"origin": "https://evil.example"})
    assert hostile.status_code == 403
    upload = client.post(
        "/api/excel/import",
        files={"file": ("a.xlsx", b"PK", "application/octet-stream")},
        headers={"origin": "https://evil.example"},
    )
    assert upload.status_code == 403
    own = client.post(
        "/api/jobs",
        json={"bucket": "tracked", "company": "Acme", "role": "Engineer"},
        headers={"origin": "http://127.0.0.1:8000"},
    )
    assert own.status_code == 201


@pytest.mark.parametrize(
    "path",
    [
        "/..%2f..%2fbackend%2fpyproject.toml",
        "/%2e%2e/%2e%2e/backend/pyproject.toml",
        "/assets/..%2f..%2f..%2fbackend%2fpyproject.toml",
    ],
)
def test_front_end_route_cannot_read_files_outside_dist(tmp_path: Path, monkeypatch, path: str) -> None:
    import app.main as main

    dist = tmp_path / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "logo.svg").write_text("<svg/>")
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "pyproject.toml").write_text('name = "job-tracker-backend"')
    monkeypatch.setattr(main, "FRONTEND_DIST_DIR", dist)
    client = _make_client(tmp_path, monkeypatch)

    assert client.get("/logo.svg").text == "<svg/>"
    assert client.get("/applications").text == "<html>app</html>"
    response = client.get(path)
    assert "job-tracker-backend" not in response.text


def test_api_key_is_write_only(tmp_path: Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)
    base = client.get("/api/settings").json()["llm_config"]

    saved = client.put("/api/settings/llm", json={**base, "provider": "anthropic", "api_key": "sk-secret"}).json()
    assert saved["api_key"] == "" and saved["has_api_key"] is True

    settings = client.get("/api/settings").json()["llm_config"]
    assert settings["api_key"] == "" and settings["has_api_key"] is True
    assert "sk-secret" not in client.get("/api/settings").text

    # Saving other fields with a blank key keeps the saved key.
    client.put("/api/settings/llm", json={**settings, "model": "claude-haiku"})
    with db.db_session() as conn:
        assert db.load_llm_config(conn).api_key == "sk-secret"

    # Clearing removes it.
    cleared = client.put("/api/settings/llm", json={**settings, "clear_api_key": True}).json()
    assert cleared["has_api_key"] is False
    with db.db_session() as conn:
        assert db.load_llm_config(conn).api_key == ""


def test_gemini_connection_explains_denied_access_without_echoing_key(monkeypatch):
    from app.schemas import LlmConfig
    from app.services import llm_service

    def denied(self, url, **kwargs):
        return httpx.Response(403, json={"error": {"message": "key test-secret", "details": [
            {"reason": "API_KEY_SERVICE_BLOCKED"}]}})

    monkeypatch.setattr(httpx.Client, "post", denied)
    with pytest.raises(ValueError, match="API restrictions") as exc:
        llm_service.test_llm_connection(LlmConfig(provider="gemini", api_key="test-secret"))
    assert "test-secret" not in str(exc.value)


def test_database_file_is_private_to_the_owner(tmp_path: Path, monkeypatch) -> None:
    _make_client(tmp_path, monkeypatch)
    assert (tmp_path / "api_test.db").stat().st_mode & 0o077 == 0


def test_scanner_only_contacts_job_board_apis() -> None:
    scanner._check_destination(httpx.Request("GET", "https://api.lever.co/v0/postings/acme"))
    for url in (
        "http://api.lever.co/v0/postings/acme",
        "https://evil.example/steal",
        "https://169.254.169.254/latest/meta-data",
    ):
        with pytest.raises(scanner.DisallowedHostError):
            scanner._check_destination(httpx.Request("GET", url))


def test_board_tokens_stay_one_path_segment() -> None:
    assert scanner.seg("acme/../../x?y=1#z") == "acme%2F..%2F..%2Fx%3Fy%3D1%23z"
