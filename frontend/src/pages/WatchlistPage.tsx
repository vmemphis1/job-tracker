import React, { useEffect, useState } from "react";
import {
  BookmarkPlus,
  ExternalLink,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { OpeningDate, OpeningStatus } from "../components/OpeningDate";
import { ProgramSearch } from "../components/ProgramSearch";
import { WATCHLIST_STATUSES, type ProgramFilters, type ProgramScan, type WatchlistItem } from "../types";

interface Props {
  refreshKey: number;
  onMutated: () => void;
}

const PAGE_SIZE = 8;

export function WatchlistPage({ refreshKey, onMutated }: Props) {
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Partial<WatchlistItem> | null>(null);
  const [saving, setSaving] = useState(false);
  const [scan, setScan] = useState<ProgramScan>({ suggestions: [] });
  const [scanning, setScanning] = useState(false);
  const [editingFilters, setEditingFilters] = useState(false);
  const [savingFilters, setSavingFilters] = useState(false);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const matches = scan.suggestions.filter(p =>
    [p.company, p.program, p.location].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const current = Math.min(page, Math.max(0, Math.ceil(matches.length / PAGE_SIZE) - 1));
  const start = current * PAGE_SIZE;

  const load = async () => {
    try {
      const [saved, latest] = await Promise.all([api.listWatchlist(), api.programScan()]);
      setItems(saved);
      setScan(latest);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load Watchlist.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const scanPrograms = async () => {
    setScanning(true);
    setError("");
    try {
      setScan(await api.scanPrograms());
      setQuery("");
      setPage(0);
      setExpanded(true);
      await onMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not scan programs.");
    } finally {
      setScanning(false);
    }
  };

  const watch = async (program: ProgramScan["suggestions"][number]) => {
    setAdding(program.link);
    setError("");
    try {
      await api.createWatchlist(program);
      await load();
      onMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not watch program.");
    } finally {
      setAdding("");
    }
  };

  const saveFilters = async (filters: ProgramFilters, run: boolean) => {
    setError("");
    setSavingFilters(true);
    try {
      setScan(await api.saveProgramFilters(filters));
      setPage(0);
      setQuery("");
      if (run) await scanPrograms();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save filters.");
      return false;
    } finally {
      setSavingFilters(false);
    }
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
        <div className="flex flex-wrap gap-2">
          {(!editingFilters || scanning) && <button type="button" onClick={scanPrograms} disabled={loading || scanning || !!adding || savingFilters}
            title="Find upcoming programs using your saved roles and locations, and check watched programs"
            className="primary text-sm disabled:opacity-60">
            {scanning ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}
            {scanning ? "Scanning…" : "Scan programs"}
          </button>}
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
            className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-4 w-4" /> Add Program
          </button>
        </div>
      </div>

      {scan.filters && scan.job_filters && (
        <ProgramSearch filters={scan.filters} jobs={scan.job_filters} onSave={saveFilters}
          onEdit={setEditingFilters} busy={scanning || savingFilters || !!adding} />
      )}
      {error && <p role="alert" className="text-sm text-rose-800">{error}</p>}
      {scan.checked_at && (
        <div className="space-y-2">
          {!!scan.failures?.length && (
            <p className="text-xs text-amber-800">Could not verify {scan.failures.join(", ")}. Saved statuses unchanged for these sources.</p>
          )}
          {scan.suggestions.length > 0 ? (
            <section className="sheet">
              <button type="button" className="bar w-full px-4 py-3" aria-expanded={expanded}
                onClick={() => setExpanded(!expanded)}>
                <span className="text-sm font-semibold text-slate-900">Programs to watch ({scan.suggestions.length})</span>
                <span className="link">{expanded ? "Hide" : "Show"}</span>
              </button>
              {expanded && (scan.suggestions.length > PAGE_SIZE || query) && (
                <div className="filters px-4 pb-3">
                  <input type="search" aria-label="Filter suggested programs" placeholder="Filter by employer, program or location"
                    value={query} onChange={e => { setQuery(e.target.value); setPage(0); }} />
                </div>
              )}
              {expanded && matches.length === 0 && <p className="empty">No matching programs.</p>}
              {expanded && matches.length > 0 && (
                <table className="records border-t border-slate-200">
                  <thead><tr>
                    <th>Employer &amp; Program</th><th>Expected</th><th>Location</th><th>Match</th>
                    <th><span className="sr-only">Watch</span></th>
                  </tr></thead>
                  <tbody>
                    {matches.slice(start, start + PAGE_SIZE).map((program) => (
                      <tr key={program.link}>
                        <td>
                          <div className="font-semibold text-slate-900">{program.company}</div>
                          <a className="link" href={program.link} target="_blank" rel="noreferrer">
                            {program.program} <ExternalLink size={13} className="shrink-0" />
                          </a>
                        </td>
                        <td><OpeningDate opening={program.opening} /></td>
                        <td>{program.location}</td>
                        <td>
                          {program.match_kind === "related" ? "Related field" : "Role"}
                          {program.pathway && <div className="text-xs text-slate-500">Training pathway</div>}
                          {program.forecast && (
                            <div className="text-xs text-slate-500" title="A directory predicts another round. The employer has not confirmed an opening.">
                              Directory forecast
                            </div>
                          )}
                        </td>
                        <td className="text-right">
                          <button className="link" disabled={!!adding || scanning} onClick={() => watch(program)}
                            aria-label={"Watch " + program.company + " " + program.program}>
                            {adding === program.link ? <Loader2 className="animate-spin" size={15} /> : <BookmarkPlus size={15} />} Watch
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {expanded && matches.length > PAGE_SIZE && (
                <footer className="bar pager">
                  <span>{start + 1}–{Math.min(start + PAGE_SIZE, matches.length)} of {matches.length}</span>
                  <div className="flex gap-4">
                    <button className="link disabled:opacity-40" disabled={!current} onClick={() => setPage(current - 1)}>Previous</button>
                    <button className="link disabled:opacity-40" disabled={start + PAGE_SIZE >= matches.length}
                      onClick={() => setPage(current + 1)}>Next</button>
                  </div>
                </footer>
              )}
            </section>
          ) : expanded && !scan.filters_changed && !scan.failures?.length && <p className="text-sm text-slate-600">No more upcoming programs match your saved roles and locations.</p>}
        </div>
      )}

      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-14 text-center text-sm text-slate-500">
          {scan.suggestions.length ? "Select Watch to track a program here." : "No programs on your watchlist."}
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
                        {(item.posting_link || item.link) && (
                          <a
                            href={item.posting_link || item.link}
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
                    <td className="px-3 py-3">
                      <OpeningStatus program={item} />
                      {scan.manual_ids?.includes(item.id) && (
                        <span className="ml-2 text-xs text-slate-500" title="No supported program page or matching employer board">Manual</span>
                      )}
                    </td>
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
