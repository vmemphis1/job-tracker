export type Seniority = "intern" | "entry" | "mid" | "senior" | "lead";
export type Workplace = "remote" | "hybrid" | "onsite";
export type JobType = "full_time" | "part_time" | "contract" | "internship" | "temporary";
export type AppStatus = "saved" | "applied" | "interviewing" | "offer" | "rejected" | "archived";
export type Ats = "greenhouse" | "lever" | "ashby" | "smartrecruiters";

export interface SearchParams {
  q: string;
  where: string;
  posted_days: number | null;
  seniority: Seniority[];
  workplace: Workplace[];
  job_type: JobType[];
  company_ids: number[];
  max_years: number | null;
  pay_listed: boolean;
  in_description: boolean;
  only_unseen: boolean;
  hide_tracked: boolean;
  show_hidden: boolean;
  sort: "relevance" | "newest";
}

export const DEFAULT_PARAMS: SearchParams = {
  q: "",
  where: "",
  posted_days: null,
  seniority: [],
  workplace: [],
  job_type: [],
  company_ids: [],
  max_years: null,
  pay_listed: false,
  in_description: false,
  only_unseen: false,
  hide_tracked: false,
  show_hidden: false,
  sort: "relevance",
};

export interface PostingSummary {
  id: number;
  key: string;
  source: string;
  company_id: number | null;
  company: string;
  title: string;
  location: string;
  department: string;
  url: string;
  posted_at: string | null;
  first_seen_at: string;
  closed_at: string | null;
  viewed_at: string | null;
  seniority: Seniority;
  workplace: Workplace;
  employment_type: JobType;
  salary: string;
  years_required: number | null;
  hidden: boolean;
  is_new: boolean;
  application_status: AppStatus | null;
}

export interface Application {
  id: number;
  posting_id: number;
  status: AppStatus;
  notes: string;
  next_step: string;
  follow_up_on: string | null;
  closes_on: string | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AppEvent {
  id: number;
  at: string;
  kind: "created" | "status";
  from_status: AppStatus | null;
  to_status: AppStatus | null;
}

export interface Assessment {
  fit: number;
  summary: string;
  why_fits: string;
  watch_outs: string;
  model: string;
  created_at: string;
}

export interface PostingDetail extends PostingSummary {
  description: string;
  application: Application | null;
  events: AppEvent[];
  assessment: Assessment | null;
}

export interface TrackerItem extends Application {
  posting: PostingSummary;
}

export interface LinkPreview {
  supported: boolean;
  posting_id: number | null;
  title: string;
  company: string;
  location: string;
  description: string;
  application_status: AppStatus | null;
}

export interface SavedSearch {
  id: number;
  name: string;
  params: SearchParams;
  new_count: number;
  last_viewed_at: string;
  created_at: string;
}

export interface Company {
  id: number;
  name: string;
  ats: Ats;
  token: string;
  enabled: boolean;
  board_url: string;
  open_jobs: number;
  last_synced_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface BoardCandidate {
  ats: Ats;
  token: string;
  name: string;
  job_count: number;
  url: string;
  sample: string[];
  company_id: number | null;
}

export interface SyncRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  trigger: string;
  status: "running" | "completed" | "partial" | "failed";
  companies: number;
  postings: number;
  new_postings: number;
  closed_postings: number;
  errors: Array<{ company: string; error: string }>;
}

export interface SyncStatus {
  running: boolean;
  message: string;
  done: number;
  total: number;
  started_at: string | null;
  last_run: SyncRun | null;
}

export interface Summary {
  tracker: { by_status: Partial<Record<AppStatus, number>>; active: number; due: number };
  companies: { total: number; followed: number; errors: number };
  open_jobs: number;
  saved_searches: SavedSearch[];
  sync: SyncStatus;
}

export interface Profile {
  summary: string;
  looking_for: string;
  skills: string[];
}

export interface SyncConfig {
  enabled: boolean;
  interval_hours: number;
}

export interface LlmConfig {
  enabled: boolean;
  provider: "openai" | "anthropic" | "gemini" | "openai_compatible";
  base_url: string;
  model: string;
  /** Write-only: the server never sends a saved key back. Leave blank to keep the saved key. */
  api_key: string;
  has_api_key: boolean;
  clear_api_key?: boolean;
}

export interface AllSettings {
  profile: Profile;
  sync: SyncConfig;
  llm: LlmConfig;
  data_dir: string;
}
