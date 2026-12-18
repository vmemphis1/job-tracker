import { AdzunaLink } from "../components/AdzunaLink";
import { useEffect, useState } from "react";
import { ExternalLink, Plus } from "lucide-react";
import { api } from "../api";
import { APPLICATION_STATUSES, type Job, type JobLocation } from "../types";
import { formatShortDate } from "../components/Badge";

export type JobView = "applications" | "available" | "recent";

export interface JobFilters {
  query: string;
  country: string;
  city: string;
  filter: string;
  sort: string;
}

export function defaultJobFilters(view: "applications" | "available"): JobFilters {
  return {
    query: "",
    country: "",
    city: "",
    filter: "",
    sort: view === "applications" ? "updated" : "location",
  };
}

interface Props {
  view: JobView;
  filters: JobFilters;
  onFiltersChange: (patch: Partial<JobFilters>) => void;
  refreshKey: number;
  onSelectJob: (job: Job) => void;
  onOpenAdd: () => void;
  onMutated: () => void;
  onNotify: (message: string) => void;
}

function countryGroup(place: JobLocation) {
  return place.country || (place.remote ? "Remote" : "Country unspecified");
}

function locationLabel(place: JobLocation) {
  return [place.city || (place.remote ? "Remote" : null), place.country].filter(Boolean).join(", ");
}

const unspecifiedLocation: JobLocation = { country: null, city: null, remote: false };

function locationsFor(job: Job): JobLocation[] {
  return job.locations?.length ? job.locations : [unspecifiedLocation];
}

