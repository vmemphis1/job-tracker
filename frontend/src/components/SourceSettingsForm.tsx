import { useEffect, useState } from "react";
import { api } from "../api";
import type { SourceSettings } from "../types";

export function SourceSettingsForm() {
  const [config, setConfig] = useState<SourceSettings>();
  const [appId, setAppId] = useState("");
  const [appKey, setAppKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.getSources().then(setConfig).catch(() => setError("Could not load search sources."));
  }, []);

  async function save(clear = false) {
    if (!config) return;
    setSaving(true);
    setSaved(false);
    setError("");
    try {
      setConfig(await api.updateSources({
        enabled: config.enabled, learn_boards: config.learn_boards,
        app_id: clear ? "" : appId.trim(), app_key: clear ? "" : appKey.trim(), clear_key: clear,
      }));
      setAppId("");
      setAppKey("");
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save sources.");
    } finally {
      setSaving(false);
    }
  }

  if (!config) return <p role="status">{error || "Loading sources…"}</p>;
  return (
    <form className="sheet max-w-3xl space-y-5 p-6 text-sm" onChange={() => setSaved(false)}
      onSubmit={(event) => { event.preventDefault(); void save(); }}>
      <fieldset className="space-y-4" disabled={saving}>
        <h2>Search sources</h2>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={config.enabled}
            onChange={(event) => setConfig({ ...config, enabled: event.target.checked })} />
          Include public sector jobs, graduate directories and additional employer sites
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={config.learn_boards} disabled={!config.enabled}
            onChange={(event) => setConfig({ ...config, learn_boards: event.target.checked })} />
          Add verified employer boards to future scans
        </label>
        <div className="space-y-3 border-t border-slate-200 pt-5">
          <h2>Adzuna (Optional)</h2>
          <p className="text-slate-600">
            {config.environment ? "Credentials supplied by the environment." :
              config.connected ? "Credentials saved." :
              <a className="link" href="https://developer.adzuna.com/signup" target="_blank" rel="noreferrer">Get API credentials</a>}
            {" "}When enabled, Adzuna receives search terms and the country of the search.
          </p>
          {!config.environment && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label>Application ID
                <input className="mt-1 block w-full rounded border border-slate-300 p-2" autoComplete="off"
                  value={appId} maxLength={128} required={!!appKey} onChange={(e) => setAppId(e.target.value)} />
              </label>
              <label>Application key
                <input type="password" className="mt-1 block w-full rounded border border-slate-300 p-2"
                  autoComplete="new-password" value={appKey} maxLength={256} required={!!appId}
                  onChange={(e) => setAppKey(e.target.value)} />
              </label>
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <button className="primary" type="submit">{saving ? "Saving…" : "Save sources"}</button>
          {config.connected && !config.environment && (
            <button type="button" className="text-rose-700" onClick={() => save(true)}>Remove credentials</button>
          )}
          {saved && <span role="status">Sources saved.</span>}
          {error && <span role="alert" className="text-rose-700">{error}</span>}
        </div>
      </fieldset>
    </form>
  );
}
