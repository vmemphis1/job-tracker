import { AdzunaLink } from "../components/AdzunaLink";
import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  ExternalLink,
  Loader2,
  Play,
  RefreshCw,
  Save,
  Trash2,
} from "lucide-react";
import { SearchTerms } from "../components/SearchTerms";
import { api } from "../api";
import { EXPERIENCE_LABELS, makeScanFilters, scanSearchFields, type ScanSearchFields } from "../scanSearch";
import type { ScanRun, ScanStatus, ScheduleConfig } from "../types";

interface Props {
  scanStatus: ScanStatus;
  search: ScanSearchFields;
  onSearchChange: (patch: Partial<ScanSearchFields>) => void;
  refreshKey: number;
  onScanStarted: () => void;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const CURRENCIES = ["AUD", "USD", "GBP", "EUR", "CAD", "NZD", "SGD", "INR"] as const;
const FIELD_CLASS = "block w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm";

export function ScansPage({ scanStatus, search, onSearchChange, refreshKey, onScanStarted }: Props) {
  const [runs, setRuns] = useState<ScanRun[]>([]);
  const [schedule, setSchedule] = useState<ScheduleConfig | null>(null);
  const [visibleRoles, setVisibleRoles] = useState(20);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  useEffect(() => setVisibleRoles(20), [expandedId]);

  const [savingSchedule, setSavingSchedule] = useState(false);
  const [savingFilters, setSavingFilters] = useState(false);
  const [starting, setStarting] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [r, cfg] = await Promise.all([api.listScans(30), api.getSettings()]);
    setRuns(r);
    setSchedule(cfg.schedule_config);
    if (r.length > 0 && expandedId === null) setExpandedId(r[0].id);
  };

  const refresh = () => {
    load().catch(() => setError("Could not load the scans."));
  };
  useEffect(refresh, [refreshKey, scanStatus.is_running]);

  const handleRun = async (fields = search) => {
    setError(null);
    setMsg(null);
    setStarting(true);
    try {
      await api.triggerScan({
        include_jobs: true,
        include_phd: false,
        filters: makeScanFilters(fields),
        save_filters: true,
      });
      setExpandedId(null);
      onScanStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start scan");
    } finally {
      setStarting(false);
    }
  };

  const includeUnclear = (filters: NonNullable<ScanRun["summary"]["filters"]>) => {
    const experience = filters.experience === "default" ? "any" : filters.experience;
    const fields = scanSearchFields({ ...filters, experience, include_unknown_experience: true });
    onSearchChange(fields);
    void handleRun(fields);
  };

  const handleSaveFilters = async () => {
    setError(null);
    setMsg(null);
    setSavingFilters(true);
    try {
      await api.updateScanFilters(makeScanFilters(search));
      setMsg("Scan filters saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save scan filters.");
    } finally {
      setSavingFilters(false);
    }
  };

  const handleSaveSchedule = async () => {
    if (!schedule) return;
    setSavingSchedule(true);
    setError(null);
    setMsg(null);
    try {
      await api.updateSchedule({ ...schedule, include_jobs: true, include_phd: false });
      setMsg("Automatic scan schedule saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the schedule.");
    } finally {
      setSavingSchedule(false);
    }
  };

