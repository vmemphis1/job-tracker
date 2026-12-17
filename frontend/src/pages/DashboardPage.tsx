import { ArrowRight } from "lucide-react";
import type { DashboardData } from "../types";
import { formatShortDate } from "../components/Badge";
import { OpeningDate, OpeningStatus } from "../components/OpeningDate";

export type NavTab =
  | "dashboard"
  | "jobs"
  | "listings"
  | "new-finds"
  | "watchlist"
  | "companies"
  | "scans"
  | "settings"
  | "resume";

interface Props {
  data: DashboardData | null;
  onNavigate: (tab: NavTab) => void;
  onJob: (id: number) => void;
}

export function DashboardPage({ data, onNavigate, onJob }: Props) {
  if (!data) return <div>Loading overview…</div>;
  const { kpis, last_scan, upcoming_deadlines, watchlist_highlights, recent_new_finds } = data;
  const totals: [NavTab, string, number][] = [
    ["jobs", "Active applications", kpis.applications_total],
    ["watchlist", "Watching", kpis.watchlist_watching],
  ];
  return (
    <section className="space-y-6">
      <header className="bar">
        <h1>Overview</h1>
        <button onClick={() => onNavigate("scans")}>
          {last_scan ? "Last scan · " + formatShortDate(last_scan.started_at) : "Set up scans"} ↗
        </button>
      </header>
      <div className="totals">
        {totals.map(([tab, name, value]) => (
          <button key={tab} onClick={() => onNavigate(tab)}>
            {name}
            <strong>{value}</strong>
          </button>
        ))}
      </div>
      <div className="sheet">
        <header className="bar">
          <h2>Closing in the next 21 days</h2>
          <button className="link" onClick={() => onNavigate("listings")}>
            Job Listings <ArrowRight size={14} />
          </button>
        </header>
        {!upcoming_deadlines.length ? (
          <div className="empty">No upcoming deadlines</div>
        ) : (
          <table className="records">
            <thead>
              <tr>
                <th>Closes</th>
                <th>Role</th>
                <th>Employer</th>
                <th>Time left</th>
              </tr>
            </thead>
            <tbody>
              {upcoming_deadlines.slice(0, 8).map((d) => (
                <tr key={d.id}>
                  <td>{formatShortDate(d.closes_date)}</td>
                  <td>
                    <button className="link" onClick={() => onJob(d.id)}>
                      {d.title}
                    </button>
                  </td>
                  <td>{d.org}</td>
                  <td className={d.days_left <= 3 ? "text-red-800 font-semibold" : ""}>
                    {d.days_left === 0
                      ? "Today"
                      : d.days_left === 1
                        ? "Tomorrow"
                        : d.days_left + " days"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div className="grid lg:grid-cols-2 gap-5 items-start">
        <div className="sheet">
          <header className="bar">
            <h2>Program windows</h2>
            <button className="link" onClick={() => onNavigate("watchlist")}>
              Watchlist <ArrowRight size={14} />
            </button>
          </header>
          {!watchlist_highlights.length ? (
            <div className="empty">
              <button className="link" onClick={() => onNavigate("watchlist")}>
                Track a graduate program
              </button>
            </div>
          ) : (
            <table className="records">
              <thead>
                <tr>
                  <th>Program</th>
                  <th>Expected</th>
                  <th>Open</th>
                </tr>
              </thead>
              <tbody>
                {watchlist_highlights.map((w) => (
                  <tr key={w.id}>
                    <td>
                      <button className="link" onClick={() => onNavigate("watchlist")}>
                        {w.company} · {w.program}
                      </button>
                    </td>
                    <td><OpeningDate opening={w.opening} /></td>
                    <td><OpeningStatus program={w} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="sheet">
          <header className="bar">
            <h2>Latest openings</h2>
            <button className="link" onClick={() => onNavigate("new-finds")}>
              New Finds <ArrowRight size={14} />
            </button>
          </header>
          {!recent_new_finds.length ? (
            <div className="empty">No openings waiting for review</div>
          ) : (
            <table className="records">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Employer</th>
                </tr>
              </thead>
              <tbody>
                {recent_new_finds.map((job) => (
                  <tr key={job.id}>
                    <td>
                      <button className="link" onClick={() => onJob(job.id)}>
                        {job.role}
                      </button>
                    </td>
                    <td>{job.company}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </section>
  );
}
