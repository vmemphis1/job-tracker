import React, { useEffect, useMemo, useState } from "react";
import { Loader2, Plus, Search } from "lucide-react";
import { api } from "../api";
import type { Job } from "../types";
import { JobCard } from "../components/JobCard";

interface Props {
  initialRegion?: string;
  regions: string[];
  refreshKey: number;
  onSelectJob: (job: Job) => void;
  onOpenAdd: () => void;
  onMutated: () => void;
  onNotify?: (msg: string) => void;
}

export function ListingsPage({
  initialRegion,
  regions,
  refreshKey,
  onSelectJob,
  onOpenAdd,
  onMutated,
  onNotify,
}: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [regionTab, setRegionTab] = useState<string>(initialRegion || "ALL");
  const [q, setQ] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [sort, setSort] = useState("priority");
  const [showSkipped, setShowSkipped] = useState(false);

  useEffect(() => {
    if (initialRegion) setRegionTab(initialRegion);
  }, [initialRegion]);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.listJobs({ view: "listings", sort });
      setJobs(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [sort, refreshKey]);

  const skippedCount = useMemo(
    () => jobs.filter((j) => j.status === "Skipped" || j.status === "Not for me").length,
    [jobs]
  );

  const visibleJobs = useMemo(
    () =>
      jobs.filter(
        (j) => showSkipped || (j.status !== "Skipped" && j.status !== "Not for me")
      ),
    [jobs, showSkipped]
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
      if (priorityFilter && j.priority !== priorityFilter) return false;
      if (query) {
        const hay = `${j.company} ${j.role} ${j.location} ${j.level}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [visibleJobs, regionTab, priorityFilter, q]);

  const handleApplied = async (job: Job) => {
    setJobs((prev) => prev.filter((x) => x.id !== job.id));
    await api.updateJob(job.id, { status: "Applied" });
    onMutated();
    onNotify?.("Moved to Applications");
  };

  const handleSkip = async (job: Job) => {
    setJobs((prev) =>
      prev.map((x) => (x.id === job.id ? { ...x, status: "Skipped" } : x))
    );
    await api.updateJob(job.id, { status: "Skipped" });
    onMutated();
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Job Listings</h1>
        <button
          onClick={onOpenAdd}
          className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Add Role
        </button>
      </div>

      {/* Region Tabs */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        <button
          onClick={() => setRegionTab("ALL")}
          className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold whitespace-nowrap transition ${
            regionTab === "ALL"
              ? "bg-slate-900 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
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
                  : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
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

      {/* Minimal Filter Bar */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3 shadow-2xs">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company, role, location..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-1.5 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none"
          />
        </div>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All priorities</option>
          <option value="A">Priority A</option>
          <option value="B">Priority B</option>
          <option value="C">Priority C</option>
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="priority">Sort: Priority</option>
          <option value="closes">Sort: Closing Soon</option>
          <option value="posted">Sort: Recently Posted</option>
          <option value="company">Sort: Company A–Z</option>
        </select>
        {skippedCount > 0 && (
          <label className="inline-flex cursor-pointer select-none items-center gap-1.5 px-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={showSkipped}
              onChange={(e) => setShowSkipped(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show skipped ({skippedCount})
          </label>
        )}
      </div>

      {/* Listings */}
      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          No open job listings.
        </div>
      ) : (
        <div className="space-y-2.5">
          {filtered.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              onSelect={onSelectJob}
              onApplied={handleApplied}
              onSkip={handleSkip}
            />
          ))}
        </div>
      )}
    </div>
  );
}
