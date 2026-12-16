import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  Building2,
  CalendarClock,
  Check,
  Clock,
  Copy,
  DollarSign,
  ExternalLink,
  Eye,
  EyeOff,
  GraduationCap,
  MapPin,
  MoreHorizontal,
  Pencil,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import {
  ATS_LABELS,
  JOB_TYPE_LABELS,
  SENIORITY_LABELS,
  STATUS_LABELS,
  STATUS_ORDER,
  STATUS_STYLES,
  WORKPLACE_LABELS,
  formatDate,
  formatDateTime,
  relativeDay,
  timeAgo,
} from "../lib/format";
import { isTyping, useAutosave } from "../lib/hooks";
import type { AppStatus, PostingDetail, PostingSummary } from "../types";
import { Description } from "./Description";
import { Button, Chip, IconButton, MenuItem, Popover, Spinner, cx, inputClass } from "./ui";

export type PostingChange = Partial<PostingSummary> & { id: number };

interface Props {
  postingId: number;
  /** Called whenever something shown in a list changes (status, hidden, seen). */
  onChange?: (change: PostingChange) => void;
  /** Called after the job is hidden, so a list can move on to the next one. */
  onHidden?: (id: number) => void;
  /** Called when the job was removed entirely (a hand-added job taken out of the tracker). */
  onRemoved?: (id: number) => void;
  onClose?: () => void;
  /** Listen for single-key shortcuts (s, a, h, o). */
  shortcuts?: boolean;
}

