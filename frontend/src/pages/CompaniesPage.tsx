import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Building2, CheckCircle2, ExternalLink, Pause, Play, RefreshCw, Search, Trash2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { AddCompany } from "../components/AddCompany";
import { Button, Chip, EmptyState, IconButton, Spinner, cx, inputClass } from "../components/ui";
import { ATS_LABELS, formatDateTime, plural, timeAgo } from "../lib/format";
import type { Company, SyncRun } from "../types";

export function CompaniesPage() {
  const { summary, dataVersion, refreshSummary, showCompanyJobs, syncNow, notify, navigate } = useApp();
  const [companies, setCompanies] = useState<Company[] | null>(null);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [filter, setFilter] = useState("");
  const [showRuns, setShowRuns] = useState(false);
  const syncing = summary?.sync.running ?? false;

  const load = useCallback(() => {
    api.companies().then(setCompanies);
    api.syncRuns(10).then(setRuns);
  }, []);
  useEffect(() => {
    load();
  }, [load, dataVersion, syncing]);

  const shown = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return (companies || []).filter((c) => !f || c.name.toLowerCase().includes(f) || c.token.toLowerCase().includes(f));
  }, [companies, filter]);

  const update = async (c: Company, data: { name?: string; enabled?: boolean }) => {
    const updated = await api.updateCompany(c.id, data);
    setCompanies((prev) => prev?.map((x) => (x.id === c.id ? updated : x)) ?? null);
    refreshSummary();
  };

  const remove = async (c: Company) => {
    if (!window.confirm(`Stop following ${c.name}? Their jobs disappear from search. Anything you've tracked stays in your tracker.`)) return;
    await api.unfollow(c.id);
    setCompanies((prev) => prev?.filter((x) => x.id !== c.id) ?? null);
    refreshSummary();
    notify(`Unfollowed ${c.name}`);
  };

  const lastRun = summary?.sync.last_run;
  const errors = (companies || []).filter((c) => c.last_error);

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl px-6 py-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">Companies</h1>
            <p className="mt-1 text-sm text-slate-500">
              The companies whose job boards you follow. New jobs are fetched automatically
              {summary ? ` · ${plural(summary.open_jobs, "open job")}` : ""}.
            </p>
          </div>
          {companies && companies.length > 0 && (
            <Button onClick={syncNow} loading={syncing} icon={<RefreshCw className="h-4 w-4" />}>
              {syncing ? (summary?.sync.total ? `Checking ${summary.sync.done}/${summary.sync.total}` : "Checking…") : "Check for new jobs"}
            </Button>
          )}
        </div>

        <section className="mt-6 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Follow a company</h2>
          <AddCompany onFollowed={() => load()} />
        </section>

        {companies === null ? (
          <div className="flex justify-center py-12">
            <Spinner />
          </div>
        ) : companies.length === 0 ? (
          <EmptyState icon={<Building2 className="h-5 w-5" />} title="You're not following any companies yet">
            Add one above to start searching their jobs.
          </EmptyState>
        ) : (
          <section className="mt-6">
            <div className="mb-2 flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-slate-900">
                Following {companies.filter((c) => c.enabled).length}
                {companies.some((c) => !c.enabled) && <span className="font-normal text-slate-500"> · {companies.filter((c) => !c.enabled).length} paused</span>}
              </h2>
              {companies.length > 8 && (
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter" className={cx(inputClass, "h-8 w-48 py-1 pl-8")} />
                </div>
              )}
            </div>
            <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200">
              {shown.map((c) => (
                <CompanyRow key={c.id} company={c} onUpdate={update} onRemove={remove} onShowJobs={() => showCompanyJobs(c.id)} />
              ))}
            </ul>
          </section>
        )}

        {(runs.length > 0 || errors.length > 0) && (
          <section className="mt-8">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Sync history</h2>
              <button onClick={() => setShowRuns((s) => !s)} className="text-sm text-slate-500 hover:text-slate-900">
                {showRuns ? "Hide" : "Show"}
              </button>
            </div>
            {lastRun && (
              <p className="mt-1 text-sm text-slate-500">
                Last checked {timeAgo(lastRun.finished_at)}: {plural(lastRun.postings, "job")} across {plural(lastRun.companies, "company", "companies")},{" "}
                {plural(lastRun.new_postings, "new one")}.{" "}
                <button onClick={() => navigate("settings")} className="text-indigo-600 hover:underline">
                  Change how often
                </button>
              </p>
            )}
            {showRuns && (
              <ul className="mt-3 divide-y divide-slate-100 rounded-xl bg-white text-sm ring-1 ring-slate-200">
                {runs.map((r) => (
                  <li key={r.id} className="px-4 py-2.5">
                    <div className="flex items-center justify-between gap-3">
                      <span className="flex items-center gap-2">
                        {r.status === "completed" ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                        ) : r.status === "running" ? (
                          <Spinner className="h-4 w-4" />
                        ) : (
                          <AlertTriangle className="h-4 w-4 text-amber-500" />
                        )}
                        <span className="text-slate-700">{formatDateTime(r.started_at)}</span>
                        <span className="text-xs text-slate-400">{r.trigger === "scheduled" ? "automatic" : r.trigger === "company" ? "new company" : "manual"}</span>
                      </span>
                      <span className="text-xs text-slate-500">
                        {plural(r.companies, "board")} · {r.new_postings} new · {r.closed_postings} closed
                      </span>
                    </div>
                    {r.errors.length > 0 && (
                      <ul className="mt-1 space-y-0.5 pl-6 text-xs text-amber-700">
                        {r.errors.map((e, i) => (
                          <li key={i}>
                            {e.company}: {e.error}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
    </div>
  );
}

function CompanyRow({
  company: c,
  onUpdate,
  onRemove,
  onShowJobs,
}: {
  company: Company;
  onUpdate: (c: Company, data: { name?: string; enabled?: boolean }) => void;
  onRemove: (c: Company) => void;
  onShowJobs: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(c.name);
  const commit = () => {
    setEditing(false);
    if (name.trim() && name.trim() !== c.name) onUpdate(c, { name: name.trim() });
    else setName(c.name);
  };
  return (
    <li className={cx("flex items-center gap-4 px-4 py-3", !c.enabled && "bg-slate-50/70")}>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          {editing ? (
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              onBlur={commit}
              onKeyDown={(e) => {
                if (e.key === "Enter") commit();
                if (e.key === "Escape") {
                  setName(c.name);
                  setEditing(false);
                }
              }}
              className={cx(inputClass, "h-7 w-56 py-0.5")}
            />
          ) : (
            <button onClick={() => setEditing(true)} className={cx("font-medium hover:underline", c.enabled ? "text-slate-900" : "text-slate-500")} title="Rename">
              {c.name}
            </button>
          )}
          <a href={c.board_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-700">
            {ATS_LABELS[c.ats]} <ExternalLink className="h-3 w-3" />
          </a>
          {!c.enabled && <Chip>Paused</Chip>}
        </div>
        <div className="mt-0.5 text-xs">
          {c.last_error ? (
            <span className="text-amber-700">{c.last_error}</span>
          ) : c.last_synced_at ? (
            <span className="text-slate-400">Checked {timeAgo(c.last_synced_at)}</span>
          ) : (
            <span className="text-slate-400">Waiting for first check…</span>
          )}
        </div>
      </div>
      <button
        onClick={onShowJobs}
        disabled={!c.enabled || c.open_jobs === 0}
        className="whitespace-nowrap rounded-md px-2 py-1 text-sm font-medium text-indigo-600 hover:bg-indigo-50 disabled:text-slate-400 disabled:hover:bg-transparent"
      >
        {plural(c.open_jobs, "job")}
      </button>
      <div className="flex items-center">
        <IconButton label={c.enabled ? "Pause (hide their jobs and stop checking)" : "Resume"} onClick={() => onUpdate(c, { enabled: !c.enabled })}>
          {c.enabled ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </IconButton>
        <IconButton label="Unfollow" onClick={() => onRemove(c)} className="hover:bg-rose-50 hover:text-rose-600">
          <Trash2 className="h-4 w-4" />
        </IconButton>
      </div>
    </li>
  );
}
