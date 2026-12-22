from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator

from app import secret_store
from app.config import DB_PATH, STARTER_COMPANIES_PATH
from app.schemas import AllSettings, LlmConfig, ScanFilters, ScheduleConfig, SearchProfile
from app.seed_data import default_llm_config, default_schedule_config, default_search_profile

# Raise this when starter employers are added, and give the new ones this version.
BOARD_CATALOG = 3


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def local_today_iso() -> str:
    return date.today().isoformat()


def employer_key(name: str | None) -> str:
    return " ".join((name or "").split()).casefold()


def scan_companies(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT c.*, p.preference
           FROM companies c LEFT JOIN employer_preferences p ON p.name_key=employer_key(c.name)
           WHERE c.enabled=1 AND coalesce(p.preference, '')!='avoid'"""
    )
    return [dict(row) | {"targeted": bool(row["targeted"] or row["preference"] == "favourite")} for row in rows]


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    _restrict_to_owner(path)
    conn.row_factory = sqlite3.Row
    conn.create_function("employer_key", 1, employer_key, deterministic=True)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bucket TEXT NOT NULL DEFAULT 'tracked',
    dedupe_key TEXT UNIQUE,
    priority TEXT NOT NULL DEFAULT 'B',
    fit INTEGER,
    company TEXT NOT NULL,
    role TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT '',
    track TEXT NOT NULL DEFAULT '',
    level TEXT NOT NULL DEFAULT '',
    why_fits TEXT NOT NULL DEFAULT '',
    watch_outs TEXT NOT NULL DEFAULT '',
    pay TEXT NOT NULL DEFAULT '',
    posted_date TEXT,
    closes_date TEXT,
    found_date TEXT,
    source TEXT NOT NULL DEFAULT 'Manual',
    link TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Not started',
    notes TEXT NOT NULL DEFAULT '',
    years_required INTEGER,
    description TEXT NOT NULL DEFAULT '',
    applied_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_bucket ON jobs(bucket);
CREATE INDEX IF NOT EXISTS idx_jobs_region ON jobs(region);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_closes ON jobs(closes_date);

CREATE TABLE IF NOT EXISTS watchlist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    priority TEXT NOT NULL DEFAULT 'B',
    company TEXT NOT NULL,
    program TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    track TEXT NOT NULL DEFAULT '',
    expected_open TEXT NOT NULL DEFAULT '',
    why_watch TEXT NOT NULL DEFAULT '',
    eligibility_notes TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Watching',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phd_listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bucket TEXT NOT NULL DEFAULT 'tracked',
    dedupe_key TEXT UNIQUE,
    priority TEXT NOT NULL DEFAULT 'B',
    fit INTEGER,
    university TEXT NOT NULL,
    project TEXT NOT NULL,
    program TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    theme TEXT NOT NULL DEFAULT '',
    why_fits TEXT NOT NULL DEFAULT '',
    watch_outs TEXT NOT NULL DEFAULT '',
    stipend TEXT NOT NULL DEFAULT 'Not stated',
    start_by TEXT NOT NULL DEFAULT 'Not stated',
    closes_text TEXT NOT NULL DEFAULT 'Not stated',
    closes_date TEXT,
    how_to_apply TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    link_label TEXT NOT NULL DEFAULT 'Open page',
    source TEXT NOT NULL DEFAULT 'Manual',
    matched_reason TEXT NOT NULL DEFAULT '',
    posted_date TEXT,
    status TEXT NOT NULL DEFAULT 'Not started',
    notes TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_phd_bucket ON phd_listings(bucket);
CREATE INDEX IF NOT EXISTS idx_phd_closes ON phd_listings(closes_date);

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    ats TEXT NOT NULL,
    token TEXT NOT NULL,
    sector TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    last_scanned_at TEXT,
    last_job_count INTEGER,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(ats, token)
);

CREATE TABLE IF NOT EXISTS employer_preferences (
    name_key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    preference TEXT NOT NULL CHECK (preference IN ('favourite', 'avoid'))
);

CREATE TABLE IF NOT EXISTS seen_keys (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    first_seen_date TEXT NOT NULL,
    PRIMARY KEY (kind, key)
);

CREATE TABLE IF NOT EXISTS job_details (
    key TEXT PRIMARY KEY,
    detail_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scan_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    trigger TEXT NOT NULL DEFAULT 'manual',
    include_jobs INTEGER NOT NULL DEFAULT 1,
    include_phd INTEGER NOT NULL DEFAULT 1,
    total_scanned INTEGER NOT NULL DEFAULT 0,
    new_seen INTEGER NOT NULL DEFAULT 0,
    flagged_jobs INTEGER NOT NULL DEFAULT 0,
    flagged_phd INTEGER NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    log_text TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None, seed_companies: bool = True) -> None:
    now = utc_now_iso()
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        for table, column, definition in (
            ("jobs", "detail_loaded", "INTEGER NOT NULL DEFAULT 0"),
            ("watchlist_items", "closes_date", "TEXT NOT NULL DEFAULT ''"),
            ("watchlist_items", "confirmed_open_date", "TEXT"),
            ("watchlist_items", "checked_at", "TEXT"),
            ("watchlist_items", "posting_link", "TEXT"),
            ("watchlist_items", "previous_open_date", "TEXT"),
            ("watchlist_items", "previous_open_source", "TEXT NOT NULL DEFAULT ''"),
            ("companies", "targeted", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if column not in {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

        # Ensure default settings exist
        defaults = {
            "search_profile": default_search_profile().model_dump(),
            "llm_config": default_llm_config().model_dump(exclude=LLM_RESPONSE_ONLY_FIELDS),
            "schedule_config": default_schedule_config().model_dump(),
        }
        for key, val in defaults.items():
            row = conn.execute("SELECT 1 FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                    (key, json.dumps(val), now),
                )

        # Add only newly introduced sources on upgrade. Never restore removed boards or overwrite preferences.
        if seed_companies and STARTER_COMPANIES_PATH.exists():
            count = conn.execute("SELECT COUNT(*) AS c FROM companies").fetchone()["c"]
            seeded_flag = conn.execute("SELECT 1 FROM settings WHERE key = '_companies_seeded'").fetchone()
            version = load_setting(conn, "_board_catalog").get("version", 1 if count or seeded_flag else 0)
            if version < BOARD_CATALOG:
                companies = json.loads(STARTER_COMPANIES_PATH.read_text(encoding="utf-8"))
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO companies (name, ats, token, sector, enabled, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 1, ?, ?)
                    """,
                    [
                        (c["name"], c["ats"], c["token"], c.get("sector", ""), now, now)
                        for c in companies if c.get("version", 1) > version
                    ],
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value_json, updated_at) VALUES ('_companies_seeded', 'true', ?)",
                    (now,),
                )
                save_setting(conn, "_board_catalog", {"version": BOARD_CATALOG})

        if not load_setting(conn, "_employer_preferences_migrated"):
            conn.execute(
                """INSERT OR IGNORE INTO employer_preferences (name_key, name, preference)
                   SELECT employer_key(name), name, CASE WHEN enabled=0 THEN 'avoid' ELSE 'favourite' END
                   FROM companies WHERE enabled=0 OR targeted=1
                   ORDER BY enabled ASC"""
            )
            save_setting(conn, "_employer_preferences_migrated", {"enabled": True})

        from app.services.lifecycle import AVAILABLE, sync_job_lifecycle

        # Older versions put unreviewed discoveries into Job Listings automatically.
        if not load_setting(conn, "_listing_review_enabled"):
            conn.execute(
                f"""UPDATE jobs SET bucket='new_find' WHERE {AVAILABLE} AND NOT EXISTS (
                    SELECT 1 FROM companies c
                    WHERE c.targeted=1 AND c.enabled=1
                    AND substr(jobs.dedupe_key, 1, length(c.ats || ':' || c.token || ':'))
                        = c.ats || ':' || c.token || ':'
                )"""
            )
            save_setting(conn, "_listing_review_enabled", {"enabled": True})

        sync_job_lifecycle(conn)