export function PostingPane({ postingId, onChange, onHidden, onRemoved, onClose, shortcuts }: Props) {
  const { notify, refreshSummary, llmEnabled, showCompanyJobs } = useApp();
  const [detail, setDetail] = useState<PostingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [askApplied, setAskApplied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [assessing, setAssessing] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setAskApplied(false);
    setEditing(false);
    api
      .posting(postingId)
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch((e) => !cancelled && setError(e.message));
    scrollRef.current?.scrollTo({ top: 0 });
    return () => {
      cancelled = true;
    };
  }, [postingId]);

  const apply = useCallback(
    (d: PostingDetail) => {
      setDetail(d);
      onChange?.({ id: d.id, application_status: d.application_status, viewed_at: d.viewed_at, title: d.title, company: d.company, location: d.location });
      refreshSummary();
    },
    [onChange, refreshSummary]
  );

  const setStatus = useCallback(
    async (status: AppStatus) => {
      if (!detail) return;
      try {
        const d = detail.application
          ? await api.updateApplication(detail.application.id, { status })
          : await api.track(detail.id, status);
        apply(d);
      } catch (e) {
        notify(e instanceof Error ? e.message : "Couldn't update");
      }
    },
    [detail, apply, notify]
  );

  const toggleSaved = useCallback(async () => {
    if (!detail) return;
    if (!detail.application) {
      await setStatus("saved");
      notify("Saved to your tracker");
      return;
    }
    if (detail.application.status !== "saved" && !window.confirm(`Remove this job from your tracker? Its notes and history will be deleted.`)) return;
    await removeFromTracker();
  }, [detail, setStatus, notify]);

  const removeFromTracker = async () => {
    if (!detail?.application) return;
    await api.untrack(detail.application.id);
    if (detail.source === "manual" || detail.company_id === null) {
      onRemoved?.(detail.id);
      notify("Removed from your tracker");
      refreshSummary();
      return;
    }
    const d = await api.posting(detail.id);
    apply(d);
    notify("Removed from your tracker");
  };

  const hide = useCallback(async () => {
    if (!detail) return;
    if (detail.hidden) {
      await api.unhide(detail.id);
      setDetail({ ...detail, hidden: false });
      onChange?.({ id: detail.id, hidden: false });
      return;
    }
    await api.hide(detail.id);
    setDetail({ ...detail, hidden: true });
    onChange?.({ id: detail.id, hidden: true });
    onHidden?.(detail.id);
    const id = detail.id;
    notify("Job hidden. It won't show in searches again.", {
      label: "Undo",
      run: async () => {
        await api.unhide(id);
        onChange?.({ id, hidden: false });
      },
    });
  }, [detail, onChange, onHidden, notify]);

  const openPosting = useCallback(() => {
    if (!detail?.url) return;
    window.open(detail.url, "_blank", "noopener,noreferrer");
    const status = detail.application?.status;
    if (!status || status === "saved") setAskApplied(true);
  }, [detail]);

  const assess = async () => {
    if (!detail) return;
    setAssessing(true);
    try {
      const a = await api.assess(detail.id);
      setDetail({ ...detail, assessment: a });
    } catch (e) {
      notify(e instanceof Error ? e.message : "The AI check failed");
    } finally {
      setAssessing(false);
    }
  };

  useEffect(() => {
    if (!shortcuts || !detail) return;
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "s") toggleSaved();
      else if (e.key === "a" && detail.application?.status !== "applied") setStatus("applied").then(() => notify("Marked as applied"));
      else if (e.key === "h") hide();
      else if (e.key === "o") openPosting();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcuts, detail, toggleSaved, setStatus, hide, openPosting, notify]);

  if (error) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center text-sm text-slate-500">
        {error}
        {onClose && <Button onClick={onClose}>Close</Button>}
      </div>
    );
  }
  if (!detail || detail.id !== postingId) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    );
  }

  const status = detail.application?.status ?? null;
  const posted = detail.posted_at || detail.first_seen_at;
  const facts: Array<{ icon: React.ReactNode; text: string }> = [];
  if (detail.location) facts.push({ icon: <MapPin className="h-3.5 w-3.5" />, text: detail.location });
  facts.push({
    icon: <Building2 className="h-3.5 w-3.5" />,
    text: [WORKPLACE_LABELS[detail.workplace], JOB_TYPE_LABELS[detail.employment_type]].join(" · "),
  });
  if (detail.source !== "manual") facts.push({ icon: <GraduationCap className="h-3.5 w-3.5" />, text: SENIORITY_LABELS[detail.seniority] });
  if (detail.salary) facts.push({ icon: <DollarSign className="h-3.5 w-3.5" />, text: detail.salary });
  if (detail.years_required) facts.push({ icon: <Clock className="h-3.5 w-3.5" />, text: `Asks for ${detail.years_required}+ years' experience` });

  return (
    <div className="flex h-full flex-col bg-white">
      <div ref={scrollRef} className="flex-1 overflow-y-auto">
        <div className="px-6 pb-8 pt-5 lg:px-8">
          {onClose && (
            <button onClick={onClose} className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900">
              <ArrowLeft className="h-4 w-4" /> Back
            </button>
          )}

          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              {detail.company_id ? (
                <button onClick={() => showCompanyJobs(detail.company_id!)} className="text-sm font-medium text-slate-600 hover:text-indigo-700 hover:underline" title="See all jobs at this company">
                  {detail.company}
                </button>
              ) : (
                <div className="text-sm font-medium text-slate-600">{detail.company}</div>
              )}
              <h1 className="mt-0.5 text-xl font-semibold leading-snug tracking-tight text-slate-900">{detail.title}</h1>
            </div>
            <Popover
              align="right"
              trigger={(_, toggle) => (
                <IconButton label="More actions" onClick={toggle}>
                  <MoreHorizontal className="h-4 w-4" />
                </IconButton>
              )}
            >
              {(close) => (
                <>
                  {detail.url && (
                    <MenuItem
                      icon={<Copy className="h-4 w-4" />}
                      onClick={() => {
                        navigator.clipboard?.writeText(detail.url);
                        notify("Link copied");
                        close();
                      }}
                    >
                      Copy link
                    </MenuItem>
                  )}
                  {detail.source !== "manual" && (
                    <MenuItem
                      icon={<Eye className="h-4 w-4" />}
                      onClick={async () => {
                        await api.markUnseen(detail.id);
                        onChange?.({ id: detail.id, viewed_at: null });
                        close();
                      }}
                    >
                      Mark as unread
                    </MenuItem>
                  )}
                  {detail.source === "manual" && (
                    <MenuItem
                      icon={<Pencil className="h-4 w-4" />}
                      onClick={() => {
                        setEditing(true);
                        close();
                      }}
                    >
                      Edit details
                    </MenuItem>
                  )}
                  {detail.application && (
                    <MenuItem
                      danger
                      icon={<Trash2 className="h-4 w-4" />}
                      onClick={async () => {
                        close();
                        if (window.confirm("Remove this job from your tracker? Its notes and history will be deleted.")) await removeFromTracker();
                      }}
                    >
                      Remove from tracker
                    </MenuItem>
                  )}
                </>
              )}
            </Popover>
          </div>

          <div className="mt-3 flex flex-col gap-1.5 text-sm text-slate-600">
            {facts.map((f, i) => (
              <div key={i} className="flex items-start gap-2">
                <span className="mt-0.5 text-slate-400">{f.icon}</span>
                <span>{f.text}</span>
              </div>
            ))}
          </div>
          <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
            {detail.source === "manual" ? (
              <span>Added by you {timeAgo(detail.first_seen_at)}</span>
            ) : (
              <span title={formatDateTime(posted)}>Posted {timeAgo(posted)}</span>
            )}
            {detail.source !== "manual" && <span>via {ATS_LABELS[detail.source] || detail.source}</span>}
            {detail.closed_at && <Chip tone="rose">No longer listed · {formatDate(detail.closed_at)}</Chip>}
            {detail.hidden && <Chip>Hidden</Chip>}
          </div>

          {/* Actions */}
          <div className="mt-5 flex flex-wrap items-center gap-2">
            {detail.url && (
              <Button variant="primary" onClick={openPosting} icon={<ExternalLink className="h-4 w-4" />}>
                {detail.closed_at ? "Open listing" : "Apply on company site"}
              </Button>
            )}
            {status === null || status === "saved" ? (
              <Button
                onClick={toggleSaved}
                icon={status ? <BookmarkCheck className="h-4 w-4 text-indigo-600" /> : <Bookmark className="h-4 w-4" />}
                title="Save to tracker (s)"
              >
                {status ? "Saved" : "Save"}
              </Button>
            ) : (
              <StatusMenu status={status} onPick={setStatus} />
            )}
            {status !== "applied" && status !== "interviewing" && status !== "offer" && (
              <Button onClick={() => setStatus("applied").then(() => notify("Marked as applied"))} icon={<Check className="h-4 w-4" />} title="Mark as applied (a)">
                I applied
              </Button>
            )}
            {detail.source !== "manual" && (
              <Button variant="ghost" onClick={hide} icon={detail.hidden ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />} title="Hide this job (h)">
                {detail.hidden ? "Unhide" : "Hide"}
              </Button>
            )}
            {llmEnabled && (
              <Button variant="ghost" onClick={assess} loading={assessing} icon={<Sparkles className="h-4 w-4 text-violet-500" />}>
                {detail.assessment ? "Re-check fit" : "Check fit"}
              </Button>
            )}
          </div>

          {askApplied && (
            <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-indigo-50 px-4 py-3 text-sm text-indigo-900">
              <span className="font-medium">Did you apply?</span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={async () => {
                    await setStatus("applied");
                    setAskApplied(false);
                    notify("Marked as applied");
                  }}
                >
                  Yes, mark as applied
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setAskApplied(false)}>
                  Not yet
                </Button>
              </div>
            </div>
          )}

          {editing && <ManualEditor detail={detail} onDone={(d) => { if (d) apply(d); setEditing(false); }} />}

          {detail.application && <TrackerPanel key={detail.application.id} detail={detail} onUpdated={apply} onStatus={setStatus} />}

          {detail.assessment && (
            <div className="mt-6 rounded-xl border border-violet-100 bg-violet-50/50 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-violet-900">
                  <Sparkles className="h-4 w-4" /> Fit check
                </div>
                <div className="flex items-center gap-1" title={`${detail.assessment.fit} out of 5`}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <span key={n} className={cx("h-2 w-5 rounded-full", n <= detail.assessment!.fit ? "bg-violet-500" : "bg-violet-200")} />
                  ))}
                </div>
              </div>
              {detail.assessment.summary && <p className="mt-2 text-sm font-medium text-slate-800">{detail.assessment.summary}</p>}
              {detail.assessment.why_fits && (
                <p className="mt-2 text-sm text-slate-700">
                  <span className="font-medium text-emerald-700">Why it fits: </span>
                  {detail.assessment.why_fits}
                </p>
              )}
              {detail.assessment.watch_outs && (
                <p className="mt-1.5 text-sm text-slate-700">
                  <span className="font-medium text-amber-700">Watch out: </span>
                  {detail.assessment.watch_outs}
                </p>
              )}
              <p className="mt-2 text-xs text-slate-400">
                {detail.assessment.model} · {timeAgo(detail.assessment.created_at)}
              </p>
            </div>
          )}

          <div className="mt-7 border-t border-slate-100 pt-5">
            {detail.description ? (
              <Description text={detail.description} />
            ) : (
              <p className="text-sm text-slate-400">
                No description available.{" "}
                {detail.url && (
                  <a className="text-indigo-600 hover:underline" href={detail.url} target="_blank" rel="noreferrer">
                    Read it on the company site
                  </a>
                )}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusMenu({ status, onPick }: { status: AppStatus; onPick: (s: AppStatus) => void }) {
  return (
    <Popover
      trigger={(_, toggle) => (
        <button
          onClick={toggle}
          className={cx("inline-flex h-9 items-center gap-2 rounded-lg px-3.5 text-sm font-medium ring-1 ring-inset", STATUS_STYLES[status].pill)}
        >
          <span className={cx("h-2 w-2 rounded-full", STATUS_STYLES[status].dot)} />
          {STATUS_LABELS[status]}
        </button>
      )}
    >
      {(close) =>
        STATUS_ORDER.map((s) => (
          <MenuItem
            key={s}
            checked={s === status}
            icon={<span className={cx("h-2 w-2 rounded-full", STATUS_STYLES[s].dot)} />}
            onClick={() => {
              onPick(s);
              close();
            }}
          >
            {STATUS_LABELS[s]}
          </MenuItem>
        ))
      }
    </Popover>
  );
}

function TrackerPanel({
  detail,
  onUpdated,
  onStatus,
}: {
  detail: PostingDetail;
  onUpdated: (d: PostingDetail) => void;
  onStatus: (s: AppStatus) => void;
}) {
  const app = detail.application!;
  const [notes, setNotes] = useState(app.notes);
  const [nextStep, setNextStep] = useState(app.next_step);
  const [saved, setSaved] = useState<"idle" | "saving" | "saved">("idle");

  const save = async (data: Parameters<typeof api.updateApplication>[1]) => {
    setSaved("saving");
    try {
      const d = await api.updateApplication(app.id, data);
      onUpdated(d);
      setSaved("saved");
    } catch {
      setSaved("idle");
    }
  };
  useAutosave(notes, (v) => save({ notes: v }));
  useAutosave(nextStep, (v) => save({ next_step: v }));

  const followDue = app.follow_up_on && (relativeDay(app.follow_up_on).includes("overdue") || relativeDay(app.follow_up_on) === "today");

  return (
    <section className="mt-6 rounded-xl bg-slate-50 p-4 ring-1 ring-slate-100">
      <div className="flex items-center justify-between">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Your application</h2>
        <span className="text-xs text-slate-400">{saved === "saving" ? "Saving…" : saved === "saved" ? "Saved" : ""}</span>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {STATUS_ORDER.map((s) => (
          <button
            key={s}
            onClick={() => s !== app.status && onStatus(s)}
            className={cx(
              "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors",
              s === app.status ? cx("ring-1 ring-inset", STATUS_STYLES[s].pill) : "bg-white text-slate-500 ring-1 ring-inset ring-slate-200 hover:text-slate-800"
            )}
          >
            <span className={cx("h-1.5 w-1.5 rounded-full", STATUS_STYLES[s].dot)} />
            {STATUS_LABELS[s]}
          </button>
        ))}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600">Next step</span>
          <input value={nextStep} onChange={(e) => setNextStep(e.target.value)} placeholder="e.g. Phone screen with Sam" className={inputClass} />
        </label>
        <label className="block">
          <span className="mb-1 flex items-center justify-between text-xs font-medium text-slate-600">
            Follow up on
            {app.follow_up_on && <span className={cx(followDue ? "text-amber-600" : "text-slate-400")}>{relativeDay(app.follow_up_on)}</span>}
          </span>
          <input type="date" value={app.follow_up_on || ""} onChange={(e) => save({ follow_up_on: e.target.value })} className={inputClass} />
        </label>
        <label className="block">
          <span className="mb-1 flex items-center justify-between text-xs font-medium text-slate-600">
            Applications close
            {app.closes_on && <span className="text-slate-400">{relativeDay(app.closes_on)}</span>}
          </span>
          <input type="date" value={app.closes_on || ""} onChange={(e) => save({ closes_on: e.target.value })} className={inputClass} />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600">Applied on</span>
          <input
            type="date"
            value={(app.applied_at || "").slice(0, 10)}
            onChange={(e) => save({ applied_at: e.target.value })}
            className={inputClass}
          />
        </label>
      </div>
      <label className="mt-3 block">
        <span className="mb-1 block text-xs font-medium text-slate-600">Notes</span>
        <textarea
          rows={4}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Contacts, interview prep, salary discussed, anything worth remembering…"
          className={cx(inputClass, "resize-y")}
        />
      </label>

      {detail.events.length > 0 && (
        <ol className="mt-4 space-y-1.5 border-t border-slate-200/70 pt-3">
          {detail.events.map((e) => (
            <li key={e.id} className="flex items-center gap-2 text-xs text-slate-500">
              <CalendarClock className="h-3.5 w-3.5 text-slate-300" />
              <span className="text-slate-700">
                {e.kind === "created" ? `Added as ${STATUS_LABELS[e.to_status!] ?? e.to_status}` : `Moved to ${STATUS_LABELS[e.to_status!] ?? e.to_status}`}
              </span>
              <span>· {formatDateTime(e.at)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function ManualEditor({ detail, onDone }: { detail: PostingDetail; onDone: (d: PostingDetail | null) => void }) {
  const [form, setForm] = useState({
    title: detail.title,
    company: detail.company,
    location: detail.location,
    url: detail.url,
    description: detail.description,
  });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });
  return (
    <div className="mt-5 space-y-3 rounded-xl p-4 ring-1 ring-slate-200">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Edit job details</h2>
        <IconButton label="Cancel" onClick={() => onDone(null)}>
          <X className="h-4 w-4" />
        </IconButton>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <input className={inputClass} value={form.title} onChange={set("title")} placeholder="Job title" />
        <input className={inputClass} value={form.company} onChange={set("company")} placeholder="Company" />
        <input className={inputClass} value={form.location} onChange={set("location")} placeholder="Location" />
        <input className={inputClass} value={form.url} onChange={set("url")} placeholder="Link" />
      </div>
      <textarea className={cx(inputClass, "font-mono text-xs")} rows={6} value={form.description} onChange={set("description")} placeholder="Description" />
      <div className="flex justify-end">
        <Button
          variant="primary"
          loading={busy}
          onClick={async () => {
            setBusy(true);
            try {
              onDone(await api.editManual(detail.id, form));
            } finally {
              setBusy(false);
            }
          }}
        >
          Save
        </Button>
      </div>
    </div>
  );
}
