from __future__ import annotations

from calendar import monthrange
from datetime import date
from typing import Annotated, Any, Literal, Self
from pydantic import BaseModel, Field, StringConstraints, computed_field, field_validator, model_validator

from app.job_locations import JobLocation, parse_job_locations


# ------------------------------------------------------------------ Common types
PriorityType = Literal["A", "B", "C"]
JobBucket = Literal["tracked", "new_find", "archived"]
AtsType = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "personio"]


# ------------------------------------------------------------------ Jobs
class JobBase(BaseModel):
    bucket: JobBucket = "tracked"
    dedupe_key: str | None = None
    priority: PriorityType = "B"
    fit: int | None = Field(default=None, ge=1, le=5)
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)
    location: str = ""
    region: str = ""
    track: str = ""
    level: str = ""
    why_fits: str = ""
    watch_outs: str = ""
    pay: str = ""
    posted_date: str | None = None
    closes_date: str | None = None
    found_date: str | None = None
    source: str = "Manual"
    link: str = ""
    status: str = "Not started"
    notes: str = ""
    years_required: int | None = None
    description: str = ""


class JobCreate(JobBase):
    pass


class JobUpdate(BaseModel):
    bucket: JobBucket | None = None
    priority: PriorityType | None = None
    fit: int | None = Field(default=None, ge=1, le=5)
    company: str | None = None
    role: str | None = None
    location: str | None = None
    region: str | None = None
    track: str | None = None
    level: str | None = None
    why_fits: str | None = None
    watch_outs: str | None = None
    pay: str | None = None
    posted_date: str | None = None
    closes_date: str | None = None
    found_date: str | None = None
    source: str | None = None
    link: str | None = None
    status: str | None = None
    notes: str | None = None
    years_required: int | None = None
    description: str | None = None


class JobOut(JobBase):
    id: int
    applied_at: str | None = None
    created_at: str
    updated_at: str

    @computed_field
    @property
    def locations(self) -> tuple[JobLocation, ...]:
        return parse_job_locations(self.location)


class JobPromoteRequest(BaseModel):
    region: str | None = None
    track: str | None = None
    status: str | None = None
    priority: PriorityType | None = None
    fit: int | None = Field(default=None, ge=1, le=5)


class BulkJobAction(BaseModel):
    ids: list[int] = Field(min_length=1)
    action: Literal["set_status", "promote", "archive", "delete", "set_priority"]
    status: str | None = None
    region: str | None = None
    priority: PriorityType | None = None


class ManualJsonJobItem(BaseModel):
    company: str
    role: str
    link: str = ""
    location: str = ""
    region: str = ""
    track: str = ""
    level: str = ""
    pay: str = ""
    posted: str | None = None
    closes: str | None = None
    source: str = "Manual JSON"
    priority: PriorityType = "B"
    fit: int | None = Field(default=None, ge=1, le=5)
    why: str = ""
    watch: str = ""
    status: str = "Not started"
    notes: str = ""
    bucket: JobBucket = "new_find"


# ------------------------------------------------------------------ Watchlist
class WatchlistBase(BaseModel):
    priority: PriorityType = "B"
    company: str = Field(min_length=1)
    program: str = Field(min_length=1)
    location: str = ""
    track: str = ""
    expected_open: str = ""
    confirmed_open_date: date | None = None
    previous_open_date: date | None = None
    previous_open_source: str = ""
    closes_date: str = ""
    why_watch: str = ""
    eligibility_notes: str = ""
    link: str = ""
    status: str = "Watching"
    notes: str = ""


class WatchlistCreate(WatchlistBase):
    pass


class WatchlistUpdate(BaseModel):
    priority: PriorityType | None = None
    company: str | None = None
    program: str | None = None
    location: str | None = None
    track: str | None = None
    expected_open: str | None = None
    confirmed_open_date: date | None = None
    previous_open_date: date | None = None
    previous_open_source: str | None = None
    closes_date: str | None = None
    why_watch: str | None = None
    eligibility_notes: str | None = None
    link: str | None = None
    status: str | None = None
    notes: str | None = None


class WatchlistOpening(BaseModel):
    date: date
    kind: Literal["confirmed", "estimated"]
    source: str = ""


class WatchlistSuggestion(WatchlistBase):
    @computed_field
    @property
    def opening(self) -> WatchlistOpening | None:
        if self.confirmed_open_date:
            return WatchlistOpening(date=self.confirmed_open_date, kind="confirmed")
        previous = self.previous_open_date
        today = date.today()
        if previous is None or previous >= today:
            return None
        next_year = previous.year + 1
        last_day = monthrange(next_year, previous.month)[1]
        estimate = previous.replace(year=next_year, day=min(previous.day, last_day))
        if estimate < today:
            return None
        return WatchlistOpening(date=estimate, kind="estimated", source=self.previous_open_source)


