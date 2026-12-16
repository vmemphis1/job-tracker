import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bookmark, Building2, KanbanSquare, Loader2, RefreshCw, Search, Settings, X } from "lucide-react";
import { api } from "./api";
import { AppContext, useApp, type AppContextValue, type SearchState, type ToastAction } from "./app-context";
import { cx } from "./components/ui";
import { plural, timeAgo } from "./lib/format";
import { useHashRoute, usePersistentState, type Route } from "./lib/hooks";
import { CompaniesPage } from "./pages/CompaniesPage";
import { SearchPage } from "./pages/SearchPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TrackerPage } from "./pages/TrackerPage";
import { DEFAULT_PARAMS, type SavedSearch, type Summary } from "./types";

interface Toast {
  id: number;
  message: string;
  action?: ToastAction;
}

export default function App() {
  const [route, navigate] = useHashRoute();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [dataVersion, setDataVersion] = useState(0);
  const [llmEnabled, setLlmEnabled] = useState(false);
  const [toast, setToast] = useState<Toast | null>(null);
  const [search, setSearch] = usePersistentState<SearchState>("search", { params: DEFAULT_PARAMS, savedId: null });
  const wasSyncing = useRef(false);

  const notify = useCallback((message: string, action?: ToastAction) => {
    const id = Date.now();
    setToast({ id, message, action });
    window.setTimeout(() => setToast((t) => (t?.id === id ? null : t)), action ? 6000 : 3500);
  }, []);

  const refreshSummary = useCallback(async () => {
    try {
      const s = await api.summary();
      setSummary(s);
      if (wasSyncing.current && !s.sync.running) {
        setDataVersion((v) => v + 1);
        const found = s.sync.last_run?.new_postings ?? 0;
        if (found > 0) notify(`Found ${plural(found, "new job")}`);
      }
      wasSyncing.current = s.sync.running;
    } catch {
      // server restarting; try again on the next poll
    }
  }, [notify]);

  useEffect(() => {
    refreshSummary();
    api.settings().then((s) => setLlmEnabled(s.llm.enabled)).catch(() => {});
  }, [refreshSummary]);

  // Poll quickly while a sync is running so progress shows, slowly otherwise to notice scheduled syncs.
  const syncing = summary?.sync.running ?? false;
  useEffect(() => {
    const t = window.setInterval(refreshSummary, syncing ? 1500 : 60000);
    return () => window.clearInterval(t);
  }, [syncing, refreshSummary]);

  const syncNow = useCallback(async () => {
    try {
      await api.syncNow();
      wasSyncing.current = true;
      await refreshSummary();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Couldn't start sync");
    }
  }, [refreshSummary, notify]);

  const openSavedSearch = useCallback(
    (s: SavedSearch) => {
      setSearch({ params: { ...DEFAULT_PARAMS, ...s.params }, savedId: s.id });
      navigate("search");
      api.openedSearch(s.id).then(refreshSummary).catch(() => {});
    },
    [setSearch, navigate, refreshSummary]
  );

  const showCompanyJobs = useCallback(
    (companyId: number) => {
      setSearch({ params: { ...DEFAULT_PARAMS, company_ids: [companyId], sort: "newest" }, savedId: null });
      navigate("search");
    },
    [setSearch, navigate]
  );

  const ctx: AppContextValue = useMemo(
    () => ({
      summary,
      refreshSummary,
      notify,
      navigate,
      dataVersion,
      bumpData: () => setDataVersion((v) => v + 1),
      llmEnabled,
      setLlmEnabled,
      search,
      setSearch,
      openSavedSearch,
      showCompanyJobs,
      syncNow,
    }),
    [summary, refreshSummary, notify, navigate, dataVersion, llmEnabled, search, setSearch, openSavedSearch, showCompanyJobs, syncNow]
  );

  return (
    <AppContext.Provider value={ctx}>
      <div className="flex h-screen overflow-hidden bg-slate-50 text-slate-900">
        <Sidebar route={route} />
        <main className="min-w-0 flex-1 overflow-hidden pb-14 md:pb-0">
          {route === "search" && <SearchPage />}
          {route === "tracker" && <TrackerPage />}
          {route === "companies" && <CompaniesPage />}
          {route === "settings" && <SettingsPage />}
        </main>
        <MobileNav route={route} />
      </div>
      {toast && (
        <div className="pointer-events-none fixed inset-x-0 bottom-5 z-[60] flex justify-center px-4">
          <div className="pointer-events-auto flex items-center gap-3 rounded-xl bg-slate-900 py-2.5 pl-4 pr-2 text-sm text-white shadow-xl">
            <span>{toast.message}</span>
            {toast.action && (
              <button
                onClick={() => {
                  toast.action?.run();
                  setToast(null);
                }}
                className="rounded-md px-2 py-1 font-semibold text-indigo-300 hover:bg-white/10"
              >
                {toast.action.label}
              </button>
            )}
            <button onClick={() => setToast(null)} className="rounded-md p-1 text-slate-400 hover:bg-white/10" aria-label="Dismiss">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </AppContext.Provider>
  );
}

function Sidebar({ route }: { route: Route }) {
  const { summary, navigate, search, openSavedSearch, syncNow } = useApp();
  const items: Array<{ id: Route; label: string; icon: React.ComponentType<{ className?: string }>; badge?: React.ReactNode }> = [
    { id: "search", label: "Search jobs", icon: Search },
    {
      id: "tracker",
      label: "Tracker",
      icon: KanbanSquare,
      badge: summary ? (
        summary.tracker.due > 0 ? (
          <span className="rounded-full bg-amber-500 px-1.5 text-[11px] font-semibold text-white" title="Follow-ups or deadlines due">
            {summary.tracker.due}
          </span>
        ) : summary.tracker.active > 0 ? (
          <Count n={summary.tracker.active} />
        ) : null
      ) : null,
    },
    {
      id: "companies",
      label: "Companies",
      icon: Building2,
      badge: summary && summary.companies.followed > 0 ? <Count n={summary.companies.followed} /> : null,
    },
    { id: "settings", label: "Settings", icon: Settings },
  ];
  const sync = summary?.sync;

  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
      <div className="flex h-14 items-center gap-2 px-5">
        <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white">
          <Bookmark className="h-4 w-4" />
        </div>
        <span className="text-[15px] font-semibold tracking-tight">Job Tracker</span>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 pb-4">
        {items.map((item) => {
          const Icon = item.icon;
          const active = route === item.id;
          return (
            <React.Fragment key={item.id}>
              <button
                onClick={() => navigate(item.id)}
                className={cx(
                  "mt-0.5 flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                  active ? "bg-slate-100 text-slate-900" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                )}
              >
                <Icon className={cx("h-4 w-4", active ? "text-indigo-600" : "text-slate-400")} />
                <span className="flex-1 text-left">{item.label}</span>
                {item.badge}
              </button>
              {item.id === "search" && summary && summary.saved_searches.length > 0 && (
                <div className="mb-2 ml-4 mt-1 border-l border-slate-100 pl-2">
                  {summary.saved_searches.map((s) => {
                    const activeSaved = route === "search" && search.savedId === s.id;
                    return (
                      <button
                        key={s.id}
                        onClick={() => openSavedSearch(s)}
                        className={cx(
                          "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px]",
                          activeSaved ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-50"
                        )}
                        title={s.new_count ? `${plural(s.new_count, "new job")} since you last looked` : s.name}
                      >
                        <span className="flex-1 truncate">{s.name}</span>
                        {s.new_count > 0 && (
                          <span className="rounded-full bg-indigo-600 px-1.5 text-[11px] font-semibold text-white">{s.new_count}</span>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </React.Fragment>
          );
        })}
      </nav>

      <div className="border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
        {sync?.running ? (
          <div className="flex items-center gap-2">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
            <span className="truncate">{sync.total ? `Checking boards… ${sync.done}/${sync.total}` : "Starting sync…"}</span>
          </div>
        ) : summary && summary.companies.followed > 0 ? (
          <div className="flex items-center justify-between gap-2">
            <span className="truncate" title={sync?.last_run?.finished_at || ""}>
              {sync?.last_run ? `Updated ${timeAgo(sync.last_run.finished_at)}` : "Not synced yet"}
              {summary.open_jobs > 0 && <span className="block text-slate-400">{plural(summary.open_jobs, "open job")}</span>}
            </span>
            <button onClick={syncNow} className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" title="Check for new jobs now">
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : (
          <span className="text-slate-400">Follow companies to start</span>
        )}
      </div>
    </aside>
  );
}

function Count({ n }: { n: number }) {
  return <span className="text-xs tabular-nums text-slate-400">{n}</span>;
}

function MobileNav({ route }: { route: Route }) {
  const { navigate, summary } = useApp();
  const items: Array<[Route, string, React.ComponentType<{ className?: string }>]> = [
    ["search", "Search", Search],
    ["tracker", "Tracker", KanbanSquare],
    ["companies", "Companies", Building2],
    ["settings", "Settings", Settings],
  ];
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 flex border-t border-slate-200 bg-white md:hidden">
      {items.map(([id, label, Icon]) => (
        <button
          key={id}
          onClick={() => navigate(id)}
          className={cx("relative flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px]", route === id ? "text-indigo-600" : "text-slate-500")}
        >
          <Icon className="h-5 w-5" />
          {label}
          {id === "tracker" && summary && summary.tracker.due > 0 && <span className="absolute right-1/4 top-1.5 h-2 w-2 rounded-full bg-amber-500" />}
        </button>
      ))}
    </nav>
  );
}
