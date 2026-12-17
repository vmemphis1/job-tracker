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
  User,
} from "lucide-react";
import { api } from "../api";
import type { AllSettings, LlmConfig, RegionRule, SearchProfile } from "../types";

interface Props {
  onSettingsUpdated: () => void;
}

function linesToList(text: string): string[] {
  return text
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function listToLines(items: string[]): string {
  return items.join(", ");
}

export function SettingsPage({ onSettingsUpdated }: Props) {
  const [settings, setSettings] = useState<AllSettings | null>(null);
  const [tab, setTab] = useState<"profile" | "rules" | "ai">("profile");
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

  const saveProfile = async () => {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      await api.updateProfile(settings.search_profile);
      setMessage("Search profile & matching rules saved.");
      onSettingsUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  const resetProfile = async () => {
    if (!window.confirm("Reset search profile and rules back to starter defaults?")) return;
    setSaving(true);
    try {
      const fresh = await api.resetProfile();
      setSettings((prev) => (prev ? { ...prev, search_profile: fresh } : prev));
      setMessage("Search profile reset to defaults.");
      onSettingsUpdated();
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
    { id: "profile" as const, label: "Profile", icon: User },
    { id: "rules" as const, label: "Regions & Rules", icon: SlidersHorizontal },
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

      {/* Candidate Profile */}
      {tab === "profile" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-5 max-w-3xl">
          <h2 className="text-base font-semibold text-slate-900">Candidate Profile</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Display Name (optional)</label>
              <input
                value={profile.candidate_name}
                onChange={(e) => setProfile({ candidate_name: e.target.value })}
                placeholder="Your name"
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Candidate Summary (degrees, work rights/visas, experience, goals)
              </label>
              <textarea
                rows={4}
                value={profile.candidate_summary}
                onChange={(e) => setProfile({ candidate_summary: e.target.value })}
                placeholder="e.g. Early-career software engineer looking for backend, full-stack, or ML roles..."
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Key Skills (comma-separated)
              </label>
              <input
                value={listToLines(profile.candidate_skills)}
                onChange={(e) => setProfile({ candidate_skills: linesToList(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Target Roles (comma-separated)
              </label>
              <input
                value={listToLines(profile.target_roles)}
                onChange={(e) => setProfile({ target_roles: linesToList(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex items-center justify-between pt-2">
            <a
              href={api.exportExcelUrl}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export Excel (.xlsx)
            </a>
            <button
              onClick={saveProfile}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> Save Profile
            </button>
          </div>
        </div>
      )}

      {/* Regions & Filter Rules */}
      {tab === "rules" && (
        <div className="space-y-5 max-w-4xl">
          {/* Regions */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Target Regions & Experience Thresholds</h2>
              <button
                onClick={addRegion}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Plus className="h-3.5 w-3.5" /> Add Region
              </button>
            </div>
            <div className="space-y-3">
              {profile.regions.map((reg, idx) => (
                <div key={reg.id} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <MapPin className="h-4 w-4 text-blue-600 shrink-0" />
                    <input
                      value={reg.name}
                      onChange={(e) => updateRegion(idx, { name: e.target.value, short_label: e.target.value })}
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-sm font-semibold text-slate-900"
                    />
                    <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={reg.remote_global}
                        onChange={(e) => updateRegion(idx, { remote_global: e.target.checked })}
                      />
                      Global remote matcher
                    </label>
                    <div className="ml-auto flex items-center gap-2 text-xs">
                      <span className="text-slate-500">Max yrs (early):</span>
                      <input
                        type="number"
                        min={0}
                        max={15}
                        value={reg.max_years_early}
                        onChange={(e) => updateRegion(idx, { max_years_early: Number(e.target.value) })}
                        className="w-14 rounded-lg border border-slate-200 bg-white px-2 py-1 text-center tabular-nums"
                      />
                      <span className="text-slate-500">Max yrs (open):</span>
                      <input
                        type="number"
                        min={0}
                        max={15}
                        value={reg.max_years_open}
                        onChange={(e) => updateRegion(idx, { max_years_open: Number(e.target.value) })}
                        className="w-14 rounded-lg border border-slate-200 bg-white px-2 py-1 text-center tabular-nums"
                      />
                      <span className="text-slate-500">Score boost:</span>
                      <input
                        type="number"
                        min={-2}
                        max={3}
                        value={reg.priority_boost}
                        onChange={(e) => updateRegion(idx, { priority_boost: Number(e.target.value) })}
                        className="w-14 rounded-lg border border-slate-200 bg-white px-2 py-1 text-center tabular-nums"
                      />
                      <button
                        onClick={() => removeRegion(idx)}
                        className="rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                  {!reg.remote_global && (
                    <div>
                      <label className="block text-[11px] font-medium text-slate-500 mb-1">
                        Location keywords / regex patterns (comma-separated)
                      </label>
                      <textarea
                        rows={2}
                        value={listToLines(reg.patterns)}
                        onChange={(e) => updateRegion(idx, { patterns: linesToList(e.target.value) })}
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-mono text-xs"
                      />
                    </div>
                  )}
                  <div>
                    <label className="block text-[11px] font-medium text-slate-500 mb-1">
                      Automatic watch-out note (optional, e.g. visa reminder)
                    </label>
                    <input
                      value={reg.watch_note}
                      onChange={(e) => updateRegion(idx, { watch_note: e.target.value })}
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1 text-xs"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Role & Employer Filters */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-4">
            <h2 className="text-base font-semibold text-slate-900">Title, Seniority & Employer Filters</h2>
            <div className="grid grid-cols-2 gap-3 text-xs text-slate-700 sm:grid-cols-4">
              <label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={profile.exclude_senior_titles}
                  onChange={(e) => setProfile({ exclude_senior_titles: e.target.checked })}
                />
                Exclude senior titles
              </label>
              <label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={profile.exclude_internships}
                  onChange={(e) => setProfile({ exclude_internships: e.target.checked })}
                />
                Exclude internships
              </label>
              <label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={profile.exclude_phd_required}
                  onChange={(e) => setProfile({ exclude_phd_required: e.target.checked })}
                />
                Exclude PhD-required
              </label>
              <label className="flex items-center gap-2 rounded-xl border border-slate-200 p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={profile.exclude_later_grad_programs}
                  onChange={(e) => setProfile({ exclude_later_grad_programs: e.target.checked })}
                />
                Exclude penultimate/2028+
              </label>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Role Include Keywords (title must match at least one)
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
                Role Exclude Keywords (titles matching these are skipped)
              </label>
              <textarea
                rows={3}
                value={listToLines(profile.role_exclude_keywords)}
                onChange={(e) => setProfile({ role_exclude_keywords: linesToList(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs"
              />
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Top Priority Sectors (+1 score boost)
                </label>
                <input
                  value={listToLines(profile.top_sectors)}
                  onChange={(e) => setProfile({ top_sectors: linesToList(e.target.value) })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Excluded Employers (never flagged or added)
                </label>
                <input
                  value={listToLines(profile.excluded_employers)}
                  onChange={(e) => setProfile({ excluded_employers: linesToList(e.target.value) })}
                  placeholder="e.g. Company A, Company B"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                onClick={resetProfile}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset Defaults
              </button>
              <button
                onClick={saveProfile}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" /> Save Filter Rules
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Optional LLM Settings */}
      {tab === "ai" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs space-y-5 max-w-2xl">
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
                API Key <span className="text-slate-400 font-normal">(or set OPENAI_API_KEY / ANTHROPIC_API_KEY / GEMINI_API_KEY in env)</span>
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
                Custom Base URL <span className="text-slate-400 font-normal">(optional; e.g. http://localhost:11434/v1 for Ollama)</span>
              </label>
              <input
                value={llm.base_url}
                onChange={(e) => setLlm({ base_url: e.target.value })}
                placeholder="Leave blank for provider default"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-xs"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={llm.auto_assess_new_finds}
              onChange={(e) => setLlm({ auto_assess_new_finds: e.target.checked })}
            />
            Automatically run AI fit assessment on newly flagged roles during scans
          </label>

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
