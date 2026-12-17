import React, { useEffect, useMemo, useState } from "react";
import {
  Archive,
  Columns3,
  ExternalLink,
  List,
  Loader2,
  MapPin,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import {
  ACTIVE_APPLICATION_STATUSES,
  APPLICATION_STATUSES,
  type Job,
} from "../types";
import {
  DeadlineBadge,
  InlineStatusSelect,
  PriorityBadge,
  formatShortDate,
} from "../components/Badge";

interface Props {
  initialRegion?: string;
  regions: string[];
  refreshKey: number;
  onSelectJob: (job: Job) => void;
  onOpenAdd: () => void;
  onMutated: () => void;
}

const ACTIVE_KANBAN_COLUMNS = [
  { key: "In progress", label: "In Progress", match: ["Shortlisted", "In progress"], dot: "bg-violet-500" },
  { key: "Applied", label: "Applied & OA", match: ["Applied", "Online assessment"], dot: "bg-blue-500" },
  { key: "Interviewing", label: "Interviewing", dot: "bg-amber-500" },
  { key: "Offer", label: "Offer", dot: "bg-emerald-500" },
];

const REJECTED_COLUMN = {
  key: "Rejected",
  label: "Rejected",
  match: ["Rejected"],
  dot: "bg-rose-400",
};

export function JobsPage({ initialRegion, regions, refreshKey, onSelectJob, onOpenAdd, onMutated }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<"table" | "board">("table");

  const [regionTab, setRegionTab] = useState<string>(initialRegion || "ALL");
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [sort, setSort] = useState("priority");
  const [showRejected, setShowRejected] = useState(false);

  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  useEffect(() => {
    if (initialRegion) setRegionTab(initialRegion);
  }, [initialRegion]);

  const loadJobs = async () => {
    setLoading(true);
    try {
      const data = await api.listJobs({ view: "applications", sort });
      setJobs(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
  }, [sort, refreshKey]);

  const rejectedCount = useMemo(
    () => jobs.filter((j) => j.status === "Rejected").length,
    [jobs]
  );

  const visibleJobs = useMemo(
    () =>
      jobs.filter(
        (j) => showRejected || statusFilter === "Rejected" || j.status !== "Rejected"
      ),
    [jobs, showRejected, statusFilter]
  );

  const allRegions = useMemo(() => {
    const set = new Set<string>(regions);
    for (const j of visibleJobs) {
      if (j.region) set.add(j.region);
    }
    return Array.from(set);
  }, [regions, visibleJobs]);

  const regionCounts = useMemo(() => {
    const map: Record<string, number> = { ALL: visibleJobs.length };
    for (const j of visibleJobs) {
      const r = j.region || "Other";
      map[r] = (map[r] || 0) + 1;
    }
    return map;
  }, [visibleJobs]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return visibleJobs.filter((j) => {
      if (regionTab !== "ALL" && j.region !== regionTab) return false;
      if (statusFilter && j.status !== statusFilter) return false;
      if (priorityFilter && j.priority !== priorityFilter) return false;
      if (query) {
        const hay = `${j.company} ${j.role} ${j.location} ${j.level}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [visibleJobs, regionTab, statusFilter, priorityFilter, q]);

  const handleInlineStatus = async (job: Job, nextStatus: string) => {
    setJobs((prev) => prev.map((x) => (x.id === job.id ? { ...x, status: nextStatus } : x)));
    await api.updateJob(job.id, { status: nextStatus });
    onMutated();
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBulk = async (action: "set_status" | "archive" | "delete", status?: string) => {
    if (selectedIds.length === 0) return;
    if (action === "delete" && !window.confirm(`Delete ${selectedIds.length} selected role(s)?`)) return;
    await api.bulkJobs({ ids: selectedIds, action, status });
    setSelectedIds([]);
    await loadJobs();
    onMutated();
  };

  const statusOptions = rejectedCount > 0 ? APPLICATION_STATUSES : ACTIVE_APPLICATION_STATUSES;
  const kanbanColumns = showRejected ? [...ACTIVE_KANBAN_COLUMNS, REJECTED_COLUMN] : ACTIVE_KANBAN_COLUMNS;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Applications</h1>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 bg-white p-0.5 shadow-2xs">
            <button
              onClick={() => setView("table")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                view === "table" ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <List className="h-3.5 w-3.5" /> Table
            </button>
            <button
              onClick={() => setView("board")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                view === "board" ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Columns3 className="h-3.5 w-3.5" /> Pipeline
            </button>
          </div>
          <button
            onClick={onOpenAdd}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> Add Role
          </button>
        </div>
      </div>

      {/* Region Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        <button
          onClick={() => setRegionTab("ALL")}
          className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold whitespace-nowrap transition ${
            regionTab === "ALL"
              ? "bg-slate-900 text-white shadow-xs"
              : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
          }`}
        >
          All
          <span
            className={`rounded-md px-1.5 py-0.5 text-[11px] tabular-nums ${
              regionTab === "ALL" ? "bg-white/15 text-white" : "bg-slate-100 text-slate-600"
            }`}
          >
            {regionCounts.ALL || 0}
          </span>
        </button>
        {allRegions.map((reg) => {
          const count = regionCounts[reg] || 0;
          const active = regionTab === reg;
          return (
            <button
              key={reg}
              onClick={() => setRegionTab(reg)}
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-medium whitespace-nowrap transition ${
                active
                  ? "bg-slate-900 text-white shadow-xs"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              {reg}
              <span
                className={`rounded-md px-1.5 py-0.5 text-[11px] tabular-nums ${
                  active ? "bg-white/15 text-white" : "bg-slate-100 text-slate-600"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Filters bar */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3 shadow-2xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company, role, location..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-1.5 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="">All statuses</option>
          {statusOptions.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="">All priorities</option>
          <option value="A">Priority A</option>
          <option value="B">Priority B</option>
          <option value="C">Priority C</option>
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="priority">Sort: Priority</option>
          <option value="closes">Sort: Closing Soon</option>
          <option value="posted">Sort: Recently Posted</option>
          <option value="updated">Sort: Recently Updated</option>
          <option value="company">Sort: Company A–Z</option>
        </select>
        {rejectedCount > 0 && (
          <label className="inline-flex items-center gap-1.5 px-2 text-xs text-slate-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showRejected}
              onChange={(e) => setShowRejected(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show rejected ({rejectedCount})
          </label>
        )}
      </div>

      {/* Bulk actions bar */}
      {selectedIds.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs">
          <span className="font-semibold text-blue-900">{selectedIds.length} selected</span>
          <div className="flex flex-wrap items-center gap-2">
            <select
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) handleBulk("set_status", e.target.value);
                e.target.value = "";
              }}
              className="rounded-lg border border-blue-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
            >
              <option value="" disabled>Set status...</option>
              {APPLICATION_STATUSES.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <button
              onClick={() => handleBulk("archive")}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
            >
              <Archive className="h-3.5 w-3.5" /> Archive
            </button>
            <button
              onClick={() => handleBulk("delete")}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-white px-2.5 py-1 font-medium text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </button>
            <button onClick={() => setSelectedIds([])} className="text-blue-700 underline ml-1">
              Clear
            </button>
          </div>
        </div>
      )}

      {/* Main Content */}
      {loading ? (
        <div className="flex h-56 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          No applications match your filters.
        </div>
      ) : view === "table" ? (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="w-9 px-3 py-3">
                    <input
                      type="checkbox"
                      checked={selectedIds.length === filtered.length && filtered.length > 0}
                      onChange={(e) => setSelectedIds(e.target.checked ? filtered.map((j) => j.id) : [])}
                      className="rounded border-slate-300"
                    />
                  </th>
                  <th className="px-3 py-3">Company & Role</th>
                  <th className="px-3 py-3">Location</th>
                  <th className="px-3 py-3">Level</th>
                  <th className="px-3 py-3">Posted</th>
                  <th className="px-3 py-3">Closes</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="w-12 px-3 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((job) => (
                  <tr
                    key={job.id}
                    onClick={() => onSelectJob(job)}
                    className="group cursor-pointer transition hover:bg-blue-50/35"
                  >
                    <td className="px-3 py-3" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(job.id)}
                        onChange={() => toggleSelect(job.id)}
                        className="rounded border-slate-300"
                      />
                    </td>
                    <td className="max-w-md px-3 py-3">
                      <div className="flex items-center gap-2">
                        <PriorityBadge priority={job.priority} />
                        <span className="font-semibold text-slate-900 group-hover:text-blue-700">
                          {job.company}
                        </span>
                      </div>
                      <div className="mt-0.5 text-sm text-slate-700">{job.role}</div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-700">
                      {job.location || job.region || "—"}
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {job.level ? (
                        <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-slate-700">
                          {job.level}
                        </span>
                      ) : (
                        <span className="text-slate-300">—</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-500 whitespace-nowrap tabular-nums">
                      {job.posted_date ? formatShortDate(job.posted_date) : "—"}
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <DeadlineBadge date={job.closes_date} />
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <InlineStatusSelect
                        value={job.status}
                        options={APPLICATION_STATUSES}
                        onChange={(next) => handleInlineStatus(job, next)}
                      />
                    </td>
                    <td className="px-3 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                      {job.link && (
                        <a
                          href={job.link}
                          target="_blank"
                          rel="noreferrer"
                          title="Open original posting"
                          className="inline-flex rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                        >
                          <ExternalLink className="h-4 w-4" />
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        /* Kanban Pipeline Board */
        <div className="flex gap-3.5 overflow-x-auto pb-4">
          {kanbanColumns.map((col) => {
            const matchSet = col.match || [col.key];
            const items = filtered.filter((j) => matchSet.includes(j.status));
            return (
              <div
                key={col.key}
                className="flex w-72 shrink-0 flex-col rounded-2xl border border-slate-200 bg-slate-100/70 p-3"
              >
                <div className="mb-3 flex items-center justify-between px-1">
                  <div className="flex items-center gap-2">
                    <span className={`h-2 w-2 rounded-full ${col.dot}`} />
                    <h3 className="text-xs font-semibold text-slate-700">{col.label}</h3>
                  </div>
                  <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-600 tabular-nums shadow-2xs">
                    {items.length}
                  </span>
                </div>
                <div className="space-y-2.5 overflow-y-auto max-h-[68vh] pr-0.5">
                  {items.map((job) => (
                    <div
                      key={job.id}
                      onClick={() => onSelectJob(job)}
                      className="cursor-pointer rounded-xl border border-slate-200 bg-white p-3.5 shadow-2xs transition hover:border-blue-300 hover:shadow-sm"
                    >
                      <div className="flex items-center gap-1.5 min-w-0">
                        <PriorityBadge priority={job.priority} />
                        <span className="truncate text-xs font-semibold text-slate-900">{job.company}</span>
                      </div>
                      <p className="mt-1.5 text-sm font-medium text-slate-800 leading-snug">{job.role}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] text-slate-500">
                        {(job.location || job.region) && (
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3 w-3 text-slate-400" />
                            {job.location || job.region}
                          </span>
                        )}
                        {job.level && (
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">{job.level}</span>
                        )}
                        {job.posted_date && (
                          <span className="tabular-nums">Posted {formatShortDate(job.posted_date)}</span>
                        )}
                      </div>
                      {job.closes_date && (
                        <div className="mt-2">
                          <DeadlineBadge date={job.closes_date} prefix="Closes" />
                        </div>
                      )}
                      <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2">
                        <InlineStatusSelect
                          value={job.status}
                          options={APPLICATION_STATUSES}
                          onChange={(next) => handleInlineStatus(job, next)}
                        />
                        {job.link && (
                          <a
                            href={job.link}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="text-slate-400 hover:text-blue-600"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                  {items.length === 0 && (
                    <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400">
                      Empty
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
