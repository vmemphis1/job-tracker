import React, { useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, Loader2, Upload, X } from "lucide-react";
import { api } from "../api";
import type { ExcelImportResult } from "../types";

interface Props {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
}

export function ExcelModal({ open, onClose, onImported }: Props) {
  const [overwrite, setOverwrite] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ExcelImportResult | null>(null);
  const [seenMsg, setSeenMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleExcelUpload = async (file: File) => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.importExcel(file, overwrite);
      setResult(res);
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Excel import failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSeenUpload = async (file: File) => {
    setBusy(true);
    setError(null);
    setSeenMsg(null);
    try {
      const res = await api.importSeenFile("job", file);
      setSeenMsg(`Imported ${res.imported} new seen keys (${res.total_in_file} in file).`);
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import seen keys");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[1px]" onClick={onClose}>
      <div
        className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
              <FileSpreadsheet className="h-5 w-5" />
            </div>
            <h3 className="text-base font-semibold text-slate-900">Import Excel</h3>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-5 p-6">
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
              {error}
            </div>
          )}

          {/* Import .xlsx */}
          <div className="rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-900">Import Workbook (.xlsx)</h4>
              <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer">
                <input
                  type="checkbox"
                  checked={overwrite}
                  onChange={(e) => setOverwrite(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Overwrite existing
              </label>
            </div>
            <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/70 px-4 py-6 text-center transition hover:border-blue-400 hover:bg-blue-50/30">
              {busy ? (
                <Loader2 className="h-6 w-6 animate-spin text-blue-600" />
              ) : (
                <Upload className="h-6 w-6 text-slate-400" />
              )}
              <span className="text-xs font-medium text-slate-700">
                {busy ? "Importing workbook..." : "Click to choose .xlsx workbook"}
              </span>
              <input
                type="file"
                accept=".xlsx,.xlsm"
                className="hidden"
                disabled={busy}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleExcelUpload(f);
                  e.target.value = "";
                }}
              />
            </label>

            {result && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 space-y-1">
                <div className="flex items-center gap-1.5 font-semibold">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Imported {result.sheets_processed.length} sheets ({result.sheets_processed.join(", ")})
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 text-emerald-800 pt-1">
                  <span>Jobs added: {result.jobs_added}</span>
                  <span>New finds added: {result.new_finds_added}</span>
                  <span>Watchlist added: {result.watchlist_added}</span>
                  <span>Updated: {result.jobs_updated}</span>
                  <span>Skipped duplicates: {result.jobs_skipped + result.watchlist_skipped}</span>
                </div>
              </div>
            )}
          </div>

          {/* Optional seen_jobs.json */}
          <div className="rounded-xl border border-slate-200 p-4 space-y-2.5">
            <h4 className="text-sm font-semibold text-slate-900">Import Scanner History (optional)</h4>
            <div className="flex flex-wrap gap-2">
              <label className="cursor-pointer rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
                Upload seen_jobs.json
                <input
                  type="file"
                  accept=".json"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleSeenUpload(f);
                    e.target.value = "";
                  }}
                />
              </label>
            </div>
            {seenMsg && <p className="text-xs font-medium text-emerald-700">{seenMsg}</p>}
          </div>

          {/* Export */}
          <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <h4 className="text-sm font-semibold text-slate-900">Export Backup (.xlsx)</h4>
            <a
              href={api.exportExcelUrl}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Download .xlsx
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
