import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowRightCircle,
  ExternalLink,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { WATCHLIST_STATUSES, type Priority, type WatchlistItem } from "../types";
import { InlineStatusSelect, PriorityBadge } from "../components/Badge";

interface Props {
  regions: string[];
  refreshKey: number;
  onMutated: () => void;
}

export function WatchlistPage({ regions, refreshKey, onMutated }: Props) {
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [editing, setEditing] = useState<Partial<WatchlistItem> | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      setItems(await api.listWatchlist());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const rejectedCount = useMemo(
    () => items.filter((w) => w.status === "Rejected").length,
    [items]
  );

  const [showRejected, setShowRejected] = useState(false);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((w) => {
      if (!showRejected && statusFilter !== "Rejected" && w.status === "Rejected") return false;
      if (statusFilter && w.status !== statusFilter) return false;
      if (query) {
        const hay = `${w.company} ${w.program} ${w.location} ${w.expected_open}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [items, q, statusFilter, showRejected]);

  const handleStatusChange = async (item: WatchlistItem, status: string) => {
    setItems((prev) => prev.map((x) => (x.id === item.id ? { ...x, status } : x)));
    await api.updateWatchlist(item.id, { status });
    onMutated();
  };

  const handlePromote = async (item: WatchlistItem) => {
    const region = regions[0] || item.location || "";
    await api.promoteWatchlist(item.id, { region, level: "Graduate", status: "Not started" });
    await load();
    onMutated();
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing?.company || !editing?.program) return;
    setSaving(true);
    try {
      if (editing.id) {
        await api.updateWatchlist(editing.id, editing);
      } else {
        await api.createWatchlist(editing);
      }
      setEditing(null);
      await load();
      onMutated();
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm("Remove this watchlist program?")) return;
    await api.deleteWatchlist(id);
    setItems((prev) => prev.filter((x) => x.id !== id));
    onMutated();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Watchlist</h1>
        <button
          onClick={() =>
            setEditing({
              priority: "A",
              company: "",
              program: "",
              location: "",
              track: "SWE",
              expected_open: "",
              why_watch: "",
              eligibility_notes: "",
              link: "",
              status: "Watching",
              notes: "",
            })
          }
          className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Add Program
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3 shadow-2xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search employer, program, expected opening..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-1.5 pl-9 pr-3 text-sm focus:border-blue-500 focus:bg-white focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All statuses</option>
          {WATCHLIST_STATUSES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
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

      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          No watchlist programs found.
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="w-12 px-4 py-3">Pri</th>
                  <th className="px-3 py-3">Employer & Program</th>
                  <th className="px-3 py-3">Expected to Open</th>
                  <th className="px-3 py-3">Location</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((item) => (
                  <tr
                    key={item.id}
                    onClick={() => setEditing(item)}
                    className="cursor-pointer transition hover:bg-blue-50/30"
                  >
                    <td className="px-4 py-3">
                      <PriorityBadge priority={item.priority} />
                    </td>
                    <td className="max-w-md px-3 py-3">
                      <div className="font-semibold text-slate-900">{item.company}</div>
                      <div className="text-sm text-slate-700">{item.program}</div>
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <span className="rounded-md bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-800">
                        {item.expected_open || "TBD"}
                      </span>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-700">
                      {item.location || "—"}
                    </td>
                    <td className="px-3 py-3 whitespace-nowrap">
                      <InlineStatusSelect
                        value={item.status}
                        options={WATCHLIST_STATUSES}
                        onChange={(next) => handleStatusChange(item, next)}
                      />
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handlePromote(item)}
                          title="Program opened — add to Job Listings"
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                        >
                          <ArrowRightCircle className="h-3.5 w-3.5" /> To Listings
                        </button>
                        {item.link && (
                          <a
                            href={item.link}
                            target="_blank"
                            rel="noreferrer"
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <ExternalLink className="h-4 w-4" />
                          </a>
                        )}
                        <button
                          onClick={() => handleDelete(item.id)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Edit / Create Modal */}
      {editing && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[1px]"
          onClick={() => setEditing(null)}
        >
          <form
            onSubmit={handleSave}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
          >
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <h3 className="text-base font-semibold text-slate-900">
                {editing.id ? "Edit Watchlist Program" : "Add Watchlist Program"}
              </h3>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 p-6 sm:grid-cols-2 max-h-[75vh] overflow-y-auto">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Employer *</label>
                <input
                  required
                  value={editing.company || ""}
                  onChange={(e) => setEditing({ ...editing, company: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Program / Role *</label>
                <input
                  required
                  value={editing.program || ""}
                  onChange={(e) => setEditing({ ...editing, program: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Expected to open</label>
                <input
                  value={editing.expected_open || ""}
                  onChange={(e) => setEditing({ ...editing, expected_open: e.target.value })}
                  placeholder="e.g. Early 2027, ~1 Mar 2027"
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Location</label>
                <input
                  value={editing.location || ""}
                  onChange={(e) => setEditing({ ...editing, location: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Priority</label>
                <select
                  value={editing.priority || "B"}
                  onChange={(e) => setEditing({ ...editing, priority: e.target.value as Priority })}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm"
                >
                  <option value="A">A — High</option>
                  <option value="B">B — Medium</option>
                  <option value="C">C — Low</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Status</label>
                <select
                  value={editing.status || "Watching"}
                  onChange={(e) => setEditing({ ...editing, status: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm"
                >
                  {WATCHLIST_STATUSES.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Track</label>
                <input
                  value={editing.track || ""}
                  onChange={(e) => setEditing({ ...editing, track: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Program URL</label>
                <input
                  value={editing.link || ""}
                  onChange={(e) => setEditing({ ...editing, link: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">Why watch it</label>
                <textarea
                  rows={2}
                  value={editing.why_watch || ""}
                  onChange={(e) => setEditing({ ...editing, why_watch: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">Eligibility / requirements</label>
                <textarea
                  rows={2}
                  value={editing.eligibility_notes || ""}
                  onChange={(e) => setEditing({ ...editing, eligibility_notes: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">Personal notes</label>
                <textarea
                  rows={2}
                  value={editing.notes || ""}
                  onChange={(e) => setEditing({ ...editing, notes: e.target.value })}
                  className="w-full rounded-lg border border-amber-200 bg-amber-50/40 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 border-t border-slate-200 bg-slate-50 px-6 py-3.5">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-lg border border-slate-200 bg-white px-4 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Program"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
