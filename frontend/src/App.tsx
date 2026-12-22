import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  FileText,
  Bookmark,
  Briefcase,
  Building2,
  ClipboardList,
  FileSpreadsheet,
  Inbox,
  LayoutDashboard,
  Loader2,
  Play,
  Settings,
} from "lucide-react";
import { api } from "./api";
import { scanSearchFields, type ScanSearchFields } from "./scanSearch";
import type { AllSettings, DashboardData, Job, ScanStatus } from "./types";
import { AddJobModal, type AddJobTarget } from "./components/AddJobModal";
import { ExcelModal } from "./components/ExcelModal";
import { JobDrawer } from "./components/JobDrawer";
import { CompaniesPage } from "./pages/CompaniesPage";
import { DashboardPage, type NavTab } from "./pages/DashboardPage";
import { defaultJobFilters, JobsPage } from "./pages/JobsPage";
import { ResumePage } from "./pages/ResumePage";
import { ScansPage } from "./pages/ScansPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WatchlistPage } from "./pages/WatchlistPage";

function duration(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function ScanProgress({ status }: { status: ScanStatus }) {
  const { completed = 0, total = 0, elapsed_seconds = 0, remaining_seconds, phase_seconds } = status;
  return (
    <section aria-label="Scan progress" className="mb-5 rounded border border-slate-200 bg-white px-4 py-3">
      <div className="bar">
        <span className="font-semibold text-slate-900">
          {status.message}{total > 0 && ` · ${completed.toLocaleString()} of ${total.toLocaleString()}`}
        </span>
        <span className="tabular-nums">
          {duration(elapsed_seconds)} elapsed
          {remaining_seconds ? ` · About ${duration(remaining_seconds)} left`
            : phase_seconds ? ` · About ${duration(phase_seconds)} left in this step` : ""}
        </span>
      </div>
      <progress aria-label={status.message} className="mt-2 block h-1.5 w-full accent-blue-800"
        value={total ? completed : undefined} max={total || 1} />
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState<NavTab>("dashboard");
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [settings, setSettings] = useState<AllSettings | null>(null);
  const [scanStatus, setScanStatus] = useState<ScanStatus>({
    is_running: false,
    run_id: null,
    phase: "idle",
    message: "Ready",
    started_at: null,
  });

  const [refreshKey, setRefreshKey] = useState(0);
  const [scanSearchDraft, setScanSearchDraft] = useState<ScanSearchFields | null>(null);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [addModalTarget, setAddModalTarget] = useState<AddJobTarget | null>(null);
  const [excelOpen, setExcelOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [jobFilters, setJobFilters] = useState(() => ({
    applications: defaultJobFilters("applications"),
    openings: defaultJobFilters("available"),
  }));
  const jobView = tab === "jobs" ? "applications" : tab === "new-finds" ? "recent" : "available";
  const filterGroup = jobView === "applications" ? "applications" : "openings";
  const scanSearch = scanSearchDraft ?? scanSearchFields(settings?.scan_filters);

  const wasRunningRef = useRef(false);
  const phaseRef = useRef("");

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => {
      setToast((curr) => (curr === msg ? null : curr));
    }, 3500);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [d, s] = await Promise.all([api.getDashboard(), api.getSettings()]);
      setDashboard(d);
      setSettings(s);
      setScanStatus(d.scan_status);
    } catch (error) {
      showToast(String(error));
    }
    setRefreshKey((k) => k + 1);
  }, [showToast]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  // Poll scan status while a background scan is running
  useEffect(() => {
    if (!scanStatus.is_running) {
      const idle = window.setInterval(async () => {
        if (document.hidden) return;
        const data = await api.getDashboard().catch(() => null);
        if (!data) return;
        setDashboard(data);
        setScanStatus(data.scan_status);
        if (
          data.last_scan?.id !== dashboard?.last_scan?.id ||
          data.watchlist_updated !== dashboard?.watchlist_updated ||
          data.kpis.available_count !== dashboard?.kpis.available_count ||
          data.kpis.recent_count !== dashboard?.kpis.recent_count
        ) {
          setRefreshKey((k) => k + 1);
        }
      }, 30000);
      return () => window.clearInterval(idle);
    }
    wasRunningRef.current = true;
    const timer = window.setInterval(async () => {
      try {
        const st = await api.getScanStatus();
        setScanStatus(st);
        // The jobs are already saved when the AI starts to assess them.
        if (st.phase === "ai" && phaseRef.current !== "ai") setRefreshKey((k) => k + 1);
        phaseRef.current = st.phase;
        if (!st.is_running && wasRunningRef.current) {
          wasRunningRef.current = false;
          await refreshAll();
          showToast(st.message || "Scan finished!");
        }
      } catch {
        // ignore transient poll errors
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [scanStatus.is_running, refreshAll, showToast, dashboard]);

  const handleQuickTriggerScan = async () => {
    try {
      const res = await api.triggerScan({
        include_jobs: true,
        include_phd: false,
        dry_run: false,
      });
      setScanStatus(res.status);
      if (!res.status.is_running) await refreshAll();
      showToast("Live scan started...");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not start scan");
    }
  };

  const llmEnabled = settings?.llm_config.enabled ?? false;
  const kpis = dashboard?.kpis;
  const showImport = dashboard !== null && !dashboard.has_imported;

  const navItems: Array<{
    id: NavTab;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    badge?: number;
    badgeTone?: string;
  }> = [
    { id: "dashboard", label: "Overview", icon: LayoutDashboard },
    { id: "jobs", label: "Applications", icon: Briefcase, badge: kpis?.applications_total },
    { id: "listings", label: "Job Listings", icon: ClipboardList, badge: kpis?.available_count },
    {
      id: "new-finds",
      label: "New Finds",
      icon: Inbox,
      badge: kpis?.recent_count,
      badgeTone: kpis && kpis.recent_count > 0 ? "bg-blue-600 text-white" : undefined,
    },
    { id: "watchlist", label: "Watchlist", icon: Bookmark, badge: kpis?.watchlist_watching },
    { id: "resume", label: "Resume check", icon: FileText },
    { id: "companies", label: "Employers", icon: Building2 },
    { id: "scans", label: "Scans", icon: Activity },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="workspace flex min-h-screen bg-[#f4f6f8] text-slate-900">
      {/* Sidebar */}
      <aside className="sticky top-0 flex h-screen w-56 shrink-0 flex-col border-r border-slate-200/90 bg-white">
        <div className="brand">
          <Briefcase size={20} /> Job Tracker
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                aria-current={active ? "page" : undefined}
                onClick={() => setTab(item.id)}
                className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-[13px] font-medium transition ${
                  active
                    ? "bg-slate-900 text-white shadow-xs"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <span className="flex items-center gap-2.5 truncate">
                  <Icon className={`h-4 w-4 shrink-0 ${active ? "text-white" : "text-slate-400"}`} />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.badge !== undefined && item.badge > 0 && (
                  <span
                    className={`ml-2 rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                      active ? "bg-white/20 text-white" : item.badgeTone || "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Bottom quick tools */}
        <div className="border-t border-slate-100 p-3 space-y-2">
          {showImport && (
            <button
              onClick={() => setExcelOpen(true)}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
              Import Excel
            </button>
          )}
          <button
            onClick={handleQuickTriggerScan}
            disabled={scanStatus.is_running}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-3 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700 disabled:opacity-60"
          >
            {scanStatus.is_running ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5 fill-current" />
            )}
            <span className="truncate">
              {scanStatus.is_running ? "Scanning…" : "Run scan"}
            </span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="mx-auto max-w-7xl px-6 py-7 lg:px-8">
          {scanStatus.is_running && <ScanProgress status={scanStatus} />}
          {tab === "dashboard" && (
            <DashboardPage
              data={dashboard}
              onNavigate={setTab}
              onJob={(id) =>
                api
                  .getJob(id)
                  .then(setSelectedJob)
                  .catch((e) => showToast(e.message))
              }
            />
          )}
          {tab === "resume" && <ResumePage />}
          {(tab === "jobs" || tab === "listings" || tab === "new-finds") && (
            <JobsPage
              key={tab}
              view={jobView}
              filters={jobFilters[filterGroup]}
              onFiltersChange={(patch) =>
                setJobFilters((current) => ({
                  ...current,
                  [filterGroup]: { ...current[filterGroup], ...patch },
                }))
              }
              refreshKey={refreshKey}
              onSelectJob={setSelectedJob}
              onOpenAdd={() => setAddModalTarget(tab === "jobs" ? "applications" : "new_finds")}
              onMutated={refreshAll}
              onNotify={showToast}
            />
          )}

          {tab === "watchlist" && (
            <WatchlistPage refreshKey={refreshKey} onMutated={refreshAll} />
          )}

          {tab === "companies" && <CompaniesPage refreshKey={refreshKey} onMutated={refreshAll} />}

          {tab === "scans" && (
            <ScansPage
              scanStatus={scanStatus}
              search={scanSearch}
              onSearchChange={(patch) => setScanSearchDraft((current) => ({ ...(current ?? scanSearch), ...patch }))}
              refreshKey={refreshKey}
              onScanStarted={async () => {
                setScanStatus(await api.getScanStatus());
              }}
            />
          )}

          {tab === "settings" && <SettingsPage onSettingsUpdated={refreshAll} />}
        </div>
      </main>

      {/* Slide-over Job Inspector */}
      <JobDrawer
        job={selectedJob}

        llmEnabled={llmEnabled}
        onClose={() => setSelectedJob(null)}
        onUpdated={(updated) => {
          setSelectedJob(updated);
          refreshAll();
          showToast("Saved changes");
        }}
        onDeleted={() => {
          refreshAll();
          showToast("Role deleted");
        }}
      />

      {/* Add Job Modal */}
      <AddJobModal
        open={addModalTarget !== null}
        defaultTarget={addModalTarget || "new_finds"}

        onClose={() => setAddModalTarget(null)}
        onCreated={() => {
          refreshAll();
          showToast("Role added");
        }}
      />

      {/* Excel Modal */}
      <ExcelModal
        open={excelOpen}
        onClose={() => setExcelOpen(false)}
        onImported={() => {
          refreshAll();
          showToast("Workbook imported!");
        }}
      />

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-medium text-white shadow-lg">
          {toast}
        </div>
      )}
    </div>
  );
}
