import React from "react";
import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  Briefcase,
  Building2,
  CalendarClock,
  ClipboardList,
  ExternalLink,
  FileSpreadsheet,
  Inbox,
  Loader2,
  Play,
  Radar,
} from "lucide-react";
import type { DashboardData } from "../types";
import { PriorityBadge, StatusPill, formatShortDate } from "../components/Badge";

export type NavTab =
  | "dashboard"
  | "jobs"
  | "listings"
  | "new-finds"
  | "watchlist"
  | "companies"
  | "scans"
  | "settings";

interface Props {
  data: DashboardData | null;
  loading: boolean;
  showImport: boolean;
  onNavigate: (tab: NavTab, opts?: { region?: string; jobId?: number }) => void;
  onOpenExcel: () => void;
  onTriggerScan: () => void;
  onQuickStatusJob: (id: number, status: string) => void;
  onQuickPromoteFind: (id: number) => void;
}

export function DashboardPage({
  data,
  loading,
  showImport,
  onNavigate,
  onOpenExcel,
  onTriggerScan,
  onQuickPromoteFind,
}: Props) {
  if (loading || !data) {
    return (
      <div className="flex h-64 items-center justify-center text-slate-400">
        <Loader2 className="h-6 w-6 animate-spin" />
      </div>
    );
  }

  const {
    kpis,
    status_breakdown,
    region_breakdown,
    upcoming_deadlines,
    recent_new_finds,
    watchlist_highlights,
    last_scan,
    scan_status,
  } = data;
  const isEmpty =
    kpis.applications_total === 0 &&
    kpis.listings_total === 0 &&
    kpis.new_finds_total === 0 &&
    kpis.watchlist_watching === 0;

  const pipelineStages = [
    {
      label: "In Progress",
      count: (status_breakdown["Shortlisted"] || 0) + (status_breakdown["In progress"] || 0),
      color: "bg-violet-500",
    },
    {
      label: "Applied",
      count: (status_breakdown["Applied"] || 0) + (status_breakdown["Online assessment"] || 0),
      color: "bg-blue-500",
    },
    {
      label: "Interviewing",
      count: status_breakdown["Interviewing"] || 0,
      color: "bg-amber-500",
    },
    {
      label: "Offer",
      count: status_breakdown["Offer"] || 0,
      color: "bg-emerald-500",
    },
  ];
  const pipelineTotal = pipelineStages.reduce((acc, s) => acc + s.count, 0) || 1;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Overview</h1>
        <div className="flex flex-wrap items-center gap-2">
          {showImport && (
            <button
              onClick={onOpenExcel}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-2xs hover:bg-slate-50"
            >
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
              Import Excel
            </button>
          )}
          <button
            onClick={onTriggerScan}
            disabled={scan_status.is_running}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700 disabled:opacity-60"
          >
            {scan_status.is_running ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5 fill-current" />
            )}
            {scan_status.is_running ? scan_status.message : "Run Live Scan"}
          </button>
        </div>
      </div>

      {/* Onboarding card when fresh */}
      {isEmpty && (
        <div className="rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50/90 via-white to-indigo-50/60 p-6 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <h2 className="text-base font-semibold text-slate-900">
              {kpis.companies_enabled} employer job boards ready to scan
            </h2>
            <div className="flex flex-wrap gap-2">
              {showImport && (
                <button
                  onClick={onOpenExcel}
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
                >
                  <FileSpreadsheet className="h-4 w-4" /> Import Excel Workbook
                </button>
              )}
              <button
                onClick={() => onNavigate("settings")}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Configure Rules
              </button>
            </div>
          </div>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
        <button
          onClick={() => onNavigate("jobs")}
          className="group rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-2xs transition hover:border-emerald-300 hover:shadow-sm"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Applications</span>
            <Briefcase className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">
            {kpis.applications_total}
          </div>
        </button>

        <button
          onClick={() => onNavigate("listings")}
          className="group rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-2xs transition hover:border-blue-300 hover:shadow-sm"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Job Listings</span>
            <ClipboardList className="h-4 w-4 text-slate-400 group-hover:text-blue-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">
            {kpis.listings_total}
          </div>
        </button>

        <button
          onClick={() => onNavigate("new-finds")}
          className="group rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-2xs transition hover:border-blue-300 hover:shadow-sm"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">New Finds</span>
            <Inbox className="h-4 w-4 text-blue-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">
            {kpis.new_finds_unreviewed}
          </div>
        </button>

        <button
          onClick={() => onNavigate("watchlist")}
          className="group rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-2xs transition hover:border-sky-300 hover:shadow-sm"
        >
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-medium">Watchlist</span>
            <Bookmark className="h-4 w-4 text-sky-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">
            {kpis.watchlist_watching}
          </div>
        </button>
      </div>

      {/* Pipeline bar + Regions */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Application Pipeline</h2>
            <button
              onClick={() => onNavigate("jobs")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              Open <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="mt-4 flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
            {pipelineStages.map((st) =>
              st.count > 0 ? (
                <div
                  key={st.label}
                  style={{ width: `${(st.count / pipelineTotal) * 100}%` }}
                  className={`${st.color} transition-all`}
                  title={`${st.label}: ${st.count}`}
                />
              ) : null
            )}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {pipelineStages.map((st) => (
              <div key={st.label} className="rounded-xl bg-slate-50 px-3 py-2">
                <div className="flex items-center gap-1.5">
                  <span className={`h-2 w-2 rounded-full ${st.color}`} />
                  <span className="truncate text-[11px] font-medium text-slate-500">{st.label}</span>
                </div>
                <div className="mt-1 text-lg font-semibold text-slate-900 tabular-nums">{st.count}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Regions + Scanner Health */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Listings by Region</h2>
            {region_breakdown.length === 0 ? (
              <p className="mt-3 text-xs text-slate-400">No open listings yet.</p>
            ) : (
              <div className="mt-3 space-y-2">
                {region_breakdown.map((rb) => (
                  <button
                    key={rb.region}
                    onClick={() => onNavigate("listings", { region: rb.region })}
                    className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs hover:bg-slate-50"
                  >
                    <span className="font-medium text-slate-700">{rb.region}</span>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 font-semibold text-slate-700 tabular-nums">
                      {rb.count}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="mt-4 border-t border-slate-100 pt-3 flex items-center justify-between text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <Building2 className="h-3.5 w-3.5" /> {kpis.companies_enabled} active boards
            </span>
            <span className="tabular-nums">{kpis.seen_jobs.toLocaleString()} seen</span>
          </div>
        </div>
      </div>

      {/* Deadlines + Today's New Finds */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Upcoming Deadlines */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-rose-500" />
              <h2 className="text-sm font-semibold text-slate-900">Closing Within 21 Days</h2>
            </div>
            <span className="text-xs text-slate-400 tabular-nums">{upcoming_deadlines.length} open</span>
          </div>
          {upcoming_deadlines.length === 0 ? (
            <div className="mt-6 rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400">
              No deadlines closing in the next 21 days.
            </div>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {upcoming_deadlines.slice(0, 8).map((dl) => (
                <div key={`${dl.kind}-${dl.id}`} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={dl.priority} />
                      <span className="truncate text-sm font-medium text-slate-900">{dl.title}</span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                      <span className="font-medium text-slate-600">{dl.org}</span>
                      {dl.region_or_city && (
                        <>
                          <span>·</span>
                          <span>{dl.region_or_city}</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`rounded-md px-2 py-0.5 text-xs font-semibold tabular-nums ${
                        dl.days_left <= 3
                          ? "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
                          : dl.days_left <= 10
                          ? "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {dl.days_left === 0 ? "Today" : `${dl.days_left}d left`}
                    </span>
                    {dl.link && (
                      <a
                        href={dl.link}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Today's New Finds */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Radar className="h-4 w-4 text-blue-600" />
              <h2 className="text-sm font-semibold text-slate-900">Today&apos;s New Finds</h2>
            </div>
            <button
              onClick={() => onNavigate("new-finds")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {recent_new_finds.length === 0 ? (
            <div className="mt-6 rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400">
              No new finds today.
            </div>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {recent_new_finds.map((f) => (
                <div key={f.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={f.priority} />
                      <span className="truncate text-sm font-medium text-slate-900">{f.role}</span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                      <span className="font-medium text-slate-600">{f.company}</span>
                      {f.location && (
                        <>
                          <span>·</span>
                          <span className="truncate">{f.location}</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      onClick={() => onQuickPromoteFind(f.id)}
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-300 hover:text-emerald-700"
                    >
                      Applied
                    </button>
                    {f.link && (
                      <a
                        href={f.link}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Watchlist & Last Scan footer row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Watchlist</h2>
            <button
              onClick={() => onNavigate("watchlist")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {watchlist_highlights.length === 0 ? (
            <p className="mt-4 text-xs text-slate-400">No upcoming programs on your watchlist.</p>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {watchlist_highlights.map((w) => (
                <div key={w.id} className="flex items-center justify-between gap-3 py-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={w.priority} />
                      <span className="truncate text-sm font-medium text-slate-900">{w.program}</span>
                    </div>
                    <p className="text-xs text-slate-500">
                      {w.company} {w.expected_open ? `· ${w.expected_open}` : ""}
                    </p>
                  </div>
                  <StatusPill status={w.status || "Watching"} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Last Scan</h2>
            <button
              onClick={() => onNavigate("scans")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              History <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {last_scan ? (
            <div className="mt-3 space-y-3">
              <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs">
                <span className="text-slate-500">Last run ({last_scan.trigger})</span>
                <span className="font-medium text-slate-800">{formatShortDate(last_scan.started_at)}</span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl border border-slate-100 p-2.5">
                  <div className="text-base font-bold text-slate-900 tabular-nums">{last_scan.total_scanned}</div>
                  <div className="text-[11px] text-slate-500">Matched</div>
                </div>
                <div className="rounded-xl border border-slate-100 p-2.5">
                  <div className="text-base font-bold text-blue-600 tabular-nums">{last_scan.flagged_jobs}</div>
                  <div className="text-[11px] text-slate-500">Flagged</div>
                </div>
                <div className="rounded-xl border border-slate-100 p-2.5">
                  <div className={`text-base font-bold tabular-nums ${last_scan.error_count > 0 ? "text-amber-600" : "text-slate-700"}`}>
                    {last_scan.error_count}
                  </div>
                  <div className="text-[11px] text-slate-500">Errors</div>
                </div>
              </div>
            </div>
          ) : (
            <div className="mt-4 flex items-center gap-3 rounded-xl bg-slate-50 p-4 text-xs text-slate-600">
              <AlertCircle className="h-4 w-4 text-slate-400 shrink-0" />
              No scans run yet across {kpis.companies_enabled} active boards.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
