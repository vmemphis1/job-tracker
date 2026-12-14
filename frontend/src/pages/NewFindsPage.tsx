import React, { useEffect, useMemo, useState } from "react";
import { Loader2, Play, Plus, Search } from "lucide-react";
import { api } from "../api";
import type { Job, ScanStatus } from "../types";
import { JobCard } from "../components/JobCard";

interface Props {
  regions: string[];
  scanStatus: ScanStatus;
  refreshKey: number;
  onTriggerScan: () => void;
  onOpenAdd: () => void;
  onSelectJob: (job: Job) => void;
  onMutated: () => void;
  onNotify?: (msg: string) => void;
}

export function NewFindsPage({
  regions,
  scanStatus,
  refreshKey,
  onTriggerScan,
  onOpenAdd,
  onSelectJob,
  onMutated,
  onNotify,
}: Props) {
  const [items, setItems] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [regionFilter, setRegionFilter] = useState("");
  const [showActed, setShowActed] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.listJobs({ view: "new_finds", sort: "found" });
      setItems(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const distinctRegions = useMemo(
    () => Array.from(new Set([...regions, ...items.map((i) => i.region).filter(Boolean)])),
    [regions, items]
  );

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((item) => {
      if (!showActed && item.status !== "Not started") return false;
      if (priorityFilter && item.priority !== priorityFilter) return false;
      if (regionFilter && item.region !== regionFilter) return false;
      if (query) {
        const hay = `${item.company} ${item.role} ${item.location} ${item.level}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [items, showActed, priorityFilter, regionFilter, q]);

  const unreviewedCount = items.filter((i) => i.status === "Not started").length;
  const skippedCount = items.length - unreviewedCount;

  const handleApplied = async (job: Job) => {
    setItems((prev) => prev.filter((x) => x.id !== job.id));
    await api.promoteJob(job.id, {
      region: job.region || regions[0] || "",
      status: "Applied",
    });
    onMutated();
    onNotify?.("Moved to Applications");
  };

  const handleSkip = async (job: Job) => {
    setItems((prev) => prev.map((x) => (x.id === job.id ? { ...x, status: "Skipped" } : x)));
    await api.updateJob(job.id, { status: "Skipped" });
    onMutated();
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">New Finds</h1>
          {unreviewedCount > 0 && (
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700 tabular-nums">
              {unreviewedCount}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={onOpenAdd}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-2xs hover:bg-slate-50"
          >
            <Plus className="h-4 w-4" /> Add Role
          </button>
          <button
            onClick={onTriggerScan}
            disabled={scanStatus.is_running}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700 disabled:opacity-60"
          >
            {scanStatus.is_running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
            {scanStatus.is_running ? scanStatus.message : "Run Live Scan"}
          </button>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3 shadow-2xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company, role, location..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-1.5 pl-9 pr-3 text-sm focus:border-blue-500 focus:bg-white focus:outline-none"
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
          value={regionFilter}
          onChange={(e) => setRegionFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All regions</option>
          {distinctRegions.map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
        {skippedCount > 0 && (
          <label className="inline-flex items-center gap-1.5 px-2 text-xs text-slate-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showActed}
              onChange={(e) => setShowActed(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show skipped ({skippedCount})
          </label>
        )}
      </div>

      {/* Triage List */}
      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          No new finds today.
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