  const handleClearSeen = async () => {
    if (!window.confirm("Clear the seen postings cache? The next scan can rediscover roles that match your filters.")) return;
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

      {/* Run Controls + Schedule */}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        {/* Manual Trigger */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4">
          <h2 className="text-sm font-semibold text-slate-900">Scan</h2>
          <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); void handleRun(); }}>
            <div className="space-y-1.5">
              <label htmlFor="scan-roles" className="block text-sm font-medium">Roles</label>
              <SearchTerms id="scan-roles" roles value={search.roles} onChange={(roles) => onSearchChange({ roles })} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="scan-experience" className="block text-sm font-medium">Experience</label>
                <select id="scan-experience" className={FIELD_CLASS} value={search.experience}
                  onChange={(event) => onSearchChange({ experience: event.target.value as ScanSearchFields["experience"] })}>
                  {Object.entries(EXPERIENCE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="scan-location" className="block text-sm font-medium">Locations</label>
                <SearchTerms id="scan-location" value={search.location} onChange={(location) => onSearchChange({ location })} />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="scan-min-pay" className="block text-sm font-medium">Minimum annual pay</label>
                <input id="scan-min-pay" className={FIELD_CLASS} type="number" min={1} max={100_000_000}
                  value={search.minPay} onChange={(event) => onSearchChange({ minPay: event.target.value })} />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="scan-currency" className="block text-sm font-medium">Compare pay in</label>
                <select id="scan-currency" className={FIELD_CLASS} value={search.currency} required={Boolean(search.minPay)}
                  onChange={(event) => onSearchChange({ currency: event.target.value as ScanSearchFields["currency"] })}>
                  <option value="">Select currency</option>
                  {CURRENCIES.map((currency) => <option key={currency}>{currency}</option>)}
                </select>
              </div>
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={search.relatedTitles}
                  onChange={(e) => onSearchChange({ relatedTitles: e.target.checked })} />
                Include related job titles
              </label>
              {search.experience !== "any" && (
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={search.unknownExperience}
                    onChange={(e) => onSearchChange({ unknownExperience: e.target.checked })} />
                  Include unclear experience requirements
                </label>
              )}
            </div>
            {search.minPay && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={search.includeUnknownPay}
                  onChange={(event) => onSearchChange({ includeUnknownPay: event.target.checked })} />
                Include jobs with unlisted or unclear pay
              </label>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button className="primary text-sm disabled:opacity-50" disabled={scanStatus.is_running || starting || savingFilters}>
                  {scanStatus.is_running || starting ? <Loader2 size={16} className="animate-spin" /> : <Play size={14} />}
                  Run Scan
                </button>
                <button type="button" onClick={handleSaveFilters} disabled={savingFilters || starting}
                  className="inline-flex items-center gap-2 rounded border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">
                  <Save size={14} aria-hidden="true" /> Save Filters
                </button>
              </div>
              <button
                type="button"
                onClick={handleClearSeen}
                className="inline-flex items-center gap-2 rounded border border-rose-200 px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50"
              >
                <Trash2 size={14} aria-hidden="true" /> Reset cache
              </button>
            </div>
          </form>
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
            <p className="text-xs text-slate-600">Uses your saved scan filters.</p>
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
            onClick={refresh}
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
              const filters = run.summary?.filters;
              const counts = run.summary?.counts;
              const applied = run.summary?.applied_matches ?? [];
              const errors = run.summary?.job_errors ?? [];
              const aiErrors = run.summary?.ai_errors ?? [];
              const selected = run.summary?.flagged_job_items ?? [];
              const searchDetails = filters ? [
                filters.roles.join(" or "),
                filters.experience !== "default" && filters.experience !== "any" && EXPERIENCE_LABELS[filters.experience],
                filters.location,
                filters.include_related_titles && "Related titles",
                filters.include_unknown_experience && filters.experience !== "any" && "Unclear experience included",
                filters.min_annual_pay && `${filters.currency} ${filters.min_annual_pay.toLocaleString()} minimum annual pay`,
              ].filter(Boolean).join(" · ") : "";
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
                    </div>
                    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600 tabular-nums">
                      {counts && <span>Checked <strong>{counts.postings.toLocaleString()}</strong></span>}
                      <span>Role &amp; location <strong>{run.total_scanned.toLocaleString()}</strong></span>
                      {applied.length > 0 && <span>In Applications <strong>{applied.length}</strong></span>}
                      <span className="text-blue-700">Selected <strong>{run.flagged_jobs.toLocaleString()}</strong></span>
                      {run.error_count > 0 && (
                        <span className="text-amber-700">Errors: <strong>{run.error_count}</strong></span>
                      )}
                    </div>
                  </button>
                  {isOpen && run.status !== "running" && (
                    <div className="border-t border-slate-100 bg-slate-50/60 px-6 py-4 space-y-3 text-xs">
                      {searchDetails && <p className="text-slate-700">{searchDetails}</p>}
                      {run.summary?.exchange_rate_date && (
                        <p>Pay converted using ECB rates from {run.summary.exchange_rate_date}.</p>
                      )}
                      {run.summary?.exchange_rate_date === null && (
                        <p>Exchange rates unavailable. Foreign salaries counted as unclear pay.</p>
                      )}
                      {counts && (
                        <div className="flex flex-wrap gap-x-5 gap-y-2 text-slate-600 tabular-nums">
                          <span>{run.summary.boards} boards checked</span>
                          <span>{counts.seen.toLocaleString()} already seen</span>
                          {!!counts.duplicates && <span>{counts.duplicates.toLocaleString()} duplicates</span>}
                          {!!counts.summary_only && <span>{counts.summary_only.toLocaleString()} checked without the full ad</span>}
                          {!!counts.avoided && <span>{counts.avoided.toLocaleString()} avoided</span>}
                          <span>{counts.experience.toLocaleString()} excluded by experience</span>
                          <span>{counts.pay.toLocaleString()} excluded by pay</span>
                          {counts.closed > 0 && <span>{counts.closed.toLocaleString()} closed</span>}
                          {!!run.summary.ai_assessed && <span>{run.summary.ai_assessed} assessed with AI</span>}
                        </div>
                      )}
                      {!!counts?.unclear && filters && !filters.include_unknown_experience && (
                        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded border border-slate-200 bg-white px-3 py-2 text-sm">
                          <span>
                            {counts.unclear === 1
                              ? "1 job was left out because its ad does not say how much experience it needs."
                              : `${counts.unclear.toLocaleString()} jobs were left out because their ads do not say how much experience they need.`}
                          </span>
                          <button type="button" className="link disabled:opacity-50" disabled={scanStatus.is_running || starting}
                            onClick={() => includeUnclear(filters)}>
                            <Play size={13} aria-hidden="true" /> Scan again and include them
                          </button>
                        </div>
                      )}
                      {!!run.summary?.sources?.length && (
                        <details>
                          <summary className="cursor-pointer font-semibold text-slate-700">
                            Additional sources ({run.summary.sources.length})
                          </summary>
                          {run.summary.sources.map((source, index) => (
                            <div key={index} className="flex justify-between border-b border-slate-200 py-2">
                              <span>{source.name}</span>
                              <span>{source.count === null ? "Unavailable" : source.count.toLocaleString() + " postings"}</span>
                            </div>
                          ))}
                          {!!run.summary.discovered?.length && <p className="pt-2">New employer boards · {run.summary.discovered.join(", ")}</p>}
                        </details>
                      )}
                      {applied.length > 0 && (
                        <details>
                          <summary className="cursor-pointer font-semibold text-slate-700">
                            Already in Applications ({applied.length})
                          </summary>
                          {applied.map((job, index) => (
                            <div key={index} className="flex flex-wrap items-center justify-between gap-2 py-2">
                              <span>{job.company} · {job.role} · {job.location}</span>
                              <span className="inline-flex items-center gap-2 text-slate-600">
                                {job.basis === "posting" ? "Same posting" : "Same employer, title and city"}
                                {/^https?:\/\//i.test(job.link) && (
                                  <a href={job.link} target="_blank" rel="noreferrer" className="text-blue-700">Source</a>
                                )}
                              </span>
                            </div>
                          ))}
                        </details>
                      )}
                      {errors.length > 0 && (
                        <details className="text-amber-800">
                          <summary className="cursor-pointer font-semibold">Source errors ({errors.length})</summary>
                          {errors.map((e, index) => (
                            <p key={index} className="mt-2 break-words">{e.company} · {e.error}</p>
                          ))}
                        </details>
                      )}
                      {aiErrors.length > 0 && (
                        <details className="text-amber-800">
                          <summary className="cursor-pointer font-semibold">AI errors ({aiErrors.length})</summary>
                          {aiErrors.map((message, index) => (
                            <p key={index} className="mt-2 break-words">{message}</p>
                          ))}
                        </details>
                      )}
                      {!counts && run.status === "completed" && run.total_scanned > 0 && run.new_seen === 0 && run.flagged_jobs === 0 && (
                        <p className="text-slate-600">Every match was already in the seen postings cache or saved as a job.</p>
                      )}
                      {selected.length > 0 && (
                        <div>
                          <div className="font-semibold text-slate-700 mb-1.5">Selected roles</div>
                          <div className="space-y-1">
                            {selected.slice(0, visibleRoles).map((f, idx) => (
                              <div key={idx} className="flex items-center justify-between gap-2 rounded-lg bg-white px-3 py-1.5 border border-slate-200/70">
                                <div className="flex items-center gap-2 min-w-0">
                                  <span className="font-semibold text-slate-900">{f.company}:</span>
                                  <span className="truncate text-slate-700">{f.role}</span>
                                  <span className="text-slate-400">({f.location})</span>
                                </div>
                                {f.source === "Adzuna" && <AdzunaLink link={f.link} />}
                                {/^https?:\/\//i.test(f.link) && (
                                  <a href={f.link} target="_blank" rel="noreferrer" className="text-blue-600 shrink-0">
                                    <ExternalLink className="h-3.5 w-3.5" />
                                  </a>
                                )}
                              </div>
                            ))}
                            {selected.length > visibleRoles ? (
                              <button className="link" onClick={() => setVisibleRoles((n) => n + 20)}>Show more roles</button>
                            ) : run.flagged_jobs > selected.length && (
                              <p>These are the first {selected.length} of {run.flagged_jobs.toLocaleString()} roles. New Finds and Job Listings have the rest.</p>
                            )}
                          </div>
                        </div>
                      )}
                      {run.log_text && (!counts || run.status === "failed" || run.summary?.dry_run) && (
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
