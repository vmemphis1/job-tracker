import { SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import type { ProgramFilters, ProgramScope } from "../types";
import { SearchTerms } from "./SearchTerms";

interface Props {
  filters: ProgramFilters;
  jobs: ProgramScope;
  busy: boolean;
  onEdit: (active: boolean) => void;
  onSave: (filters: ProgramFilters, run: boolean) => Promise<boolean>;
}

const options = [
  ["include_related_titles", "Related fields"],
  ["include_broad_locations", "Statewide and national programs"],
  ["include_pathways", "Training and scholarship pathways"],
  ["include_forecasts", "Directory forecasts"],
] as const;

function draftFrom(filters: ProgramFilters) {
  return {
    ...filters,
    roles: filters.roles.map(role => role + "\n").join(""),
    location: filters.location.split(";").filter(Boolean).map(place => place.trim() + "\n").join(""),
  };
}

function terms(text: string) {
  return [...new Set(text.split("\n").map(term => term.trim()).filter(Boolean))];
}

export function ProgramSearch({ filters, jobs, busy, onSave, onEdit }: Props) {
  const [draft, setDraft] = useState<ReturnType<typeof draftFrom> | null>(null);
  const [error, setError] = useState("");

  async function save(run: boolean) {
    if (!draft) return;
    const roles = terms(draft.roles);
    const location = terms(draft.location).join("; ");
    if (roles.length > 20 || roles.some(r => r.length > 100)) {
      return setError("Use up to 20 roles of 100 characters each.");
    }
    if (location.length > 160) return setError("Keep locations to 160 characters in total.");
    setError("");
    if (await onSave({ ...draft, roles, location }, run)) {
      setDraft(null);
      onEdit(false);
    }
  }

  return (
    <section aria-label="Watchlist scan filters" className="rounded border border-slate-200 bg-white px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="font-semibold">Watchlist scan filters</div>
        {!draft && <button type="button" className="link" disabled={busy}
          onClick={() => { setDraft(draftFrom(filters)); setError(""); onEdit(true); }}>
          <SlidersHorizontal size={15} /> Edit filters
        </button>}
      </div>
      {!draft ? (
        <div className="mt-2 space-y-1.5 break-words">
          <div><span className="mr-1 text-slate-500">Roles</span> {filters.roles.join(" or ") || "All professions"}</div>
          <div><span className="mr-1 text-slate-500">Locations</span> {filters.location.split(/;\s*/).join(" or ") || "All locations"}</div>
        </div>
      ) : (
        <fieldset disabled={busy} className="mt-3 min-w-0 space-y-4">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={draft.follow_job_scan} onChange={e => setDraft(e.target.checked
              ? draftFrom({ ...draft, ...jobs, follow_job_scan: true })
              : { ...draft, follow_job_scan: false })} />
            Follow job scan roles, locations and related fields
          </label>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium" htmlFor="program-roles">Roles or fields</label>
              <SearchTerms id="program-roles" roles value={draft.roles}
                onChange={roles => setDraft({ ...draft, roles, follow_job_scan: false })} />
            </div>
            <div>
              <label className="mb-1 block font-medium" htmlFor="program-locations">Locations</label>
              <SearchTerms id="program-locations" value={draft.location}
                onChange={location => setDraft({ ...draft, location, follow_job_scan: false })} />
            </div>
          </div>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {options.map(([key, label]) => (
              <label className="flex items-center gap-2" key={key}>
                <input type="checkbox" checked={draft[key]} onChange={e => setDraft({ ...draft,
                  [key]: e.target.checked, follow_job_scan: key === "include_related_titles" ? false : draft.follow_job_scan })} />
                {label}
              </label>
            ))}
          </div>
          <div className="bar">
            <span>{draft.follow_job_scan ? "Linked to Scans" : "Changes apply only to Watchlist"} · Avoided employers excluded</span>
            <div className="flex flex-wrap items-center gap-4">
              <button className="link" onClick={() => { setDraft(null); onEdit(false); }}>Cancel</button>
              <button className="link" onClick={() => save(false)}>Save filters</button>
              <button className="primary" onClick={() => save(true)}>Save and scan</button>
            </div>
          </div>
          {error && <p role="alert" className="text-rose-800">{error}</p>}
        </fieldset>
      )}
    </section>
  );
}
