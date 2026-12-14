import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  ExternalLink,
  EyeOff,
  Loader2,
  Play,
  RefreshCw,
  Save,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import type { ScanRun, ScanStatus, ScheduleConfig } from "../types";
import { PriorityBadge } from "../components/Badge";

interface Props {
  scanStatus: ScanStatus;
  llmEnabled: boolean;
  refreshKey: number;
  onScanStarted: () => void;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function ScansPage({ scanStatus, llmEnabled, refreshKey, onScanStarted }: Props) {
  const [runs, setRuns] = useState<ScanRun[]>([]);
  const [seenJobsCount, setSeenJobsCount] = useState(0);
  const [schedule, setSchedule] = useState<ScheduleConfig | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const [dryRun, setDryRun] = useState(false);
  const [autoAi, setAutoAi] = useState(false);

  const [savingSchedule, setSavingSchedule] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [r, s, cfg] = await Promise.all([api.listScans(30), api.getSeenStats(), api.getSettings()]);
    setRuns(r);
    setSeenJobsCount(s.job);
    setSchedule(cfg.schedule_config);
    if (r.length > 0 && expandedId === null) setExpandedId(r[0].id);
  };

  useEffect(() => {
    load();
  }, [refreshKey, scanStatus.is_running]);

  const handleRun = async (markSeenOnly = false) => {
    setError(null);
    setMsg(null);
    try {
      await api.triggerScan({
        include_jobs: true,
        include_phd: false,
        dry_run: markSeenOnly ? false : dryRun,
        auto_assess_ai: autoAi,
        mark_seen_only: markSeenOnly,
      });
      onScanStarted();
      setMsg(markSeenOnly ? "Baseline scan started..." : "Scan started in background.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start scan");
    }
  };

  const handleSaveSchedule = async () => {
    if (!schedule) return;
    setSavingSchedule(true);
    setMsg(null);
    try {
      await api.updateSchedule({ ...schedule, include_jobs: true, include_phd: false });
      setMsg("Automatic scan schedule saved.");
    } finally {
      setSavingSchedule(false);
    }
  };

  const handleClearSeen = async () => {
    if (!window.confirm("Clear all job seen keys? The next scan will treat all live postings as brand new.")) return;
    await api.clearSeenKeys("job");
    await load();
  };

