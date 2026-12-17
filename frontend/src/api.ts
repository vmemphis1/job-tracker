import type {
  AllSettings,
  Company,
  DashboardData,
  ExcelImportResult,
  Job,
  LlmConfig,
  Priority,
  ScanRun,
  ScanStatus,
  ScheduleConfig,
  SearchProfile,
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
  // Dashboard
  getDashboard: (deadlineDays = 21) =>
    request<DashboardData>(`/api/dashboard${qs({ deadline_days: deadlineDays })}`),

  // Jobs
  listJobs: (params: {
    bucket?: string;
    view?: "applications" | "listings" | "new_finds";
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
  listWatchlist: (params: { status?: string; priority?: string; q?: string } = {}) =>
    request<WatchlistItem[]>(`/api/watchlist${qs(params)}`),

  createWatchlist: (data: Partial<WatchlistItem>) =>
    request<WatchlistItem>("/api/watchlist", { method: "POST", body: JSON.stringify(data) }),

  updateWatchlist: (id: number, data: Partial<WatchlistItem>) =>
    request<WatchlistItem>(`/api/watchlist/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  promoteWatchlist: (id: number, data: { region?: string; level?: string; status?: string }) =>
    request<Job>(`/api/watchlist/${id}/promote`, { method: "POST", body: JSON.stringify(data) }),

  deleteWatchlist: (id: number) => request<void>(`/api/watchlist/${id}`, { method: "DELETE" }),

  // Companies
  listCompanies: (params: { ats?: string; sector?: string; enabled?: boolean; q?: string } = {}) =>
    request<Company[]>(`/api/companies${qs(params)}`),

  createCompany: (data: Partial<Company>) =>
    request<Company>("/api/companies", { method: "POST", body: JSON.stringify(data) }),

  importCompaniesJson: (items: unknown[]) =>
    request<{ added: number; skipped: number }>("/api/companies/import-json", {
      method: "POST",
      body: JSON.stringify(items),
    }),

  updateCompany: (id: number, data: Partial<Company>) =>
    request<Company>(`/api/companies/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  testCompany: (id: number) =>
    request<{
      ok: boolean;
      total_jobs: number;
      error?: string;
      sample: Array<{ title: string; location: string; posted: string | null }>;
    }>(`/api/companies/${id}/test`, { method: "POST" }),

  deleteCompany: (id: number) => request<void>(`/api/companies/${id}`, { method: "DELETE" }),

  // Scans
  getScanStatus: () => request<ScanStatus>("/api/scans/status"),
  listScans: (limit = 25) => request<ScanRun[]>(`/api/scans${qs({ limit })}`),
  triggerScan: (data: {
    include_jobs?: boolean;
    include_phd?: boolean;
    dry_run?: boolean;
    auto_assess_ai?: boolean;
    mark_seen_only?: boolean;
  }) => request<{ run_id: number; status: ScanStatus }>("/api/scans/trigger", {
    method: "POST",
    body: JSON.stringify(data),
  }),
  getSeenStats: () => request<{ job: number }>("/api/scans/seen-stats"),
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
  updateProfile: (profile: SearchProfile) =>
    request<SearchProfile>("/api/settings/profile", { method: "PUT", body: JSON.stringify(profile) }),
  resetProfile: () => request<SearchProfile>("/api/settings/profile/reset", { method: "POST" }),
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
