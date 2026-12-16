import React, { useState } from "react";
import { Check, Plus, Search } from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { ATS_LABELS, plural } from "../lib/format";
import type { BoardCandidate, Company } from "../types";
import { Button, Chip, cx, inputClass } from "./ui";

export function AddCompany({ autoFocus, onFollowed }: { autoFocus?: boolean; onFollowed?: (c: Company) => void }) {
  const { refreshSummary, notify } = useApp();
  const [query, setQuery] = useState("");
  const [bulk, setBulk] = useState(false);
  const [results, setResults] = useState<BoardCandidate[] | null>(null);
  const [searched, setSearched] = useState("");
  const [busy, setBusy] = useState(false);
  const [followingKey, setFollowingKey] = useState<string | null>(null);
  const [report, setReport] = useState<string[]>([]);

  const followed = async (c: Company) => {
    onFollowed?.(c);
    await refreshSummary();
  };

  const find = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = query.trim();
    if (!text) return;
    setBusy(true);
    setResults(null);
    try {
      setResults(await api.lookupBoards(text));
      setSearched(text);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Lookup failed");
    } finally {
      setBusy(false);
    }
  };

  const follow = async (b: BoardCandidate) => {
    const key = `${b.ats}:${b.token}`;
    setFollowingKey(key);
    try {
      const c = await api.follow(b.ats, b.token, b.name);
      setResults((prev) => prev?.map((r) => (r === b ? { ...r, company_id: c.id } : r)) ?? null);
      notify(`Following ${c.name}. Fetching their jobs…`);
      await followed(c);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Couldn't follow");
    } finally {
      setFollowingKey(null);
    }
  };

  const addMany = async () => {
    const lines = query.split("\n").map((l) => l.trim()).filter(Boolean);
    if (!lines.length) return;
    setBusy(true);
    setReport([]);
    const out: string[] = [];
    for (const line of lines) {
      try {
        const found = await api.lookupBoards(line);
        const best = found[0];
        if (!best) out.push(`✗ ${line}: no job board found`);
        else if (best.company_id) out.push(`• ${best.name}: already following`);
        else {
          const c = await api.follow(best.ats, best.token, best.name);
          out.push(`✓ ${c.name} (${ATS_LABELS[c.ats]}, ${plural(best.job_count, "job")})`);
          onFollowed?.(c);
        }
      } catch (err) {
        out.push(`✗ ${line}: ${err instanceof Error ? err.message : "failed"}`);
      }
      setReport([...out]);
    }
    setBusy(false);
    setQuery("");
    await refreshSummary();
  };

  return (
    <div>
      {bulk ? (
        <div>
          <textarea
            autoFocus
            rows={6}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={"One per line, for example:\nhttps://jobs.lever.co/acme\nhttps://boards.greenhouse.io/example\nCanva"}
            className={cx(inputClass, "font-mono text-xs")}
          />
          <div className="mt-2 flex items-center justify-between">
            <button onClick={() => { setBulk(false); setReport([]); }} className="text-sm text-slate-500 hover:text-slate-900">
              Add one at a time
            </button>
            <Button variant="primary" onClick={addMany} loading={busy} icon={<Plus className="h-4 w-4" />}>
              Follow all
            </Button>
          </div>
          {report.length > 0 && (
            <ul className="mt-3 space-y-1 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
              {report.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <>
          <form onSubmit={find} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                autoFocus={autoFocus}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Paste a careers link or type a company name"
                className={cx(inputClass, "h-10 pl-9")}
              />
            </div>
            <Button type="submit" variant="primary" loading={busy} className="h-10">
              Find
            </Button>
          </form>
          <div className="mt-2 flex items-center justify-between gap-4 text-xs text-slate-400">
            <span>e.g. jobs.lever.co/acme, boards.greenhouse.io/example, or just "Canva"</span>
            <button onClick={() => { setBulk(true); setResults(null); }} className="shrink-0 font-medium text-slate-500 hover:text-slate-900">
              Add several at once
            </button>
          </div>
          {busy && <p className="mt-4 text-sm text-slate-500">Looking for {searched || query.trim()}'s job board…</p>}
          {results && results.length === 0 && (
            <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2.5 text-sm text-amber-900">
              Couldn't find a Greenhouse, Lever, Ashby or SmartRecruiters board for "{searched}". If you have a link to one of their
              job ads, paste that instead. Otherwise you can still track their jobs by hand from the Tracker.
            </p>
          )}
          {results && results.length > 0 && (
            <ul className="mt-4 space-y-2">
              {results.map((b) => {
                const key = `${b.ats}:${b.token}`;
                return (
                  <li key={key} className="flex items-start gap-3 rounded-xl p-3 ring-1 ring-slate-200">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-slate-900">{b.name}</span>
                        <Chip>{ATS_LABELS[b.ats]}</Chip>
                        <span className="text-xs text-slate-500">{plural(b.job_count, "open job")}</span>
                      </div>
                      {b.sample.length > 0 && <p className="mt-1 truncate text-xs text-slate-500">{b.sample.slice(0, 3).join(" · ")}</p>}
                    </div>
                    {b.company_id ? (
                      <span className="inline-flex items-center gap-1 text-sm font-medium text-emerald-700">
                        <Check className="h-4 w-4" /> Following
                      </span>
                    ) : (
                      <Button size="sm" variant="primary" loading={followingKey === key} onClick={() => follow(b)} icon={<Plus className="h-3.5 w-3.5" />}>
                        Follow
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
