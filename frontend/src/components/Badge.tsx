export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function AtsBadge({ ats }: { ats: string }) {
  return <span className="text-xs text-slate-600 capitalize">{ats === "smartrecruiters" ? "SmartRecruiters" : ats}</span>;
}
