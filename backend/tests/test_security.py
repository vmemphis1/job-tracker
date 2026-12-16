from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.config as config
import app.database as db


def test_rejects_requests_not_addressed_to_this_machine(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"host": "localhost:8000"}).status_code == 200
    # A DNS rebinding attack arrives with the attacker's own host name.
    assert client.get("/api/settings", headers={"host": "evil.example"}).status_code == 400


def test_rejects_writes_from_other_websites(client: TestClient) -> None:
    body = {"title": "x", "company": "y"}
    assert client.post("/api/tracker/manual", json=body, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/data/import", json={}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.delete("/api/data/hidden", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/tracker/manual", json=body, headers={"origin": "http://127.0.0.1:8000"}).status_code == 201


@pytest.mark.parametrize(
    "path",
    [
        "/..%2f..%2fbackend%2fpyproject.toml",
        "/%2e%2e/%2e%2e/backend/pyproject.toml",
        "/assets/..%2f..%2f..%2fbackend%2fpyproject.toml",
    ],
)
def test_front_end_route_cannot_read_files_outside_dist(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    dist = tmp_path / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "app.js").write_text("js")
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "pyproject.toml").write_text('name = "job-tracker-backend"')
    monkeypatch.setattr(config, "FRONTEND_DIST_DIR", dist)

    assert client.get("/assets/app.js").text == "js"
    assert client.get("/tracker").text == "<html>app</html>"
    assert "job-tracker-backend" not in client.get(path).text


def test_api_key_is_write_only(client: TestClient) -> None:
    base = client.get("/api/settings").json()["llm"]
    saved = client.put("/api/settings/llm", json={**base, "provider": "anthropic", "api_key": "sk-secret"}).json()
    assert saved["api_key"] == "" and saved["has_api_key"] is True
    assert "sk-secret" not in client.get("/api/settings").text
    assert "sk-secret" not in client.get("/api/data/export").text

    settings = client.get("/api/settings").json()["llm"]
    client.put("/api/settings/llm", json={**settings, "model": "claude-haiku"})
    with db.db_session() as conn:
        assert db.load_llm_config(conn).api_key == "sk-secret"

    cleared = client.put("/api/settings/llm", json={**settings, "clear_api_key": True}).json()
    assert cleared["has_api_key"] is False
    with db.db_session() as conn:
        assert db.load_llm_config(conn).api_key == ""


def test_database_is_private_and_outside_the_repo(client: TestClient, data_dir: Path) -> None:
    assert (data_dir / "jobs.db").stat().st_mode & 0o077 == 0
    default = config.default_data_dir()
    assert config.ROOT_DIR not in default.parents


def test_same_origin_writes_work_on_any_local_port(client: TestClient) -> None:
    body = {"title": "x", "company": "y"}
    ok = client.post("/api/tracker/manual", json=body, headers={"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:8765"})
    assert ok.status_code == 201
    spoof = client.post("/api/tracker/manual", json=body, headers={"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:9999"})
    assert spoof.status_code == 403
