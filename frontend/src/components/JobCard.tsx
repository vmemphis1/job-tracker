import React from "react";
import { CheckCircle2, ExternalLink, MapPin, XCircle } from "lucide-react";
import type { Job } from "../types";
import { DeadlineBadge, PriorityBadge, StatusPill, formatShortDate } from "./Badge";

interface Props {
  job: Job;
  onSelect: (job: Job) => void;
  onApplied: (job: Job) => void;
  onSkip: (job: Job) => void;
}

export function JobCard({ job, onSelect, onApplied, onSkip }: Props) {
  const locationText = job.location || job.region;
  const isSkipped = job.status === "Skipped" || job.status === "Not for me";

  return (
    <div
      onClick={() => onSelect(job)}
      className="group cursor-pointer rounded-xl border border-slate-200/90 bg-white px-4 py-3.5 transition hover:border-slate-300 hover:shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1.5">
          {/* Line 1: Priority + Company + Role */}
          <div className="flex flex-wrap items-center gap-2">
            <PriorityBadge priority={job.priority} />
            <span className="text-sm font-semibold text-slate-900">{job.company}</span>
            <span className="text-slate-300">·</span>
            <span className="text-sm font-medium text-slate-800 group-hover:text-blue-700">
              {job.role}
            </span>
            {job.status !== "Not started" && <StatusPill status={job.status} />}
          </div>

          {/* Line 2: Location, Level, Posted date, Closing date only */}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            {locationText && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5 text-slate-400" />
                {locationText}
              </span>
            )}
            {job.level && (
              <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-slate-700">
                {job.level}
              </span>
            )}
            {job.posted_date && (
              <span className="tabular-nums">Posted {formatShortDate(job.posted_date)}</span>
            )}
            {job.closes_date && <DeadlineBadge date={job.closes_date} prefix="Closes" />}
          </div>
        </div>

        {/* Minimal right-side actions */}
        <div
          className="flex shrink-0 items-center gap-1.5"
          onClick={(e) => e.stopPropagation()}
        >
          <button
            onClick={() => onApplied(job)}
            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
            title="Move to Applications as Applied"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Applied
          </button>
          {!isSkipped && (
            <button
              onClick={() => onSkip(job)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 hover:text-rose-600"
              title="Skip listing"
            >
              <XCircle className="h-3.5 w-3.5" />
              Skip
            </button>
          )}
          {job.link && (
            <a
              href={job.link}
              target="_blank"
              rel="noreferrer"
              title="Open posting"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-blue-600"
            >
              <ExternalLink className="h-4 w-4" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
