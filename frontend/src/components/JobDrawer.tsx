import React, { useEffect, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  ExternalLink,
  Loader2,
  MapPin,
  Save,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { JOB_STATUSES, LISTING_STATUSES, type Job, type Priority } from "../types";
import { PriorityBadge, formatShortDate } from "./Badge";

interface Props {
  job: Job | null;
  regions: string[];
  llmEnabled: boolean;
  onClose: () => void;
  onUpdated: (job: Job) => void;
  onDeleted: (id: number) => void;
}

export function JobDrawer({ job, regions, llmEnabled, onClose, onUpdated, onDeleted }: Props) {
  const [form, setForm] = useState<Partial<Job>>({});
  const [saving, setSaving] = useState(false);
  const [assessing, setAssessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDesc, setShowDesc] = useState(false);

  useEffect(() => {
    if (job) {
      setForm({ ...job });
      setError(null);
      setShowDesc(false);
    }
  }, [job]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (job) window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [job, onClose]);

  if (!job) return null;

  const setField = <K extends keyof Job>(key: K, val: Job[K]) => {
    setForm((prev) => ({ ...prev, [key]: val }));
  };

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateJob(job.id, {
        bucket: form.bucket,
        priority: form.priority,
        fit: form.fit || null,
        company: form.company,
        role: form.role,
        location: form.location,
        region: form.region,
        track: form.track,
        level: form.level,
        why_fits: form.why_fits,
        watch_outs: form.watch_outs,
        pay: form.pay,
        posted_date: form.posted_date || null,
        closes_date: form.closes_date || null,
        source: form.source,
        link: form.link,
        status: form.status,
        notes: form.notes,
      });
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setSaving(false);
    }
  };

  const handleMarkApplied = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.promoteJob(job.id, {
        region: form.region || job.region,
        track: form.track || job.track,
        status: "Applied",
        priority: form.priority as Priority,
        fit: form.fit || undefined,
      });
      setForm({ ...updated });
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to mark applied");
    } finally {
      setSaving(false);
    }
  };

  const handleAiAssess = async () => {
    setAssessing(true);
    setError(null);
    try {
      const updated = await api.aiAssessJob(job.id);
      setForm({ ...updated });
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI assessment failed");
    } finally {
      setAssessing(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Delete "${job.company} — ${job.role}"?`)) return;
    await api.deleteJob(job.id);
    onDeleted(job.id);
    onClose();
  };

  const allRegions = Array.from(new Set([...regions, ...(form.region ? [form.region] : [])])).filter(Boolean);
  const currentStatus = form.status || "Not started";
  const isListingStatus = (LISTING_STATUSES as readonly string[]).includes(currentStatus);
  const drawerLabel =
    form.bucket === "new_find"
      ? "New Find"
      : form.bucket === "archived"
      ? "Archived"
      : isListingStatus
      ? "Job Listing"
      : "Application";

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/25 backdrop-blur-[1px]" onClick={onClose}>
      <div
        className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl border-l border-slate-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <PriorityBadge priority={form.priority || job.priority} />
              <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                {drawerLabel}
              </span>
              {job.source && <span className="text-xs text-slate-400">· {job.source}</span>}
            </div>
            <h2 className="mt-1 truncate text-lg font-semibold text-slate-900">{form.role || job.role}</h2>
            <p className="text-sm font-medium text-slate-600">{form.company || job.company}</p>
          </div>
          <div className="flex items-center gap-1.5">
            {job.link && (
              <a
                href={job.link}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Open posting <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700">
              {error}
            </div>
          )}

          {/* Quick action bar */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
            {(isListingStatus || form.bucket === "new_find") && (
              <button
                onClick={handleMarkApplied}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Mark Applied
              </button>
            )}
            <button
              onClick={handleAiAssess}
              disabled={assessing || !llmEnabled}
              title={llmEnabled ? "Generate tailored fit & watch-out summary" : "Configure an LLM provider in Settings to enable"}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {assessing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              {llmEnabled ? "AI Assess Fit" : "AI Assess (configure in Settings)"}
            </button>
            <div className="ml-auto flex items-center gap-3 text-xs text-slate-500">
              {job.found_date && (
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5" /> Found {formatShortDate(job.found_date)}
                </span>
              )}
              {job.applied_at && (
                <span className="text-emerald-700 font-medium">Applied {formatShortDate(job.applied_at)}</span>
              )}
            </div>
          </div>

          {/* Core pipeline fields */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Status</label>
              <select
                value={form.status || "Not started"}
                onChange={(e) => setField("status", e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              >
                {Array.from(new Set([form.status || "Not started", ...JOB_STATUSES])).map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Priority</label>
              <select
                value={form.priority || "B"}
                onChange={(e) => setField("priority", e.target.value as Priority)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              >
                <option value="A">A — High</option>
                <option value="B">B — Medium</option>
                <option value="C">C — Low / Backup</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Fit (1–5)</label>
              <select
                value={form.fit ?? ""}
                onChange={(e) => setField("fit", e.target.value ? Number(e.target.value) : null)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              >
                <option value="">Unrated</option>
                {[5, 4, 3, 2, 1].map((n) => (
                  <option key={n} value={n}>{n} / 5</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Region</label>
              <select
                value={form.region || ""}
                onChange={(e) => setField("region", e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              >
                <option value="">Unassigned</option>
                {allRegions.map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Notes (prominent) */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
              Personal Notes & Application Progress
            </label>
            <textarea
              rows={4}
              value={form.notes || ""}
              onChange={(e) => setField("notes", e.target.value)}
              placeholder="Interview dates, OA links, referral contacts, recruiter emails, follow-ups..."
              className="w-full rounded-xl border border-amber-200/80 bg-amber-50/40 px-3.5 py-2.5 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none"
            />
          </div>

          {/* Why it fits / Watch-outs */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Why it fits</label>
              <textarea
                rows={4}
                value={form.why_fits || ""}
                onChange={(e) => setField("why_fits", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Watch-outs / requirements</label>
              <textarea
                rows={4}
                value={form.watch_outs || ""}
                onChange={(e) => setField("watch_outs", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Metadata fields */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Company</label>
              <input
                value={form.company || ""}
                onChange={(e) => setField("company", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Role title</label>
              <input
                value={form.role || ""}
                onChange={(e) => setField("role", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                <MapPin className="inline h-3 w-3 mr-1" />Location
              </label>
              <input
                value={form.location || ""}
                onChange={(e) => setField("location", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Track</label>
              <input
                value={form.track || ""}
                onChange={(e) => setField("track", e.target.value)}
                placeholder="SWE, AI / ML, Quant & Finance..."
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Level</label>
              <input
                value={form.level || ""}
                onChange={(e) => setField("level", e.target.value)}
                placeholder="Graduate, Entry, Open level..."
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Pay / Compensation</label>
              <input
                value={form.pay || ""}
                onChange={(e) => setField("pay", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Posted date</label>
              <input
                type="date"
                value={form.posted_date || ""}
                onChange={(e) => setField("posted_date", e.target.value || null)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Closing date</label>
              <input
                type="date"
                value={form.closes_date || ""}
                onChange={(e) => setField("closes_date", e.target.value || null)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-600 mb-1">Posting URL</label>
              <input
                value={form.link || ""}
                onChange={(e) => setField("link", e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-mono text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Cached description */}
          {job.description && (
            <div className="rounded-xl border border-slate-200 bg-slate-50/70">
              <button
                onClick={() => setShowDesc((v) => !v)}
                className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-medium text-slate-700"
              >
                <span>Cached job description ({job.description.length.toLocaleString()} chars)</span>
                <span className="text-blue-600">{showDesc ? "Hide" : "Expand"}</span>
              </button>
              {showDesc && (
                <div className="max-h-72 overflow-y-auto border-t border-slate-200 px-4 py-3 text-xs leading-relaxed text-slate-700 whitespace-pre-wrap">
                  {job.description}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50/60 px-6 py-3.5">
          <button
            onClick={handleDelete}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="rounded-lg border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-medium text-white shadow-xs hover:bg-slate-800 disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
              Save Changes
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
