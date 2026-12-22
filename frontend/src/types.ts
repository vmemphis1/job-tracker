export type Priority = "A" | "B" | "C";
export type JobBucket = "tracked" | "new_find" | "archived";
export type AtsType =
  | "greenhouse" | "lever" | "ashby" | "smartrecruiters" | "personio" | "workday" | "pageup" | "amazon" | "atlassian" | "virgin";

export const ACTIVE_APPLICATION_STATUSES = [
  "Shortlisted",
  "In progress",
  "Applied",
  "Online assessment",
  "Interviewing",
  "Offer",
] as const;

export const APPLICATION_STATUSES = [
  ...ACTIVE_APPLICATION_STATUSES,
  "Rejected",
] as const;

export const LISTING_STATUSES = [
  "Not started",
  "Closed",
  "Skipped",
  "Not for me",
] as const;

export const JOB_STATUSES = [
  "Not started",
  "Shortlisted",
  "In progress",
  "Applied",
  "Online assessment",
  "Interviewing",
  "Offer",
  "Rejected",
  "Closed",
  "Skipped",
  "Not for me",
] as const;

export const WATCHLIST_STATUSES = [
  "Watching",
  "Opened",
  "Applied",
  "Rejected",
  "Closed",
  "Skipped",
  "Not for me",
] as const;

export interface JobLocation {
  country: string | null;
  city: string | null;
  remote: boolean;
}

