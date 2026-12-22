from __future__ import annotations

import os

from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from app import secret_store
from app.database import (
    adzuna_credentials,
    db_session,
    get_all_settings,
    load_llm_config,
    load_setting,
    public_llm_config,
    save_llm_config,
    save_setting,
    utc_now_iso,
)
from app.schemas import AllSettings, CandidateProfile, LlmConfig, ScanFilters, ScheduleConfig, SearchProfile
from app.seed_data import default_search_profile
from app.services.llm_service import test_llm_connection
from app.services.lifecycle import OPEN_POSTINGS

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.delete("/listings-and-new-finds")
def reset_listings() -> dict[str, int]:
    with db_session() as conn:
        # Keep application history if a post was moved back to an open list.
        archived = conn.execute(
            f"UPDATE jobs SET bucket='archived', updated_at=? WHERE {OPEN_POSTINGS} AND applied_at IS NOT NULL",
            (utc_now_iso(),),
        )
        deleted = conn.execute(f"DELETE FROM jobs WHERE {OPEN_POSTINGS}")
        conn.execute("DELETE FROM seen_keys WHERE kind='job'")
        return {"cleared": archived.rowcount + deleted.rowcount}


@router.get("", response_model=AllSettings)
def read_settings() -> AllSettings:
    with db_session() as conn:
        settings = get_all_settings(conn)
    return settings.model_copy(update={"llm_config": public_llm_config(settings.llm_config)})


@router.put("/profile", response_model=SearchProfile)
def update_search_profile(profile: SearchProfile) -> SearchProfile:
    save_candidate(profile)
    return profile


@router.post("/profile/reset", response_model=SearchProfile)
def reset_search_profile() -> SearchProfile:
    fresh = default_search_profile()
    save_candidate(fresh)
    return fresh


def save_candidate(profile: CandidateProfile) -> None:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        stored = load_setting(conn, "search_profile")
        save_setting(conn, "search_profile", {**stored, **profile.model_dump()})


@router.put("/candidate-profile", response_model=CandidateProfile)
def update_candidate_profile(profile: CandidateProfile) -> CandidateProfile:
    save_candidate(profile)
    return profile


@router.put("/scan-filters", response_model=ScanFilters)
def update_scan_filters(filters: ScanFilters) -> ScanFilters:
    with db_session() as conn:
        save_setting(conn, "scan_filters", filters.model_dump())
    return filters


@router.put("/llm", response_model=LlmConfig)
def update_llm_config(config: LlmConfig) -> LlmConfig:
    with db_session() as conn:
        saved = _with_saved_key(conn, config)
        save_llm_config(conn, saved)
    return public_llm_config(saved)


def _with_saved_key(conn, config: LlmConfig) -> LlmConfig:
    """A blank key in a request means "keep the saved key", unless the request asks to clear it."""
    if config.api_key.strip():
        return config.model_copy(update={"api_key": config.api_key.strip()})
    saved = load_llm_config(conn)
    # A key only goes to the provider that it was entered for.
    if config.clear_api_key or config.provider != saved.provider:
        return config.model_copy(update={"api_key": ""})
    return config.model_copy(update={"api_key": saved.api_key})


@router.post("/llm/test")
def test_llm(config: LlmConfig | None = None) -> dict[str, str | bool]:
    with db_session() as conn:
        config = load_llm_config(conn) if config is None else _with_saved_key(conn, config)
    try:
        msg = test_llm_connection(config)
        return {"ok": True, "message": msg}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Connection failed: {exc}") from exc


@router.put("/schedule", response_model=ScheduleConfig)
def update_schedule_config(config: ScheduleConfig) -> ScheduleConfig:
    with db_session() as conn:
        save_setting(conn, "schedule_config", config.model_dump())
    return config

class DiscoverySettings(BaseModel):
    enabled: bool = True
    learn_boards: bool = True
    app_id: str = Field(default="", max_length=128)
    app_key: str = Field(default="", max_length=256)
    clear_key: bool = False


@router.get("/sources")
def read_sources() -> dict[str, bool]:
    with db_session() as conn:
        config = load_setting(conn, "sources")
        return {
            "enabled": config.get("enabled", True),
            "learn_boards": config.get("learn_boards", True),
            "connected": bool(adzuna_credentials(conn)),
            "environment": bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY")),
        }


@router.put("/sources")
def update_sources(config: DiscoverySettings) -> dict[str, bool]:
    app_id, key = config.app_id.strip(), config.app_key.strip()
    if bool(app_id) != bool(key):
        raise HTTPException(status_code=422, detail="Enter both Adzuna credentials.")
    with db_session() as conn:
        if config.clear_key:
            secret_store.set_key("", "adzuna-key")
            save_setting(conn, "adzuna", {})
        elif key:
            saved = secret_store.set_key(key, "adzuna-key")
            save_setting(conn, "adzuna", {"app_id": app_id, "app_key": "" if saved else key})
        save_setting(conn, "sources", config.model_dump(include={"enabled", "learn_boards"}))
    return read_sources()
