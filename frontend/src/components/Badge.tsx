import React from "react";
import type { Priority } from "../types";

export function PriorityBadge({ priority }: { priority: Priority | string }) {
  const styles: Record<string, string> = {
    A: "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-600/20",
    B: "bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-600/20",
    C: "bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-500/15",
  };
  return (
    <span
      className={`inline-flex h-5 w-5 items-center justify-center rounded-md text-[11px] font-semibold tabular-nums ${
        styles[priority] || styles.C
      }`}
    >
      {priority}
    </span>
  );
}

export function FitDots({ fit }: { fit: number | null }) {
  if (!fit) return <span className="text-xs text-slate-400">—</span>;
  return (
    <div className="inline-flex items-center gap-0.5" title={`Fit ${fit}/5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n}
          className={`h-1.5 w-1.5 rounded-full ${n <= fit ? "bg-indigo-600" : "bg-slate-200"}`}
        />
      ))}
      <span className="ml-1 text-[11px] font-medium text-slate-500 tabular-nums">{fit}</span>
    </div>
  );
}

const STATUS_STYLE: Record<string, string> = {
  "Not started": "bg-slate-100 text-slate-700 border-slate-200",
  Shortlisted: "bg-violet-50 text-violet-700 border-violet-200",
  "In progress": "bg-sky-50 text-sky-700 border-sky-200",
  Applied: "bg-blue-50 text-blue-700 border-blue-200",
  "Online assessment": "bg-indigo-50 text-indigo-700 border-indigo-200",
  Interviewing: "bg-amber-50 text-amber-800 border-amber-200",
  Offer: "bg-emerald-50 text-emerald-700 border-emerald-200",
  Rejected: "bg-rose-50 text-rose-700 border-rose-200",
  Skipped: "bg-slate-100 text-slate-400 border-slate-200",
  "Not for me": "bg-slate-100 text-slate-400 border-slate-200",
  Watching: "bg-sky-50 text-sky-700 border-sky-200",
  Opened: "bg-emerald-50 text-emerald-700 border-emerald-200",
  "Emailed supervisor": "bg-amber-50 text-amber-800 border-amber-200",
};

export function statusClass(status: string): string {
  return STATUS_STYLE[status] || "bg-slate-100 text-slate-700 border-slate-200";
}

export function StatusPill({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${statusClass(
        status
      )}`}
    >
      {status}
    </span>
  );
}

export function InlineStatusSelect({
  value,
  options,
  onChange,
}: {
  value: string;
  options: readonly string[];
  onChange: (next: string) => void;
}) {
  const allOptions = options.includes(value) ? options : [value, ...options];
  return (
    <select
      value={value}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => {
        e.stopPropagation();
        onChange(e.target.value);
      }}
      className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-xs font-medium outline-none transition focus:ring-2 focus:ring-blue-500/30 ${statusClass(
        value
      )}`}
    >
      {allOptions.map((st) => (
        <option key={st} value={st} className="bg-white text-slate-900">
          {st}
        </option>
      ))}
    </select>
  );
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const target = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(target.getTime())) return null;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
}

export function DeadlineBadge({
  date,
  prefix,
}: {
  date: string | null | undefined;
  prefix?: string;
}) {
  if (!date) return <span className="text-xs text-slate-400">—</span>;
  const labelPrefix = prefix ? `${prefix} ` : "";
  const left = daysUntil(date);
  if (left === null) return <span className="text-xs text-slate-600">{labelPrefix}{date}</span>;
  if (left < 0) {
    return (
      <span className="text-xs text-slate-400 line-through tabular-nums">
        {labelPrefix}{formatShortDate(date)}
      </span>
    );
  }
  if (left <= 5) {
    return (
      <span className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-1.5 py-0.5 text-xs font-medium text-rose-700 ring-1 ring-rose-200 tabular-nums">
        {labelPrefix}{formatShortDate(date)} · {left === 0 ? "today" : `${left}d`}
      </span>
    );
  }
  if (left <= 14) {
    return (
      <span className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-amber-200 tabular-nums">
        {labelPrefix}{formatShortDate(date)} · {left}d
      </span>
    );
  }
  return (
    <span className="text-xs text-slate-600 tabular-nums">
      {labelPrefix}{formatShortDate(date)}
    </span>
  );
}

export function AtsBadge({ ats }: { ats: string }) {
  const colors: Record<string, string> = {
    greenhouse: "bg-emerald-50 text-emerald-700 border-emerald-200",
    lever: "bg-sky-50 text-sky-700 border-sky-200",
    ashby: "bg-violet-50 text-violet-700 border-violet-200",
    smartrecruiters: "bg-amber-50 text-amber-800 border-amber-200",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${
        colors[ats.toLowerCase()] || "bg-slate-100 text-slate-600 border-slate-200"
      }`}
    >
      {ats}
    </span>
  );
}
