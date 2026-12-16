from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AtsType = Literal["greenhouse", "lever", "ashby", "smartrecruiters"]
Seniority = Literal["intern", "entry", "mid", "senior", "lead"]
Workplace = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "temporary"]
AppStatus = Literal["saved", "applied", "interviewing", "offer", "rejected", "archived"]

APP_STATUSES: tuple[str, ...] = ("saved", "applied", "interviewing", "offer", "rejected", "archived")
APPLIED_OR_LATER = {"applied", "interviewing", "offer", "rejected"}


# ------------------------------------------------------------------ Search
class SearchParams(BaseModel):
    q: str = ""
    where: str = ""
    posted_days: int | None = Field(default=None, ge=1, le=365)
    seniority: list[Seniority] = Field(default_factory=list)
    workplace: list[Workplace] = Field(default_factory=list)
    job_type: list[EmploymentType] = Field(default_factory=list)
    company_ids: list[int] = Field(default_factory=list)
    max_years: int | None = Field(default=None, ge=0, le=20)
    pay_listed: bool = False
    in_description: bool = False
    only_unseen: bool = False
    hide_tracked: bool = False
    show_hidden: bool = False
    sort: Literal["relevance", "newest"] = "relevance"


class SearchRequest(BaseModel):
    params: SearchParams = Field(default_factory=SearchParams)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=40, ge=1, le=200)


class PostingSummary(BaseModel):
    id: int
    key: str
    source: str
    company_id: int | None
    company: str
    title: str
    location: str
    department: str
    url: str
    posted_at: str | None
    first_seen_at: str
    closed_at: str | None
    viewed_at: str | None
    seniority: str
    workplace: str
    employment_type: str
    salary: str
    years_required: int | None
    hidden: bool = False
    is_new: bool = False
    application_status: str | None = None


class SearchResponse(BaseModel):
    total: int
    items: list[PostingSummary]


class ApplicationOut(BaseModel):
    id: int
    posting_id: int
    status: str
    notes: str
    next_step: str
    follow_up_on: str | None
    closes_on: str | None
    applied_at: str | None
    created_at: str
    updated_at: str


class ApplicationEvent(BaseModel):
    id: int
    at: str
    kind: str
    from_status: str | None
    to_status: str | None


class AssessmentOut(BaseModel):
    fit: int
    summary: str
    why_fits: str
    watch_outs: str
    model: str
    created_at: str


class PostingDetail(PostingSummary):
    description: str
    application: ApplicationOut | None = None
    events: list[ApplicationEvent] = Field(default_factory=list)
    assessment: AssessmentOut | None = None


class ManualPostingUpdate(BaseModel):
    company: str | None = None
    title: str | None = None
    location: str | None = None
    url: str | None = None
    description: str | None = None


# ------------------------------------------------------------------ Tracker
class TrackRequest(BaseModel):
    posting_id: int
    status: AppStatus = "saved"


class ManualJobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=200)
    location: str = ""
    url: str = ""
    description: str = ""
    notes: str = ""
    status: AppStatus = "saved"


class ApplicationUpdate(BaseModel):
    status: AppStatus | None = None
    notes: str | None = None
    next_step: str | None = None
    follow_up_on: str | None = None
    closes_on: str | None = None
    applied_at: str | None = None


class TrackerItem(ApplicationOut):
    posting: PostingSummary


class LinkPreview(BaseModel):
    """What we learnt from a pasted job link."""
    supported: bool
    posting_id: int | None = None
    title: str = ""
    company: str = ""
    location: str = ""
    description: str = ""
    application_status: str | None = None


# ------------------------------------------------------------------ Saved searches
class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    params: SearchParams


class SavedSearchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    params: SearchParams | None = None


class SavedSearchOut(BaseModel):
    id: int
    name: str
    params: SearchParams
    new_count: int = 0
    last_viewed_at: str
    created_at: str


# ------------------------------------------------------------------ Companies
class CompanyCreate(BaseModel):
    ats: AtsType
    token: str = Field(min_length=1, max_length=200)
    name: str = ""


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    enabled: bool | None = None


class CompanyOut(BaseModel):
    id: int
    name: str
    ats: str
    token: str
    enabled: bool
    board_url: str
    open_jobs: int = 0
    last_synced_at: str | None
    last_error: str | None
    created_at: str


class BoardCandidate(BaseModel):
    ats: str
    token: str
    name: str
    job_count: int
    url: str
    sample: list[str] = Field(default_factory=list)
    company_id: int | None = None


# ------------------------------------------------------------------ Settings
class Profile(BaseModel):
    """Used only for the optional AI fit check."""
    summary: str = ""
    looking_for: str = ""
    skills: list[str] = Field(default_factory=list)


class SyncConfig(BaseModel):
    enabled: bool = True
    interval_hours: int = Field(default=12, ge=1, le=168)


class LlmConfig(BaseModel):
    enabled: bool = False
    provider: Literal["openai", "anthropic", "gemini", "openai_compatible"] = "openai"
    base_url: str = ""
    model: str = "gpt-4o-mini"
    # Write-only: the API never returns a saved key. Leave blank on save to keep the saved key.
    api_key: str = ""
    # Response only: whether a key is saved.
    has_api_key: bool = False
    # Request only: remove the saved key.
    clear_api_key: bool = False


class AllSettings(BaseModel):
    profile: Profile
    sync: SyncConfig
    llm: LlmConfig
    data_dir: str = ""


# ------------------------------------------------------------------ Sync
class SyncRunOut(BaseModel):
    id: int
    started_at: str
    finished_at: str | None
    trigger: str
    status: str
    companies: int
    postings: int
    new_postings: int
    closed_postings: int
    errors: list[dict[str, str]] = Field(default_factory=list)
