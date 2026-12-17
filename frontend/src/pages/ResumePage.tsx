import { RotateCcw } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../api";

export function ResumePage() {
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.checkResume>>>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const comparison = result?.comparison;
  const hasExtracts = Boolean(result?.text || comparison?.reports.length);

  return (
    <section className="space-y-5">
      <header className="flex items-center justify-between gap-4">
        <h1 ref={heading} tabIndex={-1}>
          Resume check
        </h1>
        {result && (
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            onClick={() => {
              setResult(undefined);
              setError("");
              heading.current?.focus();
            }}
          >
            <RotateCcw size={14} aria-hidden="true" /> Reset
          </button>
        )}
      </header>
      {!result && (
        <form
          className="sheet max-w-xl space-y-5 p-6"
          hidden={busy}
          onChange={() => setError("")}
          onSubmit={async (e) => {
            e.preventDefault();
            const body = new FormData(e.currentTarget);
            setError("");
            setBusy(true);
            try {
              setResult(await api.checkResume(body));
              heading.current?.focus();
            } catch (err) {
              setError(err instanceof Error ? err.message : String(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <label className="block">
            Resume · PDF, DOCX or TXT, up to 5 MB
            <input
              className="block mt-3 file:border file:p-2 file:mr-3 max-w-full"
              name="file"
              type="file"
              required
              accept=".pdf,.docx,.txt"
              disabled={busy}
            />
          </label>
          <button className="primary" disabled={busy}>
            Check Resume
          </button>
          {error && (
            <p role="alert" className="text-red-800">
              {error}
            </p>
          )}
        </form>
      )}
      {busy && (
        <p role="status" className="sheet p-6">
          Checking Resume…
        </p>
      )}
      {result && (
        <section className="sheet space-y-4 p-4 sm:p-6" aria-labelledby="resume-readability">
          <h2 id="resume-readability">ATS readability</h2>
          {comparison && comparison.agreement !== "agree" && (
            <div
              role="status"
              className="space-y-2 border border-amber-200 bg-amber-50 p-3 text-amber-900"
            >
              {comparison.agreement === "incomplete" && <p>The three-way PDF check is incomplete.</p>}
              {comparison.reports.length > 0 && (
                <p>The parsers returned different text or reading order. Review the extracts below.</p>
              )}
              {Object.entries(comparison.errors).map(([name, reason]) => (
                <p key={name}>
                  {name} · {reason}
                </p>
              ))}
            </div>
          )}
          {hasExtracts ? (
            <ul className="grid gap-x-6 gap-y-5 sm:grid-cols-2 xl:grid-cols-3">
              {Object.entries(result.checks).map(([section, detected]) => {
                const missed = comparison?.reports.filter((report) => !report.checks[section]) ?? [];
                const findings = result.findings?.[section] ?? [];
                return (
                  <li className="min-w-0 space-y-2 border-t border-slate-200 pt-3" key={section}>
                    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-sm">
                      <span className="font-medium text-slate-900">{section}</span>
                      <strong className={detected ? "text-emerald-800" : "text-amber-900"}>
                        {detected
                          ? comparison?.agreement === "incomplete"
                            ? "Detected in available extracts"
                            : "Detected"
                          : "Needs review"}
                      </strong>
                    </div>
                    {findings.length > 0 && (
                      <ul className="w-full space-y-1 text-sm text-slate-700 [overflow-wrap:anywhere]">
                        {findings.map((value) => (
                          <li key={value}>{value}</li>
                        ))}
                      </ul>
                    )}
                    {!detected && (
                      <p className="text-sm text-amber-900">
                        {missed.length
                          ? "Not detected by " + missed.map((report) => report.name).join(", ")
                          : section === "Readable text"
                            ? "Fewer than 50 words were extracted."
                            : "Not detected in the extracted text."}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-amber-900">No text was extracted. Try a file with selectable text.</p>
          )}
        </section>
      )}
      {result && hasExtracts && (
        <section className="sheet space-y-4 p-4 sm:p-6" aria-labelledby="resume-extracted-text">
          <h2 id="resume-extracted-text">Extracted Resume text</h2>
          {result.text && (
            <pre className="whitespace-pre-wrap text-sm/relaxed [overflow-wrap:anywhere] sm:text-base/relaxed">
              {result.text}
            </pre>
          )}
          {comparison?.reports.map((report) => (
            <details key={report.name} className="border-b pb-2">
              <summary>
                {report.name} · {report.words} words
              </summary>
              <pre className="mt-3 whitespace-pre-wrap text-sm/relaxed [overflow-wrap:anywhere] sm:text-base/relaxed">
                {report.text}
              </pre>
            </details>
          ))}
        </section>
      )}
    </section>
  );
}
