export type Priority = "A" | "B" | "C";
export type JobBucket = "tracked" | "new_find" | "archived";
export type AtsType = "greenhouse" | "lever" | "ashby" | "smartrecruiters" | "personio";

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

export interface RegionRule {
  id: string;
  name: string;
  short_label: string;
  patterns: string[];
  max_years_early: number;
  max_years_open: number;
  priority_boost: number;
  watch_note: string;
  remote_global: boolean;
}

export interface CandidateProfile {
  candidate_summary: string;
  candidate_skills: string[];
  target_roles: string[];
}

export interface SearchRules {
  restrict_locations: boolean;
  regions: RegionRule[];
  role_include_keywords: string[];
  role_exclude_keywords: string[];
  exclude_senior_titles: boolean;
  senior_keywords: string[];
  early_strong_keywords: string[];
  early_weak_keywords: string[];
  exclude_internships: boolean;
  exclude_phd_required: boolean;
  exclude_later_grad_programs: boolean;
  top_sectors: string[];
  excluded_employers: string[];
}

export interface SearchProfile extends CandidateProfile, SearchRules {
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
}

export interface ScanStatus {
  is_running: boolean;
  run_id: number | null;
  phase: string;
  message: string;
  started_at: string | null;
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
    dry_run?: boolean;
    mark_seen_only?: boolean;
    flagged_job_items?: Array<{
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
  last_scan: ScanRun | null;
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