export function JobsPage({
  view,
  filters,
  onFiltersChange,
  refreshKey,
  onSelectJob,
  onOpenAdd,
  onMutated,
  onNotify,
}: Props) {
  const applications = view === "applications";
  const recent = view === "recent";
  const [jobs, setJobs] = useState<Job[]>([]);
  const { query, country, city, filter, sort } = filters;
  const [selected, setSelected] = useState<number[]>([]);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [undo, setUndo] = useState<Job | null>(null);
  const [adding, setAdding] = useState<Set<number>>(new Set());

  function updateFilters(patch: Partial<JobFilters>) {
    onFiltersChange(patch);
    setPage(0);
  }

  useEffect(() => {
    let current = true;
    api
      .listJobs({ view, sort: sort === "location" ? "found" : sort })
      .then((rows) => {
        if (current) setJobs(rows);
      })
      .catch((e) => onNotify(e.message))
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [view, sort, refreshKey, onNotify]);

  const citiesByCountry = new Map<string, Set<string>>();
  for (const job of jobs) {
    for (const place of locationsFor(job)) {
      const group = countryGroup(place);
      const cities = citiesByCountry.get(group) ?? new Set<string>();
      if (place.city) cities.add(place.city);
      citiesByCountry.set(group, cities);
    }
  }
  const countries = [...new Set([...citiesByCountry.keys(), country].filter(Boolean))].sort((a, b) =>
    a.localeCompare(b),
  );
  const cities = [...new Set([...(citiesByCountry.get(country) ?? []), city].filter(Boolean))].sort(
    (a, b) => a.localeCompare(b),
  );
  const matchingLocations = (job: Job) =>
    locationsFor(job).filter(
      (place) => (!country || countryGroup(place) === country) && (!city || place.city === city),
    );
  const results = jobs.filter((job) => {
    if (!matchingLocations(job).length) return false;
    if (applications && (filter ? job.status !== filter : job.status === "Rejected")) return false;
    if (
      filter === "Graduate" &&
      !/\b(grad|graduate|graduates|trainee)\b/i.test(job.role + " " + job.level)
    )
      return false;
    if (
      filter === "Early career" &&
      !/early.career|junior|graduate|entry.level|intern/i.test(job.role + " " + job.level)
    )
      return false;
    const text = [
      job.role,
      job.company,
      job.location,
      ...locationsFor(job).map(locationLabel),
      job.track,
      job.notes,
      job.source,
    ]
      .join(" ")
      .toLowerCase();
    return query
      .trim()
      .toLowerCase()
      .split(/\s+/)
      .every((term) => text.includes(term));
  });
  if (sort === "location") {
    const key = (job: Job) =>
      matchingLocations(job)
        .map((place) =>
          [place.country || "\uffff" + countryGroup(place), place.city ?? "\uffff"].join("\t"),
        )
        .sort((a, b) => a.localeCompare(b))[0];
    results.sort((a, b) => key(a).localeCompare(key(b)));
  }
  const last = Math.max(0, Math.ceil(results.length / 15) - 1);
  const currentPage = Math.min(last, page);
  const start = currentPage * 15;

  async function change(job: Job, status: string) {
    try {
      const updated = await api.updateJob(job.id, { status });
      setUndo(status === "Skipped" ? job : null);
      setJobs((rows) =>
        rows
          .map((row) => (row.id === job.id ? updated : row))
          .filter((row) => applications || row.status === "Not started"),
      );
      if (!applications && status === "Applied") onNotify("Moved to Applications");
      onMutated();
    } catch (error) {
      onNotify(String(error));
    }
  }

  async function addToListings(job: Job) {
    setAdding((current) => new Set(current).add(job.id));
    try {
      await api.addToListings(job.id);
      setJobs((rows) => rows.filter((row) => row.id !== job.id));
      onNotify("Added to Job Listings");
      onMutated();
    } catch (error) {
      onNotify(error instanceof Error ? error.message : String(error));
    } finally {
      setAdding((current) => {
        const next = new Set(current);
        next.delete(job.id);
        return next;
      });
    }
  }

  function stageSelect(job: Job) {
    return (
      <select
        aria-label={"Stage for " + job.role}
        value={job.status}
        onChange={(e) => change(job, e.target.value)}
      >
        {[...new Set([...APPLICATION_STATUSES, job.status])].map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
    );
  }

  const rows = results.slice(start, start + 15);
  const ids = rows.filter((job) => selected.includes(job.id)).map((job) => job.id);
  async function bulk(action: "archive" | "delete" | "set_status", status?: string) {
    if (
      !ids.length ||
      (action === "delete" && !window.confirm("Delete " + ids.length + " applications?"))
    )
      return;
    try {
      await api.bulkJobs({ ids, action, status });
      setSelected([]);
      onMutated();
    } catch (error) {
      onNotify(String(error));
    }
  }

  return (
    <section className="space-y-5">
      <header className="bar">
        <h1>{applications ? "Applications" : recent ? "New Finds" : "Job Listings"}</h1>
        {(applications || recent) && (
          <button className="primary" onClick={onOpenAdd}>
            <Plus size={15} />
            Add {applications ? "application" : "role"}
          </button>
        )}
      </header>
      <div className="filters">
        <input
          type="search"
          maxLength={160}
          placeholder={applications ? "Search applications" : "Search roles or employers"}
          aria-label={applications ? "Search applications" : "Search roles or employers"}
          value={query}
          onChange={(e) => updateFilters({ query: e.target.value })}
        />
      </div>
      <div className="filters">
        <select
          aria-label="Country"
          value={country}
          onChange={(e) => {
            updateFilters({ country: e.target.value, city: "" });
          }}
        >
          <option value="">All countries</option>
          {countries.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
        <select
          aria-label="City"
          value={city}
          disabled={!cities.length}
          onChange={(e) => updateFilters({ city: e.target.value })}
        >
          <option value="">All cities</option>
          {cities.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
        <select
          value={filter}
          aria-label="Filter jobs"
          onChange={(e) => updateFilters({ filter: e.target.value })}
        >
          <option value="">{applications ? "Active applications" : "All roles"}</option>
          {(applications ? APPLICATION_STATUSES : ["Graduate", "Early career"]).map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select
          value={sort}
          aria-label="Sort jobs"
          onChange={(e) => updateFilters({ sort: e.target.value })}
        >
          <option value="location">Country then city</option>
          <option value="found">Newest first</option>
          <option value="closes">Closing soon</option>
          <option value="company">Employer A–Z</option>
          <option value="updated">Recently updated</option>
        </select>
      </div>
      {undo && (
        <div role="status">
          {undo.company} skipped.{" "}
          <button className="link" onClick={() => change(undo, "Not started")}>
            Undo
          </button>
        </div>
      )}
      {applications && ids.length > 0 && (
        <div className="bar">
          <span>{ids.length} selected</span>
          <select
            value=""
            aria-label="Set selected stage"
            onChange={(e) => bulk("set_status", e.target.value)}
          >
            <option value="" disabled>
              Set stage
            </option>
            {APPLICATION_STATUSES.map((stage) => (
              <option key={stage}>{stage}</option>
            ))}
          </select>
          <button onClick={() => bulk("archive")}>Archive</button>
          <button onClick={() => bulk("delete")}>Delete</button>
        </div>
      )}
      <div className="sheet">
        <table className="records">
          <thead>
            <tr>
              {applications && (
                <th>
                  <input
                    type="checkbox"
                    aria-label="Select page"
                    checked={!!rows.length && ids.length === rows.length}
                    onChange={(e) => setSelected(e.target.checked ? rows.map((j) => j.id) : [])}
                  />
                </th>
              )}
              <th>Role</th>
              <th>Employer</th>
              <th>Location</th>
              {applications ? (
                <>
                  <th>Applied</th>
                  <th>Stage</th>
                </>
              ) : (
                <>
                  <th>Experience</th>
                  <th>Closes</th>
                  <th>Actions</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((job) => (
              <tr key={job.id}>
                {applications && (
                  <td>
                    <input
                      type="checkbox"
                      aria-label={"Select " + job.role}
                      checked={selected.includes(job.id)}
                      onChange={(e) =>
                        setSelected(
                          e.target.checked
                            ? [...selected, job.id]
                            : selected.filter((id) => id !== job.id),
                        )
                      }
                    />
                  </td>
                )}
                <td>
                  <button className="link" onClick={() => onSelectJob(job)}>
                    {job.role}
                  </button>
                  {/^https?:\/\//i.test(job.link) && (
                    <a
                      className="inline-block ml-2"
                      href={job.link}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={"Open posting for " + job.role}
                    >
                      <ExternalLink size={13} />
                    </a>
                  )}
                </td>
                <td>{job.company}{job.source === "Adzuna" && <div><AdzunaLink link={job.link} /></div>}</td>
                <td title={job.location || undefined}>
                  {matchingLocations(job).map(locationLabel).filter(Boolean).join("; ") ||
                    job.location ||
                    "—"}
                </td>
                {applications ? (
                  <>
                    <td>{formatShortDate(job.applied_at)}</td>
                    <td>{stageSelect(job)}</td>
                  </>
                ) : (
                  <>
                    <td>
                      {job.years_required != null
                        ? job.years_required === 0
                          ? "0 years"
                          : job.years_required + "+ yrs"
                        : job.level === "Early-career"
                          ? "Early career"
                          : "Unspecified"}
                    </td>
                    <td>{formatShortDate(job.closes_date)}</td>
                    <td>
                      <div className="flex gap-3 whitespace-nowrap">
                        {recent ? (
                          <button
                            type="button"
                            className="link"
                            aria-label={`Add ${job.role} to Job Listings`}
                            title="Add to Job Listings"
                            disabled={adding.has(job.id)}
                            onClick={() => addToListings(job)}
                          >
                            Add
                          </button>
                        ) : (
                          <button className="link" onClick={() => change(job, "Applied")}>
                            Applied
                          </button>
                        )}
                        <button onClick={() => change(job, "Skipped")}>Skip</button>
                      </div>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        {!results.length && (
          <div className="empty">
            {loading
              ? "Loading…"
              : jobs.length
                ? "No matches. Try changing the filters."
                : applications
                  ? "Add an application or mark a listing as applied."
                  : recent
                    ? "Run a scan to find openings."
                    : "Target an employer or add a role from New Finds."}
          </div>
        )}
        {!!results.length && (
          <footer className="bar pager">
            <span>
              {start + 1}–{Math.min(start + 15, results.length)} of {results.length}
            </span>
            <div className="flex gap-4">
              <button disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>
                Previous
              </button>
              <button disabled={currentPage === last} onClick={() => setPage(currentPage + 1)}>
                Next
              </button>
            </div>
          </footer>
        )}
      </div>
    </section>
  );
}