def load_setting(conn: sqlite3.Connection, key: str) -> dict:
    row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return {}
    return json.loads(row["value_json"])


def save_setting(conn: sqlite3.Connection, key: str, value: dict) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)",
        (key, json.dumps(value), utc_now_iso()),
    )


LLM_RESPONSE_ONLY_FIELDS = {"has_api_key", "clear_api_key"}


def _restrict_to_owner(path: Path) -> None:
    """The database can hold personal notes and, without a keychain, an API key, so only the owner may read it."""
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            if candidate.exists():
                os.chmod(candidate, 0o600)
        except OSError:
            pass


# Model names that Settings used to fill in. Their providers have retired them or are about to.
OLD_MODELS = {("openai", "gpt-4o-mini"), ("anthropic", "claude-3-5-haiku-latest"), ("gemini", "gemini-2.5-flash")}


def load_llm_config(conn: sqlite3.Connection) -> LlmConfig:
    """The AI settings including the key, for server-side use only. Never return this from the API."""
    raw = load_setting(conn, "llm_config")
    config = LlmConfig.model_validate(raw) if raw else default_llm_config()
    if (config.provider, config.model) in OLD_MODELS and not config.base_url:
        config = config.model_copy(update={"model": ""})
    stored_key = secret_store.get_key()
    if stored_key is None:
        return config  # No keychain: the key lives in the database.
    if config.api_key:
        # A key saved before keys moved to the keychain: move it now.
        if secret_store.set_key(config.api_key):
            save_llm_config(conn, config)
        return config
    return config.model_copy(update={"api_key": stored_key})


def save_llm_config(conn: sqlite3.Connection, config: LlmConfig) -> None:
    """Saves the AI settings, putting the key in the keychain when one is available."""
    key = config.api_key.strip()
    stored = config.model_dump(exclude=LLM_RESPONSE_ONLY_FIELDS)
    stored["api_key"] = "" if secret_store.set_key(key) else key
    save_setting(conn, "llm_config", stored)


def public_llm_config(config: LlmConfig) -> LlmConfig:
    """The AI settings as the browser may see them: whether a key is set, but never the key."""
    return config.model_copy(update={"api_key": "", "has_api_key": bool(config.api_key), "clear_api_key": False})


def load_scan_filters(conn: sqlite3.Connection) -> ScanFilters:
    return ScanFilters.model_validate(load_setting(conn, "scan_filters"))


def get_all_settings(conn: sqlite3.Connection) -> AllSettings:
    sp_raw = load_setting(conn, "search_profile")
    sch_raw = load_setting(conn, "schedule_config")

    sp = SearchProfile.model_validate(sp_raw) if sp_raw else default_search_profile()
    llm = load_llm_config(conn)
    sch = ScheduleConfig.model_validate(sch_raw) if sch_raw else default_schedule_config()
    return AllSettings(search_profile=sp, llm_config=llm, schedule_config=sch, scan_filters=load_scan_filters(conn))


def adzuna_credentials(conn: sqlite3.Connection) -> tuple[str, str] | None:
    env_id, env_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if env_id and env_key:
        return env_id, env_key
    stored = load_setting(conn, "adzuna")
    if not stored.get("app_id"):
        return None
    key = stored.get("app_key") or secret_store.get_key("adzuna-key")
    return (stored["app_id"], key) if key else None
