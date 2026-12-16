import type { AppStatus, JobType, Seniority, Workplace } from "../types";

export const SENIORITY_LABELS: Record<Seniority, string> = {
  intern: "Internship",
  entry: "Entry level / Graduate",
  mid: "Mid level",
  senior: "Senior",
  lead: "Lead / Manager",
};

export const SENIORITY_SHORT: Record<Seniority, string> = {
  intern: "Intern",
  entry: "Entry",
  mid: "Mid",
  senior: "Senior",
  lead: "Lead",
};

export const WORKPLACE_LABELS: Record<Workplace, string> = {
  remote: "Remote",
  hybrid: "Hybrid",
  onsite: "On-site",
};

export const JOB_TYPE_LABELS: Record<JobType, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  internship: "Internship",
  temporary: "Temporary",
};

export const STATUS_LABELS: Record<AppStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Rejected",
  archived: "Archived",
};

export const STATUS_ORDER: AppStatus[] = ["saved", "applied", "interviewing", "offer", "rejected", "archived"];

export const STATUS_STYLES: Record<AppStatus, { dot: string; pill: string }> = {
  saved: { dot: "bg-sky-500", pill: "bg-sky-50 text-sky-700 ring-sky-600/20" },
  applied: { dot: "bg-indigo-500", pill: "bg-indigo-50 text-indigo-700 ring-indigo-600/20" },
  interviewing: { dot: "bg-amber-500", pill: "bg-amber-50 text-amber-800 ring-amber-600/25" },
  offer: { dot: "bg-emerald-500", pill: "bg-emerald-50 text-emerald-700 ring-emerald-600/20" },
  rejected: { dot: "bg-rose-400", pill: "bg-rose-50 text-rose-700 ring-rose-600/20" },
  archived: { dot: "bg-slate-400", pill: "bg-slate-100 text-slate-600 ring-slate-500/20" },
};

export const ATS_LABELS: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  smartrecruiters: "SmartRecruiters",
  manual: "Added by you",
};

function parse(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
}

/** "just now", "5m ago", "3h ago", "2d ago", "3w ago", or a date for older things. */
export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = parse(iso);
  const secs = (Date.now() - d.getTime()) / 1000;
  if (Number.isNaN(secs)) return "";
  if (secs < 60) return "just now";
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
  const days = Math.floor(secs / 86400);
  if (days < 14) return `${days}d ago`;
  if (days < 60) return `${Math.floor(days / 7)}w ago`;
  return formatDate(iso);
}

export function formatDate(iso: string | null | undefined, withYear?: boolean): string {
  if (!iso) return "";
  const d = parse(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    ...(withYear || !sameYear ? { year: "numeric" } : {}),
  });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = parse(iso);
  return d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

/** Whole days from today until a YYYY-MM-DD date (negative if past). */
export function daysUntil(dateStr: string | null | undefined): number | null {
  if (!dateStr) return null;
  const target = parse(dateStr.slice(0, 10));
  if (Number.isNaN(target.getTime())) return null;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((target.getTime() - today.getTime()) / 86400000);
}

export function relativeDay(dateStr: string | null | undefined): string {
  const n = daysUntil(dateStr);
  if (n === null) return "";
  if (n === 0) return "today";
  if (n === 1) return "tomorrow";
  if (n === -1) return "yesterday";
  if (n < 0) return `${-n}d overdue`;
  if (n < 7) return `in ${n}d`;
  return formatDate(dateStr);
}

export function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function plural(n: number, word: string, pluralWord?: string): string {
  return `${n.toLocaleString()} ${n === 1 ? word : pluralWord || `${word}s`}`;
}
