import { Check, X } from "lucide-react";
import type { WatchlistItem, WatchlistOpening } from "../types";
import { formatShortDate } from "./Badge";

export function OpeningDate({ opening }: { opening?: WatchlistOpening | null }) {
  if (!opening) return <span className="text-slate-500">Unlisted</span>;

  const estimated = opening.kind === "estimated";
  const hasSource = estimated && /^https?:\/\//i.test(opening.source);
  return (
    <div className="space-y-1">
      <time dateTime={opening.date} className="whitespace-nowrap">
        {formatShortDate(opening.date)}
      </time>
      <div className="text-xs text-slate-600">
        {hasSource ? (
          <a
            className="link"
            href={opening.source}
            target="_blank"
            rel="noreferrer"
            aria-label="Source for estimated opening date"
            onClick={(event) => event.stopPropagation()}
          >
            Source
          </a>
        ) : estimated ? (
          "Estimated"
        ) : (
          "Confirmed"
        )}
      </div>
    </div>
  );
}

type OpeningDetails = Pick<WatchlistItem, "opening" | "closes_date" | "status" | "checked_at">;

function isConfirmedOpen(program: Partial<OpeningDetails>) {
  const today = new Date().setHours(0, 0, 0, 0);
  const opening = program.opening?.kind === "confirmed" ? program.opening.date : null;
  const opens = opening ? Date.parse(`${opening}T00:00:00`) : NaN;
  const closes = program.closes_date ? Date.parse(`${program.closes_date}T00:00:00`) : NaN;
  if (!["Watching", "Opened"].includes(program.status ?? "") || opens > today || closes < today) return false;
  return program.status === "Opened" || (opens <= today && closes >= today);
}

export function OpeningStatus({ program }: { program: Partial<OpeningDetails> }) {
  const open = isConfirmedOpen(program);
  const Icon = open ? Check : X;
  const label = open ? "Confirmed open" : "Not confirmed open";
  return (
    <span className={`inline-flex align-middle ${open ? "text-emerald-800" : "text-slate-500"}`}
      title={program.checked_at ? label + " · Checked " + new Date(program.checked_at).toLocaleString() : label}>
      <Icon size={16} aria-hidden="true" />
      <span className="sr-only">{label}</span>
    </span>
  );
}
