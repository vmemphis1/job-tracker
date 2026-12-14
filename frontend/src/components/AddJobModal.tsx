import React, { useEffect, useState } from "react";
import { Loader2, Plus, Upload, X } from "lucide-react";
import { api } from "../api";
import { JOB_STATUSES, LISTING_STATUSES, type Job, type JobBucket, type Priority } from "../types";

export type AddJobTarget = "applications" | "listings" | "new_finds";

interface Props {
  open: boolean;
  defaultTarget: AddJobTarget;
  regions: string[];
  onClose: () => void;
  onCreated: (job?: Job) => void;
}

export function AddJobModal({ open, defaultTarget, regions, onClose, onCreated }: Props) {
  const [mode, setMode] = useState<"form" | "json">("form");
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [location, setLocation] = useState("");
  const [region, setRegion] = useState(regions[0] || "");
  const [track, setTrack] = useState("SWE");
  const [level, setLevel] = useState("Graduate");
  const [priority, setPriority] = useState<Priority>("B");
  const [fit, setFit] = useState<string>("");
  const [pay, setPay] = useState("");
  const [closesDate, setClosesDate] = useState("");
  const [source, setSource] = useState("Manual");
  const [link, setLink] = useState("");
  const [status, setStatus] = useState("Not started");
  const [whyFits, setWhyFits] = useState("");
  const [watchOuts, setWatchOuts] = useState("");

  const [jsonText, setJsonText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setRegion((curr) => curr || regions[0] || "");
    if (defaultTarget === "applications") {
      setStatus("Applied");
    } else {
      setStatus("Not started");
    }
  }, [open, defaultTarget, regions]);

  if (!open) return null;

  const isListingStatus = (LISTING_STATUSES as readonly string[]).includes(status);
  const resolvedBucket: JobBucket =
    defaultTarget === "new_finds" && isListingStatus ? "new_find" : "tracked";

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const created = await api.createJob({
        bucket: resolvedBucket,
        company,
        role,
        location,
        region,
        track,
        level,
        priority,
        fit: fit ? Number(fit) : null,
        pay: pay || "Not stated",
        closes_date: closesDate || null,
        source,
        link,
        status,
        why_fits: whyFits,
        watch_outs: watchOuts,
      });
      onCreated(created);
      onClose();
      setCompany("");
      setRole("");
      setLink("");
      setWhyFits("");
      setWatchOuts("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create job");
    } finally {
      setSaving(false);
    }
  };

  const handleImportJson = async () => {
    setSaving(true);
    setError(null);
    try {
      const parsed = JSON.parse(jsonText);
      const list = Array.isArray(parsed) ? parsed : [parsed];
      await api.importJobsJson(list);
      onCreated();
      onClose();
      setJsonText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[1px]" onClick={onClose}>
      <div
        className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <h3 className="text-base font-semibold text-slate-900">Add Job Opening</h3>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-1 border-b border-slate-200 bg-slate-50 px-6 py-2">
          <button
            onClick={() => setMode("form")}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              mode === "form" ? "bg-white text-slate-900 shadow-xs ring-1 ring-slate-200" : "text-slate-500 hover:text-slate-800"
            }`}
          >
            Single Role
          </button>
          <button
            onClick={() => setMode("json")}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              mode === "json" ? "bg-white text-slate-900 shadow-xs ring-1 ring-slate-200" : "text-slate-500 hover:text-slate-800"
            }`}
          >
            Bulk Paste JSON
          </button>
        </div>

        <div className="max-h-[75vh] overflow-y-auto p-6">
          {error && (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          {mode === "form" ? (
            <form onSubmit={handleSubmitForm} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Company *</label>
                  <input
                    required
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="e.g. Stripe"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Role title *</label>
                  <input
                    required
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    placeholder="e.g. Graduate Software Engineer"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Location</label>
                  <input
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                    placeholder="e.g. New York (hybrid)"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Region</label>
                  <select
                    value={region}
                    onChange={(e) => setRegion(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  >
                    <option value="">General</option>
                    {regions.map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Status</label>
                  <select
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  >
                    {JOB_STATUSES.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Priority</label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as Priority)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  >
                    <option value="A">A — High</option>
                    <option value="B">B — Medium</option>
                    <option value="C">C — Low</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Fit (1–5)</label>
                  <select
                    value={fit}
                    onChange={(e) => setFit(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  >
                    <option value="">Unrated</option>
                    {[5, 4, 3, 2, 1].map((n) => (
                      <option key={n} value={n}>{n} / 5</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Track</label>
                  <input
                    value={track}
                    onChange={(e) => setTrack(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Level</label>
                  <input
                    value={level}
                    onChange={(e) => setLevel(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Pay</label>
                  <input
                    value={pay}
                    onChange={(e) => setPay(e.target.value)}
                    placeholder="e.g. $95k + super"
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-600 mb-1">Closes</label>
                  <input
                    type="date"
                    value={closesDate}
                    onChange={(e) => setClosesDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-600 mb-1">Posting URL</label>
                  <input
                    value={link}
                    onChange={(e) => setLink(e.target.value)}
                    placeholder="https://..."
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Why it fits</label>
                  <textarea
                    rows={2}
                    value={whyFits}
                    onChange={(e) => setWhyFits(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Watch-outs</label>
                  <textarea
                    rows={2}
                    value={watchOuts}
                    onChange={(e) => setWatchOuts(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
                  Add Role
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              <p className="text-xs text-slate-600">
                Paste a JSON array of objects (with <code className="rounded bg-slate-100 px-1">company</code>,{" "}
                <code className="rounded bg-slate-100 px-1">role</code>,{" "}
                <code className="rounded bg-slate-100 px-1">link</code>, plus optional priority, region, pay, why, watch).
              </p>
              <textarea
                rows={10}
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
                placeholder={'[\n  {"company": "Acme", "role": "Graduate SWE", "region": "Remote", "link": "https://...", "priority": "A"}\n]'}
                className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs focus:border-blue-500 focus:outline-none"
              />
              <div className="flex justify-end gap-2">
                <button
                  onClick={onClose}
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  onClick={handleImportJson}
                  disabled={saving || !jsonText.trim()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                  Import JSON
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
