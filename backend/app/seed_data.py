from __future__ import annotations

from app.schemas import LlmConfig, ScheduleConfig, SearchProfile


def default_search_profile() -> SearchProfile:
    return SearchProfile()


def default_llm_config() -> LlmConfig:
    return LlmConfig(
        enabled=False,
        provider="openai",
        base_url="",
        model="gpt-4o-mini",
        api_key="",
        auto_assess_new_finds=False,
    )


def default_schedule_config() -> ScheduleConfig:
    return ScheduleConfig(
        enabled=False,
        days_of_week=[0, 3],  # Monday & Thursday
        hour=8,
        minute=0,
        include_jobs=True,
        include_phd=False,
        auto_assess_ai=False,
    )
