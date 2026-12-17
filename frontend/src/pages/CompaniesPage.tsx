import { useEffect, useState, type FormEvent } from "react";
import { FlaskConical, Loader2, Plus, Trash2, X } from "lucide-react";
import { api } from "../api";
import type { AtsType, Company, EmployerPreference } from "../types";
import { AtsBadge } from "../components/Badge";

interface Props {
  refreshKey: number;
  onMutated: () => void;
}

function employerKey(name: string) {
  return name.trim().replace(/\s+/g, " ").toLocaleLowerCase();
}

export function CompaniesPage({ refreshKey, onMutated }: Props) {
  const [catalog, setCatalog] = useState<Company[]>([]);
  const [preferences, setPreferences] = useState<EmployerPreference[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState<number | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [preference, setPreference] = useState<EmployerPreference["preference"]>("favourite");
  const [ats, setAts] = useState<AtsType>("greenhouse");
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.listCompanies(), api.listEmployerPreferences()])
      .then(([boards, saved]) => {
        if (!active) return;
        setCatalog(boards);
        setPreferences(saved);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey]);

  async function changePreference(
    name: string,
    next: EmployerPreference["preference"] | null,
    board?: Pick<Company, "ats" | "token">,
  ) {
    setSaving(true);
    setError(null);
    try {
      await api.saveEmployerPreference(name, next, board);
      setPreferences((current) => {
        const updated = current.filter((item) => employerKey(item.name) !== employerKey(name));
        if (next) updated.push({ name, preference: next });
        return updated.sort((a, b) => a.name.localeCompare(b.name));
      });
      onMutated();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function addEmployer(event: FormEvent) {
    event.preventDefault();
    const typedName = name.trim();
    if (!typedName || saving) return;
    const board = catalog.find((entry) => employerKey(entry.name) === employerKey(typedName));
    const newBoard =
      preference === "favourite" && token.trim() ? { ats, token: token.trim() } : undefined;
    if (await changePreference(board?.name ?? typedName, preference, newBoard)) {
      setAdding(false);
      setName("");
      setToken("");
      setPreference("favourite");
    }
  }

  async function testBoard(board: Company) {
    setTesting(board.id);
    setTestResult(null);
    setError(null);
    try {
      const result = await api.testCompany(board.id);
      if (result.ok) {
        setTestResult(`${board.name} · ${result.total_jobs} live postings found`);
      } else {
        setError(result.error || "Could not connect to the job board.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setTesting(null);
    }
  }

  return (
    <div className="space-y-5">
      <header className="bar">
        <h1>Employers</h1>
        <button
          className="primary"
          onClick={() => {
            setError(null);
            setAdding(true);
          }}
        >
          <Plus size={15} /> Add Employer
        </button>
      </header>

      {error && !adding && (
        <p role="alert" className="text-red-800">
          {error}
        </p>
      )}
      {testResult && (
        <div role="status" className="bar sheet p-3">
          <span>{testResult}</span>
          <button aria-label="Dismiss board test result" onClick={() => setTestResult(null)}>
            <X size={16} />
          </button>
        </div>
      )}
      {loading ? (
        <div role="status" className="empty">
          Loading employers…
        </div>
      ) : (
        <div className="sheet">
          {preferences.length === 0 ? (
            <p className="empty">Add a favourite or an employer to avoid.</p>
          ) : (
            <table className="records">
              <thead>
                <tr>
                  <th>Employer</th>
                  <th>Preference</th>
                  <th>Job board</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {preferences.map((item) => {
                  const board = catalog.find(
                    (entry) => employerKey(entry.name) === employerKey(item.name),
                  );
                  return (
                    <tr key={employerKey(item.name)}>
                      <td className="font-medium">{item.name}</td>
                      <td>
                        <select
                          aria-label={`Preference for ${item.name}`}
                          value={item.preference}
                          disabled={saving}
                          onChange={(e) =>
                            changePreference(
                              item.name,
                              e.target.value as EmployerPreference["preference"],
                            )
                          }
                        >
                          <option value="favourite">Favourite</option>
                          <option value="avoid">Avoid</option>
                        </select>
                      </td>
                      <td>
                        {board ? (
                          <AtsBadge ats={board.ats} />
                        ) : (
                          <span className="text-slate-500">No board connected</span>
                        )}
                      </td>
                      <td>
                        <div className="flex items-center gap-3">
                          {board && (
                            <button
                              className="link"
                              disabled={testing !== null}
                              onClick={() => testBoard(board)}
                            >
                              {testing === board.id ? (
                                <Loader2 size={14} className="animate-spin" />
                              ) : (
                                <FlaskConical size={14} />
                              )}
                              Test
                            </button>
                          )}
                          <button
                            aria-label={`Remove preference for ${item.name}`}
                            title="Remove preference"
                            disabled={saving}
                            className="p-1 text-slate-500 hover:text-slate-900"
                            onClick={() => changePreference(item.name, null)}
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}

      {adding && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4"
          onClick={() => {
            if (!saving) setAdding(false);
          }}
        >
          <form
            aria-labelledby="add-employer-title"
            className="sheet w-full max-w-md space-y-4 p-6"
            role="dialog"
            aria-modal="true"
            onClick={(event) => event.stopPropagation()}
            onSubmit={addEmployer}
          >
            <h2 id="add-employer-title">Add Employer</h2>
            {error && (
              <p role="alert" className="text-sm text-red-800">
                {error}
              </p>
            )}
            <label className="block">
              Employer name
              <input
                required
                maxLength={200}
                list="employer-catalog"
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="mt-1 w-full rounded border border-slate-200 px-3 py-2"
              />
            </label>
            <datalist id="employer-catalog">
              {[...new Set(catalog.map((board) => board.name))].map((name) => (
                <option value={name} key={name} />
              ))}
            </datalist>
            <label className="block">
              Preference
              <select
                value={preference}
                onChange={(event) =>
                  setPreference(event.target.value as EmployerPreference["preference"])
                }
                className="mt-1 block w-full rounded border border-slate-200 bg-white px-3 py-2"
              >
                <option value="favourite">Favourite</option>
                <option value="avoid">Avoid</option>
              </select>
            </label>
            {preference === "favourite" && (
              <details className="space-y-3">
                <summary>Connect a job board</summary>
                <label className="block">
                  ATS provider
                  <select
                    value={ats}
                    onChange={(event) => setAts(event.target.value as AtsType)}
                    className="mt-1 block w-full rounded border border-slate-200 bg-white px-3 py-2"
                  >
                    <option value="greenhouse">Greenhouse</option>
                    <option value="lever">Lever</option>
                    <option value="ashby">Ashby</option>
                    <option value="personio">Personio</option>
                    <option value="smartrecruiters">SmartRecruiters</option>
                  </select>
                </label>
                <label className="block">
                  Board token
                  <input
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                    className="mt-1 w-full rounded border border-slate-200 px-3 py-2"
                  />
                </label>
              </details>
            )}
            <div className="flex justify-end gap-3 pt-2">
              <button type="button" disabled={saving} onClick={() => setAdding(false)}>
                Cancel
              </button>
              <button className="primary" disabled={saving || !name.trim()}>
                Save Employer
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
