from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.database import (
    db_session,
    get_all_settings,
    load_llm_config,
    load_setting,
    public_llm_config,
    save_llm_config,
    save_setting,
    utc_now_iso,
)
from app.schemas import AllSettings, CandidateProfile, LlmConfig, ScheduleConfig, SearchProfile, SearchRules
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
    with db_session() as conn:
        save_setting(conn, "search_profile", profile.model_dump())
    return profile


@router.post("/profile/reset", response_model=SearchProfile)
def reset_search_profile() -> SearchProfile:
    fresh = default_search_profile()
    with db_session() as conn:
        save_setting(conn, "search_profile", fresh.model_dump())
    return fresh


def save_profile_section(section: CandidateProfile | SearchRules) -> None:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        stored = load_setting(conn, "search_profile")
        current = SearchProfile.model_validate(stored) if stored else default_search_profile()
        save_setting(conn, "search_profile", {**current.model_dump(), **section.model_dump()})


@router.put("/candidate-profile", response_model=CandidateProfile)
def update_candidate_profile(profile: CandidateProfile) -> CandidateProfile:
    save_profile_section(profile)
    return profile


@router.put("/search-rules", response_model=SearchRules)
def update_search_rules(rules: SearchRules) -> SearchRules:
    save_profile_section(rules)
    return rules


@router.post("/search-rules/reset", response_model=SearchRules)
def reset_search_rules() -> SearchRules:
    rules = SearchRules.model_validate(default_search_profile().model_dump())
    save_profile_section(rules)
    return rules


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
    if config.clear_api_key:
        return config.model_copy(update={"api_key": ""})
    return config.model_copy(update={"api_key": load_llm_config(conn).api_key})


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
