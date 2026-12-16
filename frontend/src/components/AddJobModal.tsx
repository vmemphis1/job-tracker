import React, { useEffect, useState } from "react";
import { Link2, Loader2 } from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { STATUS_LABELS, STATUS_ORDER } from "../lib/format";
import { useDebounced } from "../lib/hooks";
import type { AppStatus, LinkPreview, PostingDetail } from "../types";
import { Button, Field, Modal, StatusPill, cx, inputClass } from "./ui";

const EMPTY = { title: "", company: "", location: "", description: "", notes: "" };

export function AddJobModal({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: (d: PostingDetail) => void }) {
  const { notify, refreshSummary } = useApp();
  const [url, setUrl] = useState("");
  const [status, setStatus] = useState<AppStatus>("saved");
  const [form, setForm] = useState(EMPTY);
  const [preview, setPreview] = useState<LinkPreview | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const debouncedUrl = useDebounced(url.trim(), 400);

  useEffect(() => {
    if (open) {
      setUrl("");
      setForm(EMPTY);
      setPreview(null);
      setStatus("saved");
    }
  }, [open]);

  useEffect(() => {
    if (!/^https?:\/\/\S+\.\S+/i.test(debouncedUrl)) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    setChecking(true);
    api
      .previewLink(debouncedUrl)
      .then((p) => !cancelled && setPreview(p))
      .catch(() => !cancelled && setPreview(null))
      .finally(() => !cancelled && setChecking(false));
    return () => {
      cancelled = true;
    };
  }, [debouncedUrl]);

  const fromBoard = preview?.supported === true;
  const canSubmit = fromBoard || (form.title.trim() && form.company.trim());

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    try {
      let d: PostingDetail;
      if (fromBoard && preview?.posting_id) d = await api.track(preview.posting_id, status);
      else if (fromBoard) d = await api.trackLink(url.trim(), status);
      else d = await api.addManual({ ...form, url: url.trim(), status });
      notify(`Added "${d.title}" to your tracker`);
      refreshSummary();
      onAdded(d);
      onClose();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Couldn't add the job");
    } finally {
      setBusy(false);
    }
  };

  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add a job to your tracker"
      width="max-w-xl"
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => submit()} loading={busy} disabled={!canSubmit}>
            Add to tracker
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Link to the job ad" hint="Links to Greenhouse, Lever, Ashby or SmartRecruiters jobs fill in the details for you.">
          <div className="relative">
            <Link2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input autoFocus value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" className={cx(inputClass, "pl-9")} />
            {checking && <Loader2 className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin text-slate-400" />}
          </div>
        </Field>

        {fromBoard ? (
          <div className="rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200">
            <div className="text-sm text-slate-600">{preview!.company}</div>
            <div className="font-semibold text-slate-900">{preview!.title}</div>
            {preview!.location && <div className="text-sm text-slate-500">{preview!.location}</div>}
            {preview!.description && <p className="mt-2 line-clamp-3 text-xs text-slate-500">{preview!.description}</p>}
            {preview!.application_status && (
              <p className="mt-2 flex items-center gap-2 text-xs text-slate-600">
                Already in your tracker as <StatusPill status={preview!.application_status} />
              </p>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="Job title *">
              <input value={form.title} onChange={set("title")} className={inputClass} />
            </Field>
            <Field label="Company *">
              <input value={form.company} onChange={set("company")} className={inputClass} />
            </Field>
            <Field label="Location" className="sm:col-span-2">
              <input value={form.location} onChange={set("location")} placeholder="e.g. Brisbane (Hybrid)" className={inputClass} />
            </Field>
            <Field label="Job description" className="sm:col-span-2" hint="Optional. Paste it so you still have it after the ad comes down.">
              <textarea rows={4} value={form.description} onChange={set("description")} className={inputClass} />
            </Field>
            <Field label="Notes" className="sm:col-span-2">
              <textarea rows={2} value={form.notes} onChange={set("notes")} className={inputClass} />
            </Field>
          </div>
        )}

        <Field label="Status">
          <div className="flex flex-wrap gap-1.5">
            {STATUS_ORDER.filter((s) => s !== "archived").map((s) => (
              <button
                type="button"
                key={s}
                onClick={() => setStatus(s)}
                className={cx(
                  "rounded-full px-3 py-1 text-sm",
                  s === status ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50"
                )}
              >
                {STATUS_LABELS[s]}
              </button>
            ))}
          </div>
        </Field>
        <button type="submit" className="hidden" />
      </form>
    </Modal>
  );
}