  const toggleDay = (d: number) => {
    if (!schedule) return;
    const exists = schedule.days_of_week.includes(d);
    const next = exists
      ? schedule.days_of_week.filter((x) => x !== d)
      : [...schedule.days_of_week, d].sort();
    setSchedule({ ...schedule, days_of_week: next });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">Scans</h1>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
      )}
      {msg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800">{msg}</div>
      )}

      {/* Live Scan Status */}
      {scanStatus.is_running && (
        <div className="flex items-center gap-3 rounded-2xl border border-blue-200 bg-blue-50 px-5 py-4 text-sm text-blue-900">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600 shrink-0" />
          <div>
            <div className="font-semibold">Scan in progress ({scanStatus.phase})</div>
            <div className="text-xs text-blue-700">{scanStatus.message}</div>
          </div>
        </div>
      )}

      {/* Run Controls + Schedule */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Manual Trigger */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4">
          <h2 className="text-sm font-semibold text-slate-900">On-Demand Scan</h2>
          <div className="grid grid-cols-2 gap-2.5 text-xs text-slate-700">
            <label className="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 cursor-pointer">
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
                className="rounded border-slate-300"
              />
              Dry Run
            </label>
            <label
              className={`flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 ${
                llmEnabled ? "cursor-pointer" : "opacity-50"
              }`}
            >
              <input
                type="checkbox"
                checked={autoAi}
                disabled={!llmEnabled}
                onChange={(e) => setAutoAi(e.target.checked)}
                className="rounded border-slate-300"
              />
              AI Assess New Finds
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              onClick={() => handleRun(false)}
              disabled={scanStatus.is_running}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700 disabled:opacity-50"
            >
              {scanStatus.is_running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
              {dryRun ? "Run Dry-Run" : "Run Scan"}
            </button>
            <button
              onClick={() => handleRun(true)}
              disabled={scanStatus.is_running}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <EyeOff className="h-3.5 w-3.5 text-slate-500" />
              Mark Live as Seen
            </button>
          </div>

          {/* Seen Keys summary */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
            <span className="tabular-nums">
              Seen postings: <strong className="text-slate-700">{seenJobsCount.toLocaleString()}</strong>
            </span>
            <button
              onClick={handleClearSeen}
              className="inline-flex items-center gap-1 text-rose-600 hover:underline"
            >
              <Trash2 className="h-3 w-3" /> Reset cache
            </button>
          </div>
        </div>

        {/* Automatic Schedule */}
        {schedule && (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-blue-600" />
                <h2 className="text-sm font-semibold text-slate-900">Automatic Schedule</h2>
              </div>
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={schedule.enabled}
                  onChange={(e) => setSchedule({ ...schedule, enabled: e.target.checked })}
                  className="rounded border-slate-300"
                />
                {schedule.enabled ? "Enabled" : "Paused"}
              </label>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {WEEKDAYS.map((day, idx) => {
                const active = schedule.days_of_week.includes(idx);
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() => toggleDay(idx)}
                    className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                      active
                        ? "bg-slate-900 text-white"
                        : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <div className="flex items-center gap-1.5">
                <span className="text-slate-600">Time:</span>
                <input
                  type="number"
                  min={0}
                  max={23}
                  value={schedule.hour}
                  onChange={(e) => setSchedule({ ...schedule, hour: Number(e.target.value) })}
                  className="w-16 rounded-lg border border-slate-200 px-2 py-1 text-center tabular-nums"
                />
                <span>:</span>
                <input
                  type="number"
                  min={0}
                  max={59}
                  value={schedule.minute}
                  onChange={(e) => setSchedule({ ...schedule, minute: Number(e.target.value) })}
                  className="w-16 rounded-lg border border-slate-200 px-2 py-1 text-center tabular-nums"
                />
              </div>
              <button
                onClick={handleSaveSchedule}
                disabled={savingSchedule}
                className="ml-auto inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" /> Save Schedule
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Run History */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-2xs overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Run History</h2>
          <button
            onClick={load}
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-900"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
        {runs.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-400">No scan runs recorded yet.</div>
        ) : (
          <div className="divide-y divide-slate-100">
            {runs.map((run) => {
              const isOpen = expandedId === run.id;
              return (
                <div key={run.id}>
                  <button
                    onClick={() => setExpandedId(isOpen ? null : run.id)}
                    className="flex w-full flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-left hover:bg-slate-50/70"
                  >
                    <div className="flex items-center gap-2.5">
                      {isOpen ? (
                        <ChevronDown className="h-4 w-4 text-slate-400" />
                      ) : (
                        <ChevronRight className="h-4 w-4 text-slate-400" />
                      )}
                      {run.status === "running" ? (
                        <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                      ) : run.status === "failed" ? (
                        <AlertTriangle className="h-4 w-4 text-rose-500" />
                      ) : (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      )}
                      <span className="text-sm font-medium text-slate-900 tabular-nums">
                        {new Date(run.started_at).toLocaleString()}
                      </span>
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 uppercase">
                        {run.trigger}
                      </span>
                      {run.summary?.mark_seen_only && (
                        <span className="rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                          baseline init
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-4 text-xs text-slate-600 tabular-nums">
                      <span>Scanned: <strong>{run.total_scanned}</strong></span>
                      <span>New: <strong>{run.new_seen}</strong></span>
                      <span className="text-blue-700">Flagged: <strong>{run.flagged_jobs}</strong></span>
                      {run.error_count > 0 && (
                        <span className="text-amber-700">Errors: <strong>{run.error_count}</strong></span>
                      )}
                    </div>
                  </button>
                  {isOpen && (
                    <div className="border-t border-slate-100 bg-slate-50/60 px-6 py-4 space-y-3 text-xs">
                      {run.summary?.flagged_job_items && run.summary.flagged_job_items.length > 0 && (
                        <div>
                          <div className="font-semibold text-slate-700 mb-1.5">Flagged Roles</div>
                          <div className="space-y-1">
                            {run.summary.flagged_job_items.map((f, idx) => (
                              <div key={idx} className="flex items-center justify-between gap-2 rounded-lg bg-white px-3 py-1.5 border border-slate-200/70">
                                <div className="flex items-center gap-2 min-w-0">
                                  <PriorityBadge priority={f.priority} />
                                  <span className="font-semibold text-slate-900">{f.company}:</span>
                                  <span className="truncate text-slate-700">{f.role}</span>
                                  <span className="text-slate-400">({f.location})</span>
                                </div>
                                {f.link && (
                                  <a href={f.link} target="_blank" rel="noreferrer" className="text-blue-600 shrink-0">
                                    <ExternalLink className="h-3.5 w-3.5" />
                                  </a>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      {run.log_text && (
                        <pre className="max-h-48 overflow-y-auto rounded-xl bg-slate-900 p-3 font-mono text-[11px] leading-relaxed text-slate-200">
                          {run.log_text}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
