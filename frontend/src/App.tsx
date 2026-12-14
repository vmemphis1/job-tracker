import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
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
import type { AllSettings, DashboardData, Job, ScanStatus } from "./types";
import { AddJobModal, type AddJobTarget } from "./components/AddJobModal";
import { ExcelModal } from "./components/ExcelModal";
import { JobDrawer } from "./components/JobDrawer";
import { CompaniesPage } from "./pages/CompaniesPage";
import { DashboardPage, type NavTab } from "./pages/DashboardPage";
import { JobsPage } from "./pages/JobsPage";
import { ListingsPage } from "./pages/ListingsPage";
import { NewFindsPage } from "./pages/NewFindsPage";
import { ScansPage } from "./pages/ScansPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WatchlistPage } from "./pages/WatchlistPage";

export default function App() {
  const [tab, setTab] = useState<NavTab>("dashboard");
  const [jobsInitialRegion, setJobsInitialRegion] = useState<string | undefined>(undefined);
  const [listingsInitialRegion, setListingsInitialRegion] = useState<string | undefined>(undefined);

  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [dashLoading, setDashLoading] = useState(true);
  const [settings, setSettings] = useState<AllSettings | null>(null);
  const [scanStatus, setScanStatus] = useState<ScanStatus>({
    is_running: false,
    run_id: null,
    phase: "idle",
    message: "Ready",
    started_at: null,
  });

  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [addModalTarget, setAddModalTarget] = useState<AddJobTarget | null>(null);
  const [excelOpen, setExcelOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const wasRunningRef = useRef(false);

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
    } finally {
      setDashLoading(false);
    }
    setRefreshKey((k) => k + 1);
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  // Poll scan status while a background scan is running
  useEffect(() => {
    if (!scanStatus.is_running) return;
    wasRunningRef.current = true;
    const timer = window.setInterval(async () => {
      try {
        const st = await api.getScanStatus();
        setScanStatus(st);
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
  }, [scanStatus.is_running, refreshAll, showToast]);

  const handleQuickTriggerScan = async () => {
    try {
      const res = await api.triggerScan({
        include_jobs: true,
        include_phd: false,
        dry_run: false,
      });
      setScanStatus(res.status);
      showToast("Live scan started...");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not start scan");
    }
  };

  const handleNavigate = (nextTab: NavTab, opts?: { region?: string }) => {
    if (nextTab === "jobs") {
      setJobsInitialRegion(opts?.region);
    } else if (nextTab === "listings") {
      setListingsInitialRegion(opts?.region);
    }
    setTab(nextTab);
  };

  const handleQuickPromoteFind = async (id: number) => {
    await api.promoteJob(id, { status: "Applied" });
    await refreshAll();
    showToast("Moved to Applications");
  };

  const regions = settings?.search_profile.regions.map((r) => r.name) || [
    "United States",
    "United Kingdom",
    "Australia",
    "Remote",
  ];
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
    { id: "listings", label: "Job Listings", icon: ClipboardList, badge: kpis?.listings_total },
    {
      id: "new-finds",
      label: "New Finds",
      icon: Inbox,
      badge: kpis?.new_finds_unreviewed,
      badgeTone: kpis && kpis.new_finds_unreviewed > 0 ? "bg-blue-600 text-white" : undefined,
    },
    { id: "watchlist", label: "Watchlist", icon: Bookmark, badge: kpis?.watchlist_watching },
    { id: "companies", label: "Employers", icon: Building2, badge: kpis?.companies_enabled },
    { id: "scans", label: "Scans", icon: Activity },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="flex min-h-screen bg-[#F6F7F9] text-slate-900">
      {/* Sidebar */}
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r border-slate-200/90 bg-white">
        {/* Navigation */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => handleNavigate(item.id)}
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
                      active
                        ? "bg-white/20 text-white"
                        : item.badgeTone || "bg-slate-100 text-slate-600"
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
              {scanStatus.is_running ? scanStatus.phase + "..." : "Run Live Scan"}
            </span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="mx-auto max-w-7xl px-6 py-7 lg:px-8">
          {tab === "dashboard" && (
            <DashboardPage
              data={dashboard}
              loading={dashLoading}
              showImport={showImport}
              onNavigate={handleNavigate}
              onOpenExcel={() => setExcelOpen(true)}
              onTriggerScan={handleQuickTriggerScan}
              onQuickStatusJob={async (id, status) => {
                await api.updateJob(id, { status });
                await refreshAll();
              }}
              onQuickPromoteFind={handleQuickPromoteFind}
            />
          )}

          {tab === "jobs" && (
            <JobsPage
              initialRegion={jobsInitialRegion}
              regions={regions}
              refreshKey={refreshKey}
              onSelectJob={setSelectedJob}
              onOpenAdd={() => setAddModalTarget("applications")}
              onMutated={refreshAll}
            />
          )}

          {tab === "listings" && (
            <ListingsPage
              initialRegion={listingsInitialRegion}
              regions={regions}
              refreshKey={refreshKey}
              onSelectJob={setSelectedJob}
              onOpenAdd={() => setAddModalTarget("listings")}
              onMutated={refreshAll}
              onNotify={showToast}
            />
          )}

          {tab === "new-finds" && (
            <NewFindsPage
              regions={regions}
              scanStatus={scanStatus}
              refreshKey={refreshKey}
              onTriggerScan={handleQuickTriggerScan}
              onOpenAdd={() => setAddModalTarget("new_finds")}
              onSelectJob={setSelectedJob}
              onMutated={refreshAll}
              onNotify={showToast}
            />
          )}

          {tab === "watchlist" && (
            <WatchlistPage regions={regions} refreshKey={refreshKey} onMutated={refreshAll} />
          )}

          {tab === "companies" && (
            <CompaniesPage refreshKey={refreshKey} onMutated={refreshAll} />
          )}

          {tab === "scans" && (
            <ScansPage
              scanStatus={scanStatus}
              llmEnabled={llmEnabled}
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
        regions={regions}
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
        defaultTarget={addModalTarget || "listings"}
        regions={regions}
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
