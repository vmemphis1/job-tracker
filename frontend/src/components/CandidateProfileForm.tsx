import { Save } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { CandidateProfile } from "../types";

interface Props {
  profile: CandidateProfile;
  onChange: (profile: Partial<CandidateProfile>) => void;
}

function cleanList(items: string[]): string[] {
  return items.flatMap((item) => item.split(",")).map((item) => item.trim()).filter(Boolean);
}

export function CandidateProfileForm({ profile, onChange }: Props) {
  const [file, setFile] = useState<File>();
  const [pending, setPending] = useState<"import" | "save">();
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  const importResume = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file || pending) return;
    const form = event.currentTarget;
    setPending("import");
    setError("");
    setStatus("");
    try {
      const { profile: draft, review_extraction } = await api.draftCandidateProfile(file);
      if (!draft.candidate_summary && !draft.candidate_skills.length && !draft.target_roles.length) {
        setError("No profile fields could be filled from this Resume. You can enter them below.");
        return;
      }
      const updates: Partial<CandidateProfile> = {};
      if (draft.candidate_summary) updates.candidate_summary = draft.candidate_summary;
      if (draft.candidate_skills.length) updates.candidate_skills = draft.candidate_skills;
      if (draft.target_roles.length) updates.target_roles = draft.target_roles;
      onChange(updates);
      form.reset();
      setFile(undefined);
      setStatus(review_extraction
        ? "PDF extraction could only be partly verified. Review the draft before saving."
        : "Review the draft before saving.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read the Resume.");
    } finally {
      setPending(undefined);
    }
  };

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending) return;
    setPending("save");
    setError("");
    setStatus("");
    try {
      const saved = await api.saveCandidateProfile({
        candidate_summary: profile.candidate_summary.trim(),
        candidate_skills: cleanList(profile.candidate_skills),
        target_roles: cleanList(profile.target_roles),
      });
      onChange(saved);
      setStatus("Candidate Profile saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the Candidate Profile.");
    } finally {
      setPending(undefined);
    }
  };

  const fieldClass = "mt-1 block w-full rounded border border-slate-200 px-3 py-2 text-sm";

  return (
    <section className="sheet space-y-5 p-6" aria-labelledby="candidate-profile-title">
      <div className="space-y-1">
        <h2 id="candidate-profile-title">Candidate Profile</h2>
        <p className="text-sm text-slate-600">Used only for AI fit assessments.</p>
      </div>
      <form onSubmit={importResume} className="space-y-3 border-b border-slate-200 pb-5">
        <label className="block text-sm">
          Resume · PDF, DOCX or TXT, up to 5 MB
          <input
            type="file"
            accept=".pdf,.docx,.txt"
            disabled={Boolean(pending)}
            onChange={(event) => {
              setFile(event.target.files?.[0]);
              setError("");
            }}
            className="mt-2 block max-w-full file:mr-3 file:rounded file:border file:border-slate-300 file:px-3 file:py-2"
          />
        </label>
        <button disabled={!file || Boolean(pending)} className="rounded border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">
          {pending === "import" ? "Reading Resume…" : "Fill from Resume"}
        </button>
      </form>
      {error && <p role="alert" className="text-sm text-rose-700">{error}</p>}
      {status && <p role="status" className="text-sm text-slate-700">{status}</p>}
      <form onSubmit={save}>
        <fieldset disabled={Boolean(pending)} className="space-y-4">
          <div>
            <label htmlFor="candidate-summary" className="block text-sm">Summary</label>
            <textarea
              id="candidate-summary"
              rows={4}
              value={profile.candidate_summary}
              onChange={(event) => onChange({ candidate_summary: event.target.value })}
              className={fieldClass}
            />
          </div>
          <div>
            <label htmlFor="candidate-skills" className="block text-sm">
              Key Skills <span className="text-slate-500">(one per line or comma-separated)</span>
            </label>
            <textarea
              id="candidate-skills"
              rows={3}
              value={profile.candidate_skills.join("\n")}
              onChange={(event) => onChange({ candidate_skills: event.target.value.split("\n") })}
              className={fieldClass}
            />
          </div>
          <div>
            <label htmlFor="candidate-target-roles" className="block text-sm">
              Target Roles <span className="text-slate-500">(one per line or comma-separated)</span>
            </label>
            <textarea
              id="candidate-target-roles"
              rows={2}
              value={profile.target_roles.join("\n")}
              onChange={(event) => onChange({ target_roles: event.target.value.split("\n") })}
              className={fieldClass}
            />
          </div>
          <button className="primary text-sm">
            <Save size={14} aria-hidden="true" /> Save Candidate Profile
          </button>
        </fieldset>
      </form>
    </section>
  );
}