class WatchlistOut(WatchlistSuggestion):
    id: int
    checked_at: str | None = None
    posting_link: str | None = None
    created_at: str
    updated_at: str


class WatchlistPromoteRequest(BaseModel):
    region: str = ""
    level: str = "Graduate"
    status: str = "Not started"


# ------------------------------------------------------------------ Companies
class EmployerBoard(BaseModel):
    ats: AtsType
    token: str = Field(min_length=1)
    sector: str = ""


class CompanyBase(EmployerBoard):
    name: str = Field(min_length=1)
    enabled: bool = True


class CompanyCreate(CompanyBase):
    pass


class CompanyUpdate(BaseModel):
    targeted: bool | None = None
    name: str | None = None
    ats: AtsType | None = None
    token: str | None = None
    sector: str | None = None
    enabled: bool | None = None


class CompanyOut(CompanyBase):
    ats: AtsType | Literal["amazon", "atlassian", "virgin", "workday", "pageup"]
    targeted: bool = False
    id: int
    last_scanned_at: str | None = None
    last_job_count: int | None = None
    last_error: str | None = None
    created_at: str
    updated_at: str


class EmployerPreference(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    preference: Literal["favourite", "avoid"]


class EmployerPreferenceUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    preference: Literal["favourite", "avoid"] | None
    board: EmployerBoard | None = None
    # A link to the employer's job board, as an alternative to naming the board.
    board_link: str = Field(default="", max_length=500)


# ------------------------------------------------------------------ Settings & Profile
class CandidateProfile(BaseModel):
    candidate_summary: str = ""
    candidate_skills: list[str] = Field(default_factory=list)
    target_roles: list[str] = Field(default_factory=list)


class SearchProfile(CandidateProfile):
    candidate_name: str = ""


class LlmConfig(BaseModel):
    enabled: bool = False
    provider: Literal["openai", "anthropic", "gemini", "openai_compatible"] = "openai"
    base_url: str = ""
    # Blank uses the current low-cost model of the chosen provider.
    model: str = ""
    # Write-only: the API never returns a saved key. Leave blank on save to keep the saved key.
    api_key: str = ""
    auto_assess_new_finds: bool = False
    # Response only: whether a key is saved.
    has_api_key: bool = False
    # Request only: remove the saved key.
    clear_api_key: bool = False


class ScheduleConfig(BaseModel):
    enabled: bool = False
    days_of_week: list[int] = Field(default_factory=lambda: [0, 3])  # 0=Mon .. 6=Sun
    hour: int = Field(default=8, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    include_jobs: bool = True
    include_phd: bool = False
    auto_assess_ai: bool = False


class SearchScope(BaseModel):
    roles: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=20,
    )
    location: str = Field(default="", max_length=160)
    include_related_titles: bool = False


class ProgramFilters(SearchScope):
    follow_job_scan: bool = True
    include_forecasts: bool = True
    include_pathways: bool = True
    include_broad_locations: bool = True


class ScanFilters(SearchScope):
    experience: Literal["graduate", "entry_level", "experienced", "any"] = "any"
    min_annual_pay: int | None = Field(default=None, ge=1, le=100_000_000)
    currency: Literal["AUD", "USD", "GBP", "EUR", "CAD", "NZD", "SGD", "INR"] | None = None
    include_unknown_pay: bool = True
    include_unknown_experience: bool = False

    @field_validator("experience", mode="before")
    @classmethod
    def normalize_legacy_experience(cls, value: str) -> str:
        return "any" if value == "default" else value

    @model_validator(mode="after")
    def require_currency_for_minimum_pay(self) -> Self:
        if self.min_annual_pay is not None and self.currency is None:
            raise ValueError("Choose a currency for the minimum annual pay.")
        return self


class AllSettings(BaseModel):
    search_profile: SearchProfile
    llm_config: LlmConfig
    schedule_config: ScheduleConfig
    scan_filters: ScanFilters


# ------------------------------------------------------------------ Scans
class ScanTriggerRequest(BaseModel):
    title_query: str = Field(default="", max_length=160)
    filters: ScanFilters | None = None
    save_filters: bool = False
    include_jobs: bool = True
    include_phd: bool = False
    dry_run: bool = False
    auto_assess_ai: bool = False
    mark_seen_only: bool = False


class ScanRunOut(BaseModel):
    id: int
    started_at: str
    finished_at: str | None = None
    status: str
    trigger: str
    include_jobs: bool
    include_phd: bool
    total_scanned: int
    new_seen: int
    flagged_jobs: int
    flagged_phd: int
    error_count: int
    summary: dict[str, Any] = Field(default_factory=dict)
    log_text: str = ""


class AiAssessmentResult(BaseModel):
    priority: PriorityType
    fit: int = Field(ge=1, le=5)
    why_fits: str
    watch_outs: str
    track_or_theme: str = ""
