import { AdzunaLink } from "../components/AdzunaLink";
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
import { formatShortDate } from "./Badge";

interface Props {
  job: Job | null;
  llmEnabled: boolean;
  onClose: () => void;
  onUpdated: (job: Job) => void;
  onDeleted: (id: number) => void;
}

export function JobDrawer({ job, llmEnabled, onClose, onUpdated, onDeleted }: Props) {
  const [form, setForm] = useState<Partial<Job>>({});
  const [saving, setSaving] = useState(false);
  const [assessing, setAssessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDesc, setShowDesc] = useState(false);
  const [description, setDescription] = useState<string | null>(null);

  useEffect(() => {
    if (job) {
      setForm({ ...job });
      setError(null);
    }
  }, [job]);

  useEffect(() => {
    if (!job) return;
    let current = true;
    setDescription(null);
    setShowDesc(false);
    api
      .openJob(job.id)
      .then((full) => {
        if (!current) return;
        setDescription(full.description);
        // The ad can add details such as pay. Anything typed in the meantime stays.
        setForm((form) => ({
          ...full,
          ...Object.fromEntries(Object.entries(form).filter(([key, value]) => value !== job[key as keyof Job])),
        }));
      })
      .catch(() => {
        if (current) setDescription("");
      });
    return () => {
      current = false;
    };
  }, [job?.id]);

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
        track: form.track,
        level: form.level,
        pay: form.pay,
        posted_date: form.posted_date || null,
        closes_date: form.closes_date || null,
        source: form.source,
        link: form.link,
        status: form.status,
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
            <h2 className="truncate text-lg font-semibold text-slate-900">{form.role || job.role}</h2>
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
            {llmEnabled && (
              <button
                onClick={handleAiAssess}
                disabled={assessing}
                title="Compare this job with your Candidate Profile"
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {assessing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                AI Assess Fit
              </button>
            )}
            <div className="ml-auto flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <span>{drawerLabel}</span>
              {job.source === "Adzuna" ? <AdzunaLink link={job.link} /> : job.source && <span>{job.source}</span>}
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

          {llmEnabled && form.fit != null && (
            <section className="space-y-1 border-l-2 border-slate-300 pl-3 text-sm">
              <h3 className="font-semibold">Fit assessment · {form.fit}/5</h3>
              {form.why_fits && <p>{form.why_fits}</p>}
              {form.watch_outs && <p>{form.watch_outs}</p>}
            </section>
          )}

          {/* Core pipeline fields */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-2">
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
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Level</label>
              <input
                value={form.level || ""}
                onChange={(e) => setField("level", e.target.value)}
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

          {description !== "" && (
            <div className="rounded-xl border border-slate-200 bg-slate-50/70">
              <button
                onClick={() => setShowDesc((v) => !v)}
                disabled={description === null}
                aria-expanded={showDesc}
                className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-medium text-slate-700"
              >
                <span>Job description</span>
                <span className="text-blue-600">{description === null ? "Loading…" : showDesc ? "Hide" : "Show"}</span>
              </button>
              {showDesc && (
                <div className="max-h-72 overflow-y-auto border-t border-slate-200 px-4 py-3 text-xs leading-relaxed text-slate-700 whitespace-pre-wrap">
                  {description}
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
