import React, { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  FlaskConical,
  Loader2,
  Plus,
  Search,
  Trash2,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api";
import type { AtsType, Company } from "../types";
import { AtsBadge, formatShortDate } from "../components/Badge";

interface Props {
  refreshKey: number;
  onMutated: () => void;
}

export function CompaniesPage({ refreshKey, onMutated }: Props) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [atsFilter, setAtsFilter] = useState("");
  const [sectorFilter, setSectorFilter] = useState("");
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testResult, setTestResult] = useState<{
    company: string;
    ok: boolean;
    total_jobs: number;
    error?: string;
    sample: Array<{ title: string; location: string; posted: string | null }>;
  } | null>(null);

  const [modalMode, setModalMode] = useState<"closed" | "add" | "json">("closed");
  const [name, setName] = useState("");
  const [ats, setAts] = useState<AtsType>("greenhouse");
  const [token, setToken] = useState("");
  const [sector, setSector] = useState("AI");
  const [jsonText, setJsonText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      setCompanies(await api.listCompanies());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const sectors = useMemo(
    () => Array.from(new Set(companies.map((c) => c.sector).filter(Boolean))).sort(),
    [companies]
  );

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return companies.filter((c) => {
      if (atsFilter && c.ats !== atsFilter) return false;
      if (sectorFilter && c.sector !== sectorFilter) return false;
      if (query) {
        const hay = `${c.name} ${c.token} ${c.sector} ${c.ats}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [companies, atsFilter, sectorFilter, q]);

  const enabledCount = companies.filter((c) => c.enabled).length;

  const toggleEnabled = async (c: Company) => {
    const next = !c.enabled;
    setCompanies((prev) => prev.map((x) => (x.id === c.id ? { ...x, enabled: next } : x)));
    await api.updateCompany(c.id, { enabled: next });
    onMutated();
  };

  const handleTest = async (c: Company) => {
    setTestingId(c.id);
    setTestResult(null);
    try {
      const res = await api.testCompany(c.id);
      setTestResult({ company: c.name, ...res });
      await load();
    } finally {
      setTestingId(null);
    }
  };

  const handleDelete = async (c: Company) => {
    if (!window.confirm(`Remove ${c.name} (${c.ats}:${c.token})?`)) return;
    await api.deleteCompany(c.id);
    setCompanies((prev) => prev.filter((x) => x.id !== c.id));
    onMutated();
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createCompany({ name, ats, token, sector, enabled: true });
      setModalMode("closed");
      setName("");
      setToken("");
      await load();
      onMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add company");
    }
  };

  const handleImportJson = async () => {
    setError(null);
    try {
      const parsed = JSON.parse(jsonText);
      const list = Array.isArray(parsed) ? parsed : [parsed];
      await api.importCompaniesJson(list);
      setModalMode("closed");
      setJsonText("");
      await load();
      onMutated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Employers</h1>
          <span className="rounded-full bg-slate-200/80 px-2.5 py-0.5 text-xs font-semibold text-slate-700 tabular-nums">
            {enabledCount} / {companies.length}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => { setError(null); setModalMode("json"); }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-2xs hover:bg-slate-50"
          >
            <Upload className="h-3.5 w-3.5" /> Import JSON
          </button>
          <button
            onClick={() => { setError(null); setModalMode("add"); }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" /> Add Employer
          </button>
        </div>
      </div>

      {/* Live test feedback banner */}
      {testResult && (
        <div
          className={`rounded-2xl border p-4 text-xs ${
            testResult.ok
              ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold">
              {testResult.ok ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              ) : (
                <XCircle className="h-4 w-4 text-rose-600" />
              )}
              <span>
                {testResult.company}:{" "}
                {testResult.ok
                  ? `Connected — ${testResult.total_jobs} live postings found`
                  : `Fetch failed — ${testResult.error}`}
              </span>
            </div>
            <button onClick={() => setTestResult(null)} className="text-slate-500 hover:text-slate-800">
              <X className="h-4 w-4" />
            </button>
          </div>
          {testResult.sample.length > 0 && (
            <div className="mt-2.5 grid grid-cols-1 gap-1 sm:grid-cols-2">
              {testResult.sample.slice(0, 6).map((s, i) => (
                <div key={i} className="truncate rounded-lg bg-white/80 px-2.5 py-1.5 text-slate-700">
                  <span className="font-medium">{s.title}</span>{" "}
                  <span className="text-slate-400">· {s.location || "Location unspecified"}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-slate-200 bg-white p-3 shadow-2xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company, board token, sector..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-1.5 pl-9 pr-3 text-sm focus:border-blue-500 focus:bg-white focus:outline-none"
          />
        </div>
        <select
          value={atsFilter}
          onChange={(e) => setAtsFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All ATS providers</option>
          <option value="greenhouse">Greenhouse</option>
          <option value="lever">Lever</option>
          <option value="ashby">Ashby</option>
          <option value="smartrecruiters">SmartRecruiters</option>
        </select>
        <select
          value={sectorFilter}
          onChange={(e) => setSectorFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All sectors</option>
          {sectors.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      {/* Table */}
      {loading ? (
        <div className="flex h-48 items-center justify-center text-slate-400">
          <Loader2 className="h-6 w-6 animate-spin" />
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="w-16 px-4 py-3">Active</th>
                  <th className="px-3 py-3">Employer</th>
                  <th className="px-3 py-3">ATS</th>
                  <th className="px-3 py-3">Board Token</th>
                  <th className="px-3 py-3">Sector</th>
                  <th className="px-3 py-3">Last Check</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((c) => (
                  <tr key={c.id} className={!c.enabled ? "opacity-55" : ""}>
                    <td className="px-4 py-2.5">
                      <button
                        onClick={() => toggleEnabled(c)}
                        className={`relative inline-flex h-5 w-9 items-center rounded-full transition ${
                          c.enabled ? "bg-blue-600" : "bg-slate-300"
                        }`}
                      >
                        <span
                          className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition ${
                            c.enabled ? "translate-x-4.5" : "translate-x-1"
                          }`}
                        />
                      </button>
                    </td>
                    <td className="px-3 py-2.5 font-semibold text-slate-900">{c.name}</td>
                    <td className="px-3 py-2.5">
                      <AtsBadge ats={c.ats} />
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs text-slate-600">{c.token}</td>
                    <td className="px-3 py-2.5 text-xs text-slate-600">{c.sector}</td>
                    <td className="px-3 py-2.5 text-xs">
                      {c.last_error ? (
                        <span className="text-rose-600" title={c.last_error}>Error</span>
                      ) : c.last_scanned_at ? (
                        <span className="text-slate-500 tabular-nums">
                          {c.last_job_count ?? 0} jobs · {formatShortDate(c.last_scanned_at)}
                        </span>
                      ) : (
                        <span className="text-slate-400">Not scanned</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleTest(c)}
                          disabled={testingId === c.id}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          {testingId === c.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <FlaskConical className="h-3.5 w-3.5 text-blue-600" />
                          )}
                          Test
                        </button>
                        <button
                          onClick={() => handleDelete(c)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Add / Import Modal */}
      {modalMode !== "closed" && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4"
          onClick={() => setModalMode("closed")}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <h3 className="text-base font-semibold text-slate-900">
                {modalMode === "add" ? "Add ATS Employer Board" : "Bulk Import Companies JSON"}
              </h3>
              <button onClick={() => setModalMode("closed")} className="rounded-lg p-1 text-slate-400">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-6 space-y-4">
              {error && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {error}
                </div>
              )}
              {modalMode === "add" ? (
                <form onSubmit={handleAdd} className="space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Company name *</label>
                    <input
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="e.g. Acme AI"
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">ATS provider *</label>
                    <select
                      value={ats}
                      onChange={(e) => setAts(e.target.value as AtsType)}
                      className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm"
                    >
                      <option value="greenhouse">Greenhouse</option>
                      <option value="lever">Lever</option>
                      <option value="ashby">Ashby</option>
                      <option value="smartrecruiters">SmartRecruiters</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">
                      Board token * <span className="text-slate-400 font-normal">(from careers URL)</span>
                    </label>
                    <input
                      required
                      value={token}
                      onChange={(e) => setToken(e.target.value)}
                      placeholder="e.g. acmeai"
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5 font-mono text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Sector</label>
                    <input
                      value={sector}
                      onChange={(e) => setSector(e.target.value)}
                      placeholder="AI, Trading / quant, Fintech, Product / tech..."
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                    />
                  </div>
                  <div className="flex justify-end gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setModalMode("closed")}
                      className="rounded-lg border border-slate-200 px-4 py-1.5 text-xs"
                    >
                      Cancel
                    </button>
                    <button type="submit" className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white">
                      Add Employer
                    </button>
                  </div>
                </form>
              ) : (
                <div className="space-y-3">
                  <p className="text-xs text-slate-500">
                    Paste a <code className="rounded bg-slate-100 px-1">companies.json</code> array of{" "}
                    <code className="rounded bg-slate-100 px-1">{`{"name", "ats", "token", "sector"}`}</code> objects.
                  </p>
                  <textarea
                    rows={8}
                    value={jsonText}
                    onChange={(e) => setJsonText(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs"
                  />
                  <div className="flex justify-end gap-2">
                    <button onClick={() => setModalMode("closed")} className="rounded-lg border border-slate-200 px-4 py-1.5 text-xs">
                      Cancel
                    </button>
                    <button
                      onClick={handleImportJson}
                      className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white"
                    >
                      Import
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
