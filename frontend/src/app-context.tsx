import { createContext, useContext } from "react";
import type { Route } from "./lib/hooks";
import type { SavedSearch, SearchParams, Summary } from "./types";

export interface ToastAction {
  label: string;
  run: () => void;
}

export interface SearchState {
  params: SearchParams;
  savedId: number | null;
}

export interface AppContextValue {
  summary: Summary | null;
  refreshSummary: () => Promise<void>;
  notify: (message: string, action?: ToastAction) => void;
  navigate: (route: Route) => void;
  /** Bumps whenever job data changes in bulk (a sync finished, a backup was imported). */
  dataVersion: number;
  bumpData: () => void;
  llmEnabled: boolean;
  setLlmEnabled: (v: boolean) => void;
  search: SearchState;
  setSearch: (s: SearchState | ((prev: SearchState) => SearchState)) => void;
  openSavedSearch: (s: SavedSearch) => void;
  showCompanyJobs: (companyId: number) => void;
  syncNow: () => Promise<void>;
}

export const AppContext = createContext<AppContextValue | null>(null);

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp outside provider");
  return ctx;
}
