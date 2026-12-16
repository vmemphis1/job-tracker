import type {
  AllSettings,
  AppStatus,
  Assessment,
  Ats,
  BoardCandidate,
  Company,
  LinkPreview,
  LlmConfig,
  PostingDetail,
  PostingSummary,
  Profile,
  SavedSearch,
  SearchParams,
  Summary,
  SyncConfig,
  SyncRun,
  SyncStatus,
  TrackerItem,
} from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json", ...init.headers } : init?.headers,
  });
  if (!res.ok) {
    let message = `Something went wrong (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") message = data.detail;
      else if (Array.isArray(data?.detail)) message = data.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      // not JSON
    }
    throw new ApiError(message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const patch = <T>(path: string, body: unknown) => request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
const put = <T>(path: string, body: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body) });
const del = <T>(path: string) => request<T>(path, { method: "DELETE" });

export const api = {
  summary: () => request<Summary>("/api/summary"),

  // Search
  search: (params: SearchParams, offset = 0, limit = 40, signal?: AbortSignal) =>
    request<{ total: number; items: PostingSummary[] }>("/api/postings/search", {
      method: "POST",
      body: JSON.stringify({ params, offset, limit }),
      signal,
    }),
  markAllSeen: (params: SearchParams) => post<{ updated: number }>("/api/postings/mark-seen", params),
  locations: (prefix: string) => request<string[]>(`/api/postings/locations?prefix=${encodeURIComponent(prefix)}`),

  // Postings
  posting: (id: number) => request<PostingDetail>(`/api/postings/${id}`),
  markSeen: (id: number) => post<void>(`/api/postings/${id}/seen`),
  markUnseen: (id: number) => post<void>(`/api/postings/${id}/unseen`),
  hide: (id: number) => post<void>(`/api/postings/${id}/hide`),
  unhide: (id: number) => del<void>(`/api/postings/${id}/hide`),
  editManual: (id: number, data: Partial<Pick<PostingDetail, "title" | "company" | "location" | "url" | "description">>) =>
    patch<PostingDetail>(`/api/postings/${id}`, data),
  assess: (id: number) => post<Assessment>(`/api/postings/${id}/assess`),

  // Tracker
  tracker: () => request<TrackerItem[]>("/api/tracker"),
  track: (posting_id: number, status: AppStatus = "saved") => post<PostingDetail>("/api/tracker", { posting_id, status }),
  addManual: (data: { title: string; company: string; location: string; url: string; description: string; notes: string; status: AppStatus }) =>
    post<PostingDetail>("/api/tracker/manual", data),
  previewLink: (url: string) => post<LinkPreview>("/api/tracker/preview-link", { url }),
  trackLink: (url: string, status: AppStatus) => post<PostingDetail>("/api/tracker/from-link", { url, status }),
  updateApplication: (
    id: number,
    data: Partial<{ status: AppStatus; notes: string; next_step: string; follow_up_on: string; closes_on: string; applied_at: string }>
  ) => patch<PostingDetail>(`/api/tracker/${id}`, data),
  untrack: (id: number) => del<void>(`/api/tracker/${id}`),

  // Saved searches
  createSearch: (name: string, params: SearchParams) => post<SavedSearch>("/api/searches", { name, params }),
  updateSearch: (id: number, data: { name?: string; params?: SearchParams }) => patch<SavedSearch>(`/api/searches/${id}`, data),
  openedSearch: (id: number) => post<SavedSearch>(`/api/searches/${id}/opened`),
  deleteSearch: (id: number) => del<void>(`/api/searches/${id}`),

  // Companies
  companies: () => request<Company[]>("/api/companies"),
  lookupBoards: (query: string) => post<BoardCandidate[]>("/api/companies/lookup", { query }),
  follow: (ats: Ats, token: string, name = "") => post<Company>("/api/companies", { ats, token, name }),
  updateCompany: (id: number, data: { name?: string; enabled?: boolean }) => patch<Company>(`/api/companies/${id}`, data),
  unfollow: (id: number) => del<void>(`/api/companies/${id}`),

  // Sync
  syncStatus: () => request<SyncStatus>("/api/sync/status"),
  syncNow: () => post<SyncStatus & { started: boolean }>("/api/sync"),
  syncRuns: (limit = 15) => request<SyncRun[]>(`/api/sync/runs?limit=${limit}`),

  // Settings & data
  settings: () => request<AllSettings>("/api/settings"),
  saveProfile: (p: Profile) => put<Profile>("/api/settings/profile", p),
  saveSync: (c: SyncConfig) => put<SyncConfig>("/api/settings/sync", c),
  saveLlm: (c: LlmConfig) => put<LlmConfig>("/api/settings/llm", c),
  testLlm: (c: LlmConfig) => post<{ ok: boolean; message: string }>("/api/settings/llm/test", c),
  exportUrl: "/api/data/export",
  importBackup: (text: string) =>
    request<{ companies: number; saved_searches: number; tracked: number; hidden: number }>("/api/data/import", {
      method: "POST",
      body: text,
    }),
  unhideAll: () => del<{ unhidden: number }>("/api/data/hidden"),
};
