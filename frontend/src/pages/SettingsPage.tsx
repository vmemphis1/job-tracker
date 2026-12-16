import React, { useEffect, useRef, useState } from "react";
import { Copy, Download, FlaskConical, HardDrive, Keyboard, RefreshCw, Sparkles, Upload } from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { Button, Field, Kbd, Spinner, Toggle, buttonClasses, cx, inputClass } from "../components/ui";
import type { AllSettings, LlmConfig } from "../types";

const INTERVALS: Array<[number, string]> = [
  [1, "Every hour"],
  [3, "Every 3 hours"],
  [6, "Every 6 hours"],
  [12, "Twice a day"],
  [24, "Once a day"],
  [72, "Every 3 days"],
  [168, "Once a week"],
];

const DEFAULT_MODELS: Record<LlmConfig["provider"], string> = {
  openai: "gpt-4o-mini",
  anthropic: "claude-haiku-4-5",
  gemini: "gemini-2.5-flash",
  openai_compatible: "llama3.1",
};

function Section({ icon, title, description, children }: { icon: React.ReactNode; title: string; description?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
      <div className="flex items-start gap-3">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">{icon}</div>
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>
          {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
          <div className="mt-4">{children}</div>
        </div>
      </div>
    </section>
  );
}

export function SettingsPage() {
  const { notify, setLlmEnabled, bumpData, refreshSummary } = useApp();
  const [settings, setSettings] = useState<AllSettings | null>(null);
  const [skillsText, setSkillsText] = useState("");
  const [savingAi, setSavingAi] = useState(false);
  const [testing, setTesting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.settings().then((s) => {
      setSettings(s);
      setSkillsText(s.profile.skills.join(", "));
    });
  }, []);

  if (!settings) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    );
  }
  const { sync, llm, profile } = settings;
  const setLlm = (patch: Partial<LlmConfig>) => setSettings({ ...settings, llm: { ...llm, ...patch } });

  const saveSync = async (patch: Partial<typeof sync>) => {
    const next = { ...sync, ...patch };
    setSettings({ ...settings, sync: next });
    await api.saveSync(next);
    notify("Saved");
  };

  const saveAi = async () => {
    setSavingAi(true);
    try {
      const skills = skillsText.split(",").map((s) => s.trim()).filter(Boolean);
      await api.saveProfile({ ...profile, skills });
      const saved = await api.saveLlm(llm);
      setSettings({ ...settings, profile: { ...profile, skills }, llm: { ...saved, api_key: "", clear_api_key: false } });
      setLlmEnabled(saved.enabled);
      notify("AI settings saved");
    } catch (e) {
      notify(e instanceof Error ? e.message : "Couldn't save");
    } finally {
      setSavingAi(false);
    }
  };

  const importFile = async (file: File) => {
    try {
      const res = await api.importBackup(await file.text());
      notify(`Imported ${res.tracked} tracked jobs, ${res.companies} companies and ${res.saved_searches} saved searches`);
      bumpData();
      refreshSummary();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Import failed");
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-5 px-6 py-8">
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">Settings</h1>

        <Section icon={<RefreshCw className="h-4 w-4" />} title="Checking for new jobs" description="The app checks the job boards of the companies you follow while it's running.">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <Toggle checked={sync.enabled} onChange={(v) => saveSync({ enabled: v })} label="Check automatically" />
            <select
              value={sync.interval_hours}
              disabled={!sync.enabled}
              onChange={(e) => saveSync({ interval_hours: Number(e.target.value) })}
              className={cx(inputClass, "w-48 disabled:opacity-50")}
            >
              {INTERVALS.map(([h, label]) => (
                <option key={h} value={h}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <p className="mt-3 text-xs text-slate-400">If the app was closed when a check was due, it runs as soon as you open it again.</p>
        </Section>

        <Section icon={<HardDrive className="h-4 w-4" />} title="Your data" description="Everything stays on this computer. Nothing is sent anywhere except requests to the job boards you follow.">
          <div className="rounded-lg bg-slate-50 px-3 py-2.5 text-sm">
            <div className="text-xs font-medium text-slate-500">Stored in</div>
            <div className="mt-0.5 flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-slate-700">{settings.data_dir}</code>
              <button
                onClick={() => {
                  navigator.clipboard?.writeText(settings.data_dir);
                  notify("Path copied");
                }}
                className="text-slate-400 hover:text-slate-700"
                title="Copy path"
              >
                <Copy className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              This folder is outside the app's code, so your jobs, notes and searches are never committed or pushed to GitHub.
            </p>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <a href={api.exportUrl} download className={buttonClasses()}>
              <Download className="h-4 w-4" /> Download a backup
            </a>
            <Button icon={<Upload className="h-4 w-4" />} onClick={() => fileRef.current?.click()}>
              Restore from a backup
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept="application/json,.json"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) importFile(f);
                e.target.value = "";
              }}
            />
            <Button
              variant="ghost"
              onClick={async () => {
                const res = await api.unhideAll();
                notify(res.unhidden ? `${res.unhidden} hidden jobs are visible again` : "No hidden jobs");
                bumpData();
              }}
            >
              Unhide all hidden jobs
            </Button>
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Backups are a single JSON file with your tracker, notes, saved searches, companies and settings (never API keys). Restoring merges
            into what's here, so use it to move to another computer.
          </p>
        </Section>

        <Section
          icon={<Sparkles className="h-4 w-4" />}
          title="AI fit check (optional)"
          description="Adds a “Check fit” button that asks an AI model how well a job matches you. Off by default; jobs are only sent when you click it."
        >
          <Toggle checked={llm.enabled} onChange={(v) => setLlm({ enabled: v })} label="Turn on the AI fit check" />
          <div className={cx("mt-4 space-y-4", !llm.enabled && "pointer-events-none opacity-50")}>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Provider">
                <select
                  value={llm.provider}
                  onChange={(e) => {
                    const p = e.target.value as LlmConfig["provider"];
                    setLlm({ provider: p, model: DEFAULT_MODELS[p], base_url: p === "openai_compatible" ? "http://localhost:11434/v1" : "" });
                  }}
                  className={inputClass}
                >
                  <option value="openai">OpenAI</option>
                  <option value="anthropic">Anthropic</option>
                  <option value="gemini">Google Gemini</option>
                  <option value="openai_compatible">OpenAI-compatible (Ollama, OpenRouter…)</option>
                </select>
              </Field>
              <Field label="Model">
                <input value={llm.model} onChange={(e) => setLlm({ model: e.target.value })} className={cx(inputClass, "font-mono text-xs")} />
              </Field>
              <Field
                label="API key"
                className="sm:col-span-2"
                hint="Kept in your system keychain and never shown again. Leave blank to keep the saved key."
              >
                <div className="flex gap-2">
                  <input
                    type="password"
                    autoComplete="off"
                    value={llm.api_key}
                    onChange={(e) => setLlm({ api_key: e.target.value, clear_api_key: false })}
                    placeholder={llm.clear_api_key ? "Will be removed when you save" : llm.has_api_key ? "•••••••• saved" : "Paste your key"}
                    className={cx(inputClass, "font-mono text-xs")}
                  />
                  {llm.has_api_key && !llm.clear_api_key && (
                    <Button onClick={() => setLlm({ api_key: "", clear_api_key: true })}>Remove</Button>
                  )}
                </div>
              </Field>
              {llm.provider === "openai_compatible" && (
                <Field label="Base URL" className="sm:col-span-2">
                  <input value={llm.base_url} onChange={(e) => setLlm({ base_url: e.target.value })} className={cx(inputClass, "font-mono text-xs")} />
                </Field>
              )}
            </div>
            <div className="border-t border-slate-100 pt-4">
              <p className="mb-3 text-sm font-medium text-slate-800">About you</p>
              <div className="space-y-3">
                <Field label="Background">
                  <textarea
                    rows={3}
                    value={profile.summary}
                    onChange={(e) => setSettings({ ...settings, profile: { ...profile, summary: e.target.value } })}
                    placeholder="Experience, qualifications, work rights…"
                    className={inputClass}
                  />
                </Field>
                <Field label="What you're looking for">
                  <textarea
                    rows={2}
                    value={profile.looking_for}
                    onChange={(e) => setSettings({ ...settings, profile: { ...profile, looking_for: e.target.value } })}
                    placeholder="Roles, seniority, location, salary, deal-breakers…"
                    className={inputClass}
                  />
                </Field>
                <Field label="Skills" hint="Separate with commas">
                  <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} className={inputClass} />
                </Field>
              </div>
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            {llm.enabled && (
              <Button
                loading={testing}
                icon={<FlaskConical className="h-4 w-4" />}
                onClick={async () => {
                  setTesting(true);
                  try {
                    const r = await api.testLlm(llm);
                    notify(r.message);
                  } catch (e) {
                    notify(e instanceof Error ? e.message : "Connection failed");
                  } finally {
                    setTesting(false);
                  }
                }}
              >
                Test connection
              </Button>
            )}
            <Button variant="primary" loading={savingAi} onClick={saveAi}>
              Save
            </Button>
          </div>
        </Section>

        <Section icon={<Keyboard className="h-4 w-4" />} title="Keyboard shortcuts" description="On the search page.">
          <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm sm:grid-cols-3">
            {[
              ["j / k", "Next / previous"],
              ["s", "Save"],
              ["a", "Mark applied"],
              ["h", "Hide"],
              ["o", "Open job ad"],
              ["/", "Search"],
            ].map(([k, label]) => (
              <div key={k} className="flex items-center gap-2 text-slate-600">
                <Kbd>{k}</Kbd> {label}
              </div>
            ))}
          </div>
        </Section>
      </div>
    </div>
  );
}
