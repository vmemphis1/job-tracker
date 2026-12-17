import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  FlaskConical,
  Loader2,
  MapPin,
  Plus,
  RotateCcw,
  Save,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api";
import { CandidateProfileForm } from "../components/CandidateProfileForm";
import type { AllSettings, LlmConfig, RegionRule, SearchProfile } from "../types";

interface Props {
  onSettingsUpdated: () => void;
}

function linesToList(text: string): string[] {
  return text.split(/[\n,]/);
}

function listToLines(items: string[]): string {
  return items.join(",");
}

export function SettingsPage({ onSettingsUpdated }: Props) {
  const [settings, setSettings] = useState<AllSettings | null>(null);
  const [tab, setTab] = useState<"rules" | "ai" | "listings">("rules");
  const [saving, setSaving] = useState(false);
  const [testingLlm, setTestingLlm] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then(setSettings);
  }, []);

  if (!settings) {
    return (
      <div className="flex h-48 items-center justify-center text-slate-400">
        <Loader2 className="h-6 w-6 animate-spin" />
      </div>
    );
  }

  const profile = settings.search_profile;
  const llm = settings.llm_config;

  const setProfile = (patch: Partial<SearchProfile>) => {
    setSettings((prev) =>
      prev ? { ...prev, search_profile: { ...prev.search_profile, ...patch } } : prev
    );
  };

  const setLlm = (patch: Partial<LlmConfig>) => {
    setSettings((prev) =>
      prev ? { ...prev, llm_config: { ...prev.llm_config, ...patch } } : prev
    );
  };

  const saveSearchRules = async () => {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const clean = (values: string[]) => values.map(s => s.trim()).filter(Boolean);
      const { candidate_summary, candidate_skills, target_roles, candidate_name, ...rules } = profile;
      await api.updateSearchRules({
        ...rules,
        role_include_keywords: clean(rules.role_include_keywords),
        role_exclude_keywords: clean(rules.role_exclude_keywords),
        regions: rules.regions.map(r => ({ ...r, patterns: clean(r.patterns) })),
      });
      setMessage("Matching rules saved.");
      onSettingsUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save matching rules.");
    } finally {
      setSaving(false);
    }
  };

  const resetSearchRules = async () => {
    if (!window.confirm("Reset matching rules to starter defaults?")) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const fresh = await api.resetSearchRules();
      setProfile(fresh);
      setMessage("Matching rules reset to defaults.");
      onSettingsUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reset matching rules.");
    } finally {
      setSaving(false);
    }
  };

  const resetListings = async () => {
    if (!window.confirm("Clear Job Listings, New Finds, and the seen postings cache? Future scans can rediscover roles that match your filters.")) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const { cleared } = await api.resetListings();
      setMessage(cleared
        ? `Cleared ${cleared} ${cleared === 1 ? "role" : "roles"} from Job Listings and New Finds. Seen postings cache reset.`
        : "Seen postings cache reset.");
      onSettingsUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reset Job Listings and New Finds.");
    } finally {
      setSaving(false);
    }
  };

  const saveLlm = async () => {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await api.updateLlm(settings.llm_config);
      setLlm({ ...saved, api_key: "", clear_api_key: false });
      setMessage("AI configuration saved.");
      onSettingsUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save AI settings");
    } finally {
      setSaving(false);
    }
  };

  const handleTestLlm = async () => {
    setTestingLlm(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.testLlm(settings.llm_config);
      setMessage(`AI connection succeeded: ${res.message}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connection failed");
    } finally {
      setTestingLlm(false);
    }
  };

  const updateRegion = (idx: number, patch: Partial<RegionRule>) => {
    const next = profile.regions.map((r, i) => (i === idx ? { ...r, ...patch } : r));
    setProfile({ regions: next });
  };

  const addRegion = () => {
    const id = `region_${Date.now()}`;
    setProfile({
      regions: [
        ...profile.regions,
        {
          id,
          name: "New Region",
          short_label: "New",
          patterns: [],
          max_years_early: 2,
          max_years_open: 1,
          priority_boost: 0,
          watch_note: "",
          remote_global: false,
        },
      ],
    });
  };

  const removeRegion = (idx: number) => {
    setProfile({ regions: profile.regions.filter((_, i) => i !== idx) });
  };

  const tabs = [
    { id: "rules" as const, label: "Regions & Rules", icon: SlidersHorizontal },
    { id: "listings" as const, label: "Job Listings", icon: RotateCcw },
    { id: "ai" as const, label: "AI (Optional)", icon: Sparkles },
  ];

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings</h1>

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => { setTab(t.id); setMessage(null); setError(null); }}
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                active
                  ? "bg-slate-900 text-white shadow-xs"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
      )}
      {message && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {message}
        </div>
      )}

      {tab === "listings" && (
        <section className="sheet max-w-3xl space-y-4 p-6">
          <h2>Job Listings</h2>
          <div className="flex flex-wrap items-center gap-3">
            <button className="primary" disabled={saving} onClick={resetListings}>Reset Job Listings</button>
            <a
              href={api.exportExcelUrl}
              className="inline-flex items-center gap-1.5 rounded border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export Excel (.xlsx)
            </a>
          </div>
        </section>
      )}

      {/* Regions & Filter Rules */}
      {tab === "rules" && (
        <div className="space-y-5 max-w-4xl">
          {/* Regions */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Target Regions</h2>
              <button
                onClick={addRegion}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Plus className="h-3.5 w-3.5" /> Add Region
              </button>
            </div>
            <label className="flex gap-2 text-sm">
              <input type="checkbox" checked={profile.restrict_locations}
                onChange={e => setProfile({ restrict_locations: e.target.checked })}/>
              Limit scans to these regions
            </label>
            <details open={profile.restrict_locations}>
              <summary>Manage region rules</summary>
              <div className="space-y-3">
                {profile.regions.map((reg, idx) => (
                  <div key={reg.id} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <MapPin className="h-4 w-4 text-blue-600 shrink-0" />
                      <input
                        aria-label="Region name"
                        value={reg.name}
                        onChange={(e) => updateRegion(idx, { name: e.target.value, short_label: e.target.value })}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-sm font-semibold text-slate-900"
                      />
                      <button
                        aria-label={`Remove region ${reg.name}`}
                        onClick={() => removeRegion(idx)}
                        className="ml-auto rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                    {!reg.remote_global && (
                      <div>
                        <label htmlFor={`region-keywords-${reg.id}`} className="block text-[11px] font-medium text-slate-500 mb-1">
                          Location keywords
                        </label>
                        <textarea
                          id={`region-keywords-${reg.id}`}
                          rows={2}
                          value={listToLines(reg.patterns)}
                          onChange={(e) => updateRegion(idx, { patterns: linesToList(e.target.value) })}
                          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-mono text-xs"
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </details>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-4">
            <h2 className="text-base font-semibold text-slate-900">Role Keywords</h2>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Role Include Keywords
              </label>
              <textarea
                rows={3}
                value={listToLines(profile.role_include_keywords)}
                onChange={(e) => setProfile({ role_include_keywords: linesToList(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Role Exclude Keywords
              </label>
              <textarea
                rows={3}
                value={listToLines(profile.role_exclude_keywords)}
                onChange={(e) => setProfile({ role_exclude_keywords: linesToList(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs"
              />
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                onClick={resetSearchRules}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset Defaults
              </button>
              <button
                onClick={saveSearchRules}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" /> Save Filter Rules
              </button>
            </div>
          </div>
        </div>
      )}

      {tab === "ai" && (
        <div className="max-w-3xl">
          <CandidateProfileForm profile={profile} onChange={setProfile} />
        </div>
      )}

      {/* Optional LLM Settings */}
      {tab === "ai" && (
        <div className="sheet space-y-5 p-6 max-w-3xl">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">AI Fit Summaries</h2>
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer shrink-0 ml-4">
              <input
                type="checkbox"
                checked={llm.enabled}
                onChange={(e) => setLlm({ enabled: e.target.checked })}
              />
              Enable AI
            </label>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Provider</label>
              <select
                value={llm.provider}
                onChange={(e) => {
                  const p = e.target.value as LlmConfig["provider"];
                  const defaultModels: Record<LlmConfig["provider"], string> = {
                    openai: "gpt-4o-mini",
                    anthropic: "claude-3-5-haiku-latest",
                    gemini: "gemini-2.5-flash",
                    openai_compatible: "llama3.1",
                  };
                  setLlm({
                    provider: p,
                    model: defaultModels[p],
                    base_url: p === "openai_compatible" ? "http://localhost:11434/v1" : "",
                  });
                }}
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
              >
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic (Claude)</option>
                <option value="gemini">Google Gemini</option>
                <option value="openai_compatible">OpenAI-Compatible (Ollama / OpenRouter)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Model name</label>
              <input
                value={llm.model}
                onChange={(e) => setLlm({ model: e.target.value })}
                placeholder="gpt-4o-mini, claude-3-5-haiku-latest..."
                className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-xs"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-700 mb-1">
                API Key
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="password"
                  autoComplete="off"
                  value={llm.api_key}
                  onChange={(e) => setLlm({ api_key: e.target.value, clear_api_key: false })}
                  placeholder={
                    llm.clear_api_key
                      ? "Key will be removed when you save"
                      : llm.has_api_key
                        ? "Key saved. Leave blank to keep it, or type a new one"
                        : "sk-..."
                  }
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-xs"
                />
                {llm.has_api_key && !llm.clear_api_key && (
                  <button
                    type="button"
                    onClick={() => setLlm({ api_key: "", clear_api_key: true })}
                    className="shrink-0 rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
                  >
                    Remove key
                  </button>
                )}
              </div>
              <p className="mt-1 text-[11px] text-slate-400">
                Saved keys are kept in your system keychain and are never sent back to the browser.
              </p>
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Custom Base URL
              </label>
              <input
                value={llm.base_url}
                onChange={(e) => setLlm({ base_url: e.target.value })}
                placeholder="Leave blank for provider default"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-xs"
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              onClick={handleTestLlm}
              disabled={testingLlm}
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
            >
              {testingLlm ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FlaskConical className="h-3.5 w-3.5" />}
              Test Connection
            </button>
            <button
              onClick={saveLlm}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> Save AI Settings
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
