import type {
  AllSettings,
  CandidateProfile,
  Company,
  DashboardData,
  EmployerPreference,
  ExcelImportResult,
  Job,
  LlmConfig,
  Priority,
  ProgramFilters,
  ProgramScan,
  ScanFilters,
  ScanRun,
  ScanStatus,
  ScheduleConfig,
  SourceSettings,
  WatchlistItem,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: init?.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const str = sp.toString();
  return str ? `?${str}` : "";
}

export const api = {
  occupations: (q: string) => request<string[]>("/api/scans/occupations" + qs({q})),
  locations: (q: string) => request<string[]>("/api/scans/locations" + qs({q})),
  getSources: () => request<SourceSettings>("/api/settings/sources"),
  updateSources: (config: Pick<SourceSettings, "enabled" | "learn_boards"> & {app_id: string; app_key: string; clear_key: boolean}) =>
    request<SourceSettings>("/api/settings/sources", { method: "PUT", body: JSON.stringify(config) }),
  resetListings: () => request<{ cleared: number }>("/api/settings/listings-and-new-finds", { method: "DELETE" }),
  addToListings: (id: number) => request<Job>(`/api/jobs/${id}/add-to-listings`, { method: "POST" }),
  // Dashboard
  getDashboard: (deadlineDays = 21) =>
    request<DashboardData>(`/api/dashboard${qs({ deadline_days: deadlineDays })}`),

  checkResume: (body: FormData) =>
    request<{
      checks: Record<string, boolean>;
      findings: Record<string, string[]>;
      text: string;
      comparison: {
        agreement: "agree" | "differ" | "incomplete";
        errors: Record<string, string>;
        reports: Array<{
          name: string;
          words: number;
          text: string;
          checks: Record<string, boolean>;
        }>;
      } | null;
    }>("/api/resume/check", { method: "POST", body }),
  draftCandidateProfile: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<{ profile: CandidateProfile; review_extraction: boolean }>(
      "/api/resume/profile-draft", { method: "POST", body },
    );
  },
  getJob: (id: number) => request<Job>('/api/jobs/' + id),
  /** A job with its description, which lists leave out. */
  openJob: (id: number) => request<Job>(`/api/jobs/${id}/open`, { method: "POST" }),
  // Jobs
  listJobs: (params: {
    bucket?: string;
    view?: "applications" | "available" | "recent" | "listings" | "new_finds";
    region?: string;
    status?: string;
    priority?: string;
    track?: string;
    level?: string;
    q?: string;
    sort?: string;
  }) => request<Job[]>(`/api/jobs${qs(params)}`),

  getJobFacets: (bucket = "all") =>
    request<{ regions: string[]; tracks: string[]; levels: string[]; statuses: string[] }>(
      `/api/jobs/facets${qs({ bucket })}`
    ),

  createJob: (data: Partial<Job>) =>
    request<Job>("/api/jobs", { method: "POST", body: JSON.stringify(data) }),

  importJobsJson: (items: unknown[]) =>
    request<{ added: number; skipped: number }>("/api/jobs/import-json", {
      method: "POST",
      body: JSON.stringify(items),
    }),

  updateJob: (id: number, data: Partial<Job>) =>
    request<Job>(`/api/jobs/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  promoteJob: (
    id: number,
    data: { region?: string; track?: string; status?: string; priority?: Priority; fit?: number }
  ) => request<Job>(`/api/jobs/${id}/promote`, { method: "POST", body: JSON.stringify(data) }),

  aiAssessJob: (id: number) =>
    request<Job>(`/api/jobs/${id}/ai-assess`, { method: "POST" }),

  bulkJobs: (data: {
    ids: number[];
    action: "set_status" | "promote" | "archive" | "delete" | "set_priority";
    status?: string;
    region?: string;
    priority?: Priority;
  }) => request<{ affected: number }>("/api/jobs/bulk", { method: "POST", body: JSON.stringify(data) }),

  deleteJob: (id: number) => request<void>(`/api/jobs/${id}`, { method: "DELETE" }),

  // Watchlist
  programScan: () => request<ProgramScan>("/api/watchlist/scan"),
  saveProgramFilters: (filters: ProgramFilters) =>
    request<ProgramScan>("/api/watchlist/scan/filters", { method: "PUT", body: JSON.stringify(filters) }),
  scanPrograms: () => request<ProgramScan>("/api/watchlist/scan", { method: "POST" }),
  listWatchlist: (params: { status?: string; priority?: string; q?: string } = {}) =>
    request<WatchlistItem[]>(`/api/watchlist${qs(params)}`),

  createWatchlist: (data: Partial<WatchlistItem>) =>
    request<WatchlistItem>("/api/watchlist", { method: "POST", body: JSON.stringify(data) }),

  updateWatchlist: (id: number, data: Partial<WatchlistItem>) =>
    request<WatchlistItem>(`/api/watchlist/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  deleteWatchlist: (id: number) => request<void>(`/api/watchlist/${id}`, { method: "DELETE" }),

  // Companies
  listCompanies: (params: { ats?: string; sector?: string; enabled?: boolean; q?: string } = {}) =>
    request<Company[]>(`/api/companies${qs(params)}`),

  listEmployerPreferences: () => request<EmployerPreference[]>("/api/companies/preferences"),

  saveEmployerPreference: (
    name: string,
    preference: EmployerPreference["preference"] | null,
    board_link = "",
  ) =>
    request<void>("/api/companies/preferences", {
      method: "PUT",
      body: JSON.stringify({ name, preference, board_link }),
    }),

  testCompany: (id: number) =>
    request<{
      ok: boolean;
      total_jobs: number;
      error?: string;
      sample: Array<{ title: string; location: string; posted: string | null }>;
    }>(`/api/companies/${id}/test`, { method: "POST" }),

  // Scans
  getScanStatus: () => request<ScanStatus>("/api/scans/status"),
  listScans: (limit = 25) => request<ScanRun[]>(`/api/scans${qs({ limit })}`),
  triggerScan: (data: {
    title_query?: string;
    filters?: ScanFilters;
    save_filters?: boolean;
    include_jobs?: boolean;
    include_phd?: boolean;
    dry_run?: boolean;
    auto_assess_ai?: boolean;
    mark_seen_only?: boolean;
  }) => request<{ run_id: number; status: ScanStatus }>("/api/scans/trigger", {
    method: "POST",
    body: JSON.stringify(data),
  }),
  importSeenFile: (kind: "job", file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ imported: number; total_in_file: number }>(`/api/scans/import-seen?kind=${kind}`, {
      method: "POST",
      body: fd,
    });
  },
  clearSeenKeys: (kind: "job") =>
    request<{ deleted: number }>(`/api/scans/seen/${kind}`, { method: "DELETE" }),

  // Settings
  getSettings: () => request<AllSettings>("/api/settings"),
  saveCandidateProfile: (profile: CandidateProfile) =>
    request<CandidateProfile>("/api/settings/candidate-profile", { method: "PUT", body: JSON.stringify(profile) }),
  updateScanFilters: (filters: ScanFilters) =>
    request<ScanFilters>("/api/settings/scan-filters", { method: "PUT", body: JSON.stringify(filters) }),
  updateLlm: (config: LlmConfig) =>
    request<LlmConfig>("/api/settings/llm", { method: "PUT", body: JSON.stringify(config) }),
  testLlm: (config: LlmConfig) =>
    request<{ ok: boolean; message: string }>("/api/settings/llm/test", {
      method: "POST",
      body: JSON.stringify(config),
    }),
  updateSchedule: (config: ScheduleConfig) =>
    request<ScheduleConfig>("/api/settings/schedule", { method: "PUT", body: JSON.stringify(config) }),

  // Excel
  importExcel: (file: File, overwriteExisting = false) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<ExcelImportResult>(`/api/excel/import?overwrite_existing=${overwriteExisting}`, {
      method: "POST",
      body: fd,
    });
  },
  exportExcelUrl: "/api/excel/export",
};
