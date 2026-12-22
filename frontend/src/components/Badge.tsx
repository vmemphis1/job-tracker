import type { AtsType } from "../types";

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

const ATS_NAMES: Partial<Record<AtsType, string>> = {
  smartrecruiters: "SmartRecruiters", pageup: "PageUp", amazon: "Amazon Jobs", atlassian: "Atlassian Careers", virgin: "Virgin Australia Careers",
};

export function AtsBadge({ ats }: { ats: AtsType }) {
  return <span className="text-xs text-slate-600 capitalize">{ATS_NAMES[ats] ?? ats}</span>;
}
