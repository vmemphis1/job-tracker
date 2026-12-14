from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.database import db_session, get_all_settings, save_setting
from app.schemas import AllSettings, LlmConfig, ScheduleConfig, SearchProfile
from app.seed_data import default_search_profile
from app.services.llm_service import test_llm_connection

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=AllSettings)
def read_settings() -> AllSettings:
    with db_session() as conn:
        return get_all_settings(conn)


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


@router.put("/llm", response_model=LlmConfig)
def update_llm_config(config: LlmConfig) -> LlmConfig:
    with db_session() as conn:
        save_setting(conn, "llm_config", config.model_dump())
    return config


@router.post("/llm/test")
def test_llm(config: LlmConfig | None = None) -> dict[str, str | bool]:
    if config is None:
        with db_session() as conn:
            config = get_all_settings(conn).llm_config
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