export interface Job {
  id: number;
  bucket: JobBucket;
  dedupe_key: string | null;
  priority: Priority;
  fit: number | null;
  company: string;
  role: string;
  location: string;
  locations: JobLocation[];
  region: string;
  track: string;
  level: string;
  why_fits: string;
  watch_outs: string;
  pay: string;
  posted_date: string | null;
  closes_date: string | null;
  found_date: string | null;
  source: string;
  link: string;
  status: string;
  notes: string;
  years_required: number | null;
  description: string;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface WatchlistOpening {
  date: string;
  kind: "confirmed" | "estimated";
  source: string;
}

export interface WatchlistItem {
  id: number;
  checked_at: string | null;
  posting_link: string | null;
  priority: Priority;
  company: string;
  program: string;
  location: string;
  track: string;
  expected_open: string;
  confirmed_open_date: string | null;
  previous_open_date: string | null;
  previous_open_source: string;
  opening: WatchlistOpening | null;
  closes_date: string;
  why_watch: string;
  eligibility_notes: string;
  link: string;
  status: string;
  notes: string;
  created_at: string;
  updated_at: string;
}

export type ProgramScope = Pick<ScanFilters, "roles" | "location" | "include_related_titles">;
export interface ProgramFilters extends ProgramScope {
  follow_job_scan: boolean;
  include_forecasts: boolean;
  include_pathways: boolean;
  include_broad_locations: boolean;
}

export interface ProgramScan {
  filters?: ProgramFilters;
  job_filters?: ProgramScope;
  filters_changed?: boolean;
  checked_at?: string;
  scanned_at?: string;
  manual_ids?: number[];
  checked?: number;
  opened?: number;
  failures?: string[];
  suggestions: Array<Pick<WatchlistItem, "company" | "program" | "location" | "link" | "opening"
    | "confirmed_open_date" | "previous_open_date" | "previous_open_source" | "closes_date"> & {
      forecast?: boolean;
      pathway?: boolean;
      match_kind?: "direct" | "related";
    }>;
}

export interface EmployerPreference {
  name: string;
  preference: "favourite" | "avoid";
}

export interface Company {
  targeted: boolean;
  id: number;
  name: string;
  ats: AtsType;
  token: string;
  sector: string;
  enabled: boolean;
  last_scanned_at: string | null;
  last_job_count: number | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface CandidateProfile {
  candidate_summary: string;
  candidate_skills: string[];
  target_roles: string[];
}

export interface SearchProfile extends CandidateProfile {
  candidate_name: string;
}

export interface LlmConfig {
  enabled: boolean;
  provider: "openai" | "anthropic" | "gemini" | "openai_compatible";
  base_url: string;
  model: string;
  /** Write-only: the server never sends a saved key back. Leave blank to keep the saved key. */
  api_key: string;
  auto_assess_new_finds: boolean;
  /** Set by the server: whether a key is saved. */
  has_api_key: boolean;
  /** Ask the server to remove the saved key. */
  clear_api_key?: boolean;
}

export interface ScheduleConfig {
  enabled: boolean;
  days_of_week: number[];
  hour: number;
  minute: number;
  include_jobs: boolean;
  include_phd: boolean;
  auto_assess_ai: boolean;
}

export interface AllSettings {
  search_profile: SearchProfile;
  llm_config: LlmConfig;
  schedule_config: ScheduleConfig;
  scan_filters: ScanFilters;
}

export interface ScanStatus {
  completed?: number;
  total?: number;
  elapsed_seconds?: number;
  remaining_seconds?: number;
  phase_seconds?: number;
  is_running: boolean;
  run_id: number | null;
  phase: string;
  message: string;
  started_at: string | null;
}

export interface SourceSettings {
  enabled: boolean;
  learn_boards: boolean;
  connected: boolean;
  environment: boolean;
}

export interface ScanFilters {
  roles: string[];
  location: string;
  experience: "graduate" | "entry_level" | "experienced" | "any";
  min_annual_pay: number | null;
  currency: "AUD" | "USD" | "GBP" | "EUR" | "CAD" | "NZD" | "SGD" | "INR" | null;
  include_unknown_pay: boolean;
  include_related_titles: boolean;
  include_unknown_experience: boolean;
}

export interface ScanRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: string;
  trigger: string;
  include_jobs: boolean;
  total_scanned: number;
  new_seen: number;
  flagged_jobs: number;
  error_count: number;
  summary: {
    filters?: Omit<ScanFilters, "experience"> & { experience: ScanFilters["experience"] | "default" };
    dry_run?: boolean;
    mark_seen_only?: boolean;
    boards?: number;
    sources?: Array<{name: string; count: number | null; complete: boolean}>;
    discovered?: string[];
    exchange_rate_date?: string | null;
    counts?: {
      postings: number;
      role: number;
      location: number;
      closed: number;
      seen: number;
      duplicates?: number;
      summary_only?: number;
      avoided?: number;
      experience: number;
      /** Jobs left out by experience because their ads do not say what they need. */
      unclear?: number;
      pay: number;
    };
    applied_matches?: Array<{
      company: string;
      role: string;
      location: string;
      link: string;
      basis: "posting" | "employer_title_city";
    }>;
    flagged_job_items?: Array<{
      source?: string;
      priority: Priority;
      company: string;
      role: string;
      location: string;
      region: string;
      link: string;
    }>;
    job_errors?: Array<{ company: string; error: string }>;
    ai_assessed?: number;
    ai_errors?: string[];
    fatal_error?: string;
  };
  log_text: string;
}

export interface DeadlineItem {
  kind: "job";
  id: number;
  bucket: string;
  priority: Priority;
  org: string;
  title: string;
  region_or_city: string;
  closes_date: string;
  days_left: number;
  status: string;
  link: string;
}

export interface DashboardData {
  watchlist_updated: string | null;
  kpis: {
    available_count: number;
    recent_count: number;
    tracked_total: number;
    applications_total: number;
    rejected_count: number;
    listings_total: number;
    new_finds_unreviewed: number;
    new_finds_total: number;
    applied_count: number;
    interviewing_count: number;
    offer_count: number;
    watchlist_watching: number;
    companies_enabled: number;
    companies_total: number;
    seen_jobs: number;
  };
  status_breakdown: Record<string, number>;
  region_breakdown: Array<{ region: string; count: number }>;
  upcoming_deadlines: DeadlineItem[];
  recent_new_finds: Array<Partial<Job> & { id: number; company: string; role: string; priority: Priority }>;
  watchlist_highlights: Array<Partial<WatchlistItem> & { id: number; company: string; program: string; priority: Priority }>;
  has_imported: boolean;
  last_scan: Pick<ScanRun, "id" | "started_at"> | null;
  scan_status: ScanStatus;
  schedule_enabled: boolean;
  llm_enabled: boolean;
}

export interface ExcelImportResult {
  sheets_processed: string[];
  jobs_added: number;
  jobs_updated: number;
  jobs_skipped: number;
  new_finds_added: number;
  watchlist_added: number;
  watchlist_skipped: number;
  seen_keys_added: number;
}
