from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from app import config, secret_store
from app.schemas import AllSettings, LlmConfig, Profile, SyncConfig
from app.services.text import utc_now_iso

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    ats TEXT NOT NULL,
    token TEXT NOT NULL COLLATE NOCASE,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_synced_at TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (ats, token)
);

CREATE TABLE IF NOT EXISTS postings (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    company_id INTEGER REFERENCES companies(id) ON DELETE SET NULL,
    source TEXT NOT NULL,
    ext_id TEXT NOT NULL DEFAULT '',
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    posted_at TEXT,
    seniority TEXT NOT NULL DEFAULT 'mid',
    workplace TEXT NOT NULL DEFAULT 'onsite',
    employment_type TEXT NOT NULL DEFAULT 'full_time',
    salary TEXT NOT NULL DEFAULT '',
    years_required INTEGER,
    description TEXT NOT NULL DEFAULT '',
    description_fetched INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL DEFAULT '',
    baseline INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    closed_at TEXT,
    viewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_postings_company ON postings(company_id);
CREATE INDEX IF NOT EXISTS idx_postings_closed ON postings(closed_at);
CREATE INDEX IF NOT EXISTS idx_postings_posted ON postings(posted_at);
CREATE INDEX IF NOT EXISTS idx_postings_first_seen ON postings(first_seen_at);

CREATE VIRTUAL TABLE IF NOT EXISTS postings_fts USING fts5(
    title, company, location, department, description,
    content='postings', content_rowid='id',
    tokenize='porter unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS postings_fts_insert AFTER INSERT ON postings BEGIN
    INSERT INTO postings_fts(rowid, title, company, location, department, description)
    VALUES (new.id, new.title, new.company, new.location, new.department, new.description);
END;
CREATE TRIGGER IF NOT EXISTS postings_fts_delete AFTER DELETE ON postings BEGIN
    INSERT INTO postings_fts(postings_fts, rowid, title, company, location, department, description)
    VALUES ('delete', old.id, old.title, old.company, old.location, old.department, old.description);
END;
CREATE TRIGGER IF NOT EXISTS postings_fts_update
AFTER UPDATE OF title, company, location, department, description ON postings BEGIN
    INSERT INTO postings_fts(postings_fts, rowid, title, company, location, department, description)
    VALUES ('delete', old.id, old.title, old.company, old.location, old.department, old.description);
    INSERT INTO postings_fts(rowid, title, company, location, department, description)
    VALUES (new.id, new.title, new.company, new.location, new.department, new.description);
END;

CREATE TABLE IF NOT EXISTS hidden (
    key TEXT PRIMARY KEY,
    hidden_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    posting_id INTEGER NOT NULL UNIQUE REFERENCES postings(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'saved',
    notes TEXT NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    follow_up_on TEXT,
    closes_on TEXT,
    applied_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS application_events (
    id INTEGER PRIMARY KEY,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_app ON application_events(application_id);

CREATE TABLE IF NOT EXISTS assessments (
    posting_id INTEGER PRIMARY KEY REFERENCES postings(id) ON DELETE CASCADE,
    fit INTEGER NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    why_fits TEXT NOT NULL DEFAULT '',
    watch_outs TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_searches (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    last_viewed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    trigger TEXT NOT NULL,
    status TEXT NOT NULL,
    companies INTEGER NOT NULL DEFAULT 0,
    postings INTEGER NOT NULL DEFAULT 0,
    new_postings INTEGER NOT NULL DEFAULT 0,
    closed_postings INTEGER NOT NULL DEFAULT 0,
    errors_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


@lru_cache(maxsize=512)
def _compile(pattern: str) -> re.Pattern[str] | None:
    try:
        return re.compile(pattern, re.I)
    except re.error:
        return None


def _re_match(pattern: str | None, value: str | None) -> int:
    if pattern is None or value is None:
        return 0
    compiled = _compile(pattern)
    return 1 if compiled and compiled.search(value) else 0


def db_path() -> Path:
    return config.DB_PATH


def get_connection(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    if not path.parent.exists():
        path.parent.mkdir(parents=True, mode=0o700)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    _restrict_to_owner(path)
    conn.row_factory = sqlite3.Row
    conn.create_function("re_match", 2, _re_match, deterministic=True)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


@contextmanager
def db_session(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: Path | None = None) -> None:
    with db_session(path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _restrict_to_owner(path: Path) -> None:
    """The database holds personal notes and, without a keychain, an API key, so only the owner may read it."""
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            if candidate.exists():
                os.chmod(candidate, 0o600)
        except OSError:
            pass


# ------------------------------------------------------------------ settings


def load_setting(conn: sqlite3.Connection, key: str) -> dict:
    row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value_json"]) if row else {}


def save_setting(conn: sqlite3.Connection, key: str, value: dict) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)",
        (key, json.dumps(value), utc_now_iso()),
    )


LLM_RESPONSE_ONLY_FIELDS = {"has_api_key", "clear_api_key"}


def load_llm_config(conn: sqlite3.Connection) -> LlmConfig:
    """The AI settings including the key, for server-side use only. Never return this from the API."""
    raw = load_setting(conn, "llm")
    cfg = LlmConfig.model_validate(raw) if raw else LlmConfig()
    stored_key = secret_store.get_key()
    if stored_key is None:
        return cfg  # No keychain: the key lives in the database.
    if cfg.api_key:
        # A key saved while no keychain was available: move it now.
        if secret_store.set_key(cfg.api_key):
            save_llm_config(conn, cfg)
        return cfg
    return cfg.model_copy(update={"api_key": stored_key})


def save_llm_config(conn: sqlite3.Connection, cfg: LlmConfig) -> None:
    """Saves the AI settings, putting the key in the keychain when one is available."""
    key = cfg.api_key.strip()
    stored = cfg.model_dump(exclude=LLM_RESPONSE_ONLY_FIELDS)
    stored["api_key"] = "" if secret_store.set_key(key) else key
    save_setting(conn, "llm", stored)


def public_llm_config(cfg: LlmConfig) -> LlmConfig:
    """The AI settings as the browser may see them: whether a key is set, but never the key."""
    return cfg.model_copy(update={"api_key": "", "has_api_key": bool(cfg.api_key), "clear_api_key": False})


def load_profile(conn: sqlite3.Connection) -> Profile:
    raw = load_setting(conn, "profile")
    return Profile.model_validate(raw) if raw else Profile()


def load_sync_config(conn: sqlite3.Connection) -> SyncConfig:
    raw = load_setting(conn, "sync")
    return SyncConfig.model_validate(raw) if raw else SyncConfig()


def get_all_settings(conn: sqlite3.Connection) -> AllSettings:
    return AllSettings(
        profile=load_profile(conn),
        sync=load_sync_config(conn),
        llm=load_llm_config(conn),
        data_dir=str(config.DATA_DIR),
    )
