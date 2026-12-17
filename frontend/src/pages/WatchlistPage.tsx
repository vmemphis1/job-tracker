import React, { useEffect, useState } from "react";
import {
  ExternalLink,
  Loader2,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { OpeningDate, OpeningStatus } from "../components/OpeningDate";
import { WATCHLIST_STATUSES, type Priority, type WatchlistItem } from "../types";

interface Props {
  refreshKey: number;
  onMutated: () => void;
}

export function WatchlistPage({ refreshKey, onMutated }: Props) {
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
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
              track: "",
              link: "",
              status: "Watching",
            })
          }
          className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
        >
          <Plus className="h-4 w-4" /> Add Program
        </button>
      </div>

      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          No watchlist programs found.
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="px-3 py-3">Employer & Program</th>
                  <th className="px-3 py-3">Expected</th>
                  <th className="px-3 py-3">Open</th>
                  <th className="px-3 py-3">Location</th>
                  <th scope="col" className="px-4 py-3"><span className="sr-only">Delete</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => (
                  <tr
                    key={item.id}
                    onClick={() => setEditing(item)}
                    className="cursor-pointer transition hover:bg-blue-50/30"
                  >
                    <td className="max-w-md px-3 py-3">
                      <div className="font-semibold text-slate-900">{item.company}</div>
                      <div className="flex items-center gap-2 text-sm text-slate-700">
                        {item.program}
                        {item.link && (
                          <a
                            href={item.link}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(event) => event.stopPropagation()}
                            aria-label={"Open posting for " + item.program}
                            className="rounded p-1 text-slate-500 hover:text-blue-700"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <OpeningDate opening={item.opening} />
                    </td>
                    <td className="px-3 py-3"><OpeningStatus program={item} /></td>
                    <td className="px-3 py-3 text-xs text-slate-700">
                      {item.location || "—"}
                    </td>
                    <td className="px-4 py-3 text-right" onClick={(event) => event.stopPropagation()}>
                      <button
                        type="button"
                        aria-label={"Delete " + item.program}
                        title="Delete program"
                        onClick={() => handleDelete(item.id)}
                        className="rounded p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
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
                <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="confirmed-open">
                  Confirmed opening date
                </label>
                <input id="confirmed-open" type="date" value={editing.confirmed_open_date || ""}
                  onChange={(e) => setEditing({ ...editing, confirmed_open_date: e.target.value || null })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"/>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="previous-open">
                  Previous round opening date
                </label>
                <input id="previous-open" type="date" value={editing.previous_open_date || ""}
                  onChange={(e) => setEditing({ ...editing, previous_open_date: e.target.value || null })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"/>
              </div>
              {editing.previous_open_date && (
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="opening-source">
                    Previous round source URL
                  </label>
                  <input id="opening-source" type="url" value={editing.previous_open_source || ""}
                    onChange={(e) => setEditing({ ...editing, previous_open_source: e.target.value })}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"/>
                </div>
              )}
              {editing.expected_open && (
                <details className="sm:col-span-2 text-xs text-slate-600">
                  <summary>Imported opening note</summary>
                  <p className="mt-1">{editing.expected_open}</p>
                </details>
              )}
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="program-location">
                  Location
                </label>
                <input id="program-location" value={editing.location || ""}
                  onChange={(e) => setEditing({ ...editing, location: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"/>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Closing date</label>
                <input type="date" className="w-full border p-2 text-sm" value={editing.closes_date || ""}
                  onChange={e => setEditing({ ...editing, closes_date: e.target.value })}/>
              </div>
              <div>
                <label htmlFor="program-status" className="block text-xs font-medium text-slate-600 mb-1">Status</label>
                <select
                  id="program-status"
                  value={editing.status || "Watching"}
                  onChange={(e) => setEditing({ ...editing, status: e.target.value })}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm"
                >
                  {WATCHLIST_STATUSES.map((s) => (
                    <option key={s} value={s}>{s === "Opened" ? "Opened (confirmed)" : s}</option>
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
