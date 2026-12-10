"use client";

import Link from "next/link";
import { useState, useTransition } from "react";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Upload, XCircle } from "lucide-react";
import { importBeneficiaries, previewBeneficiaryImport, type ImportCommitResult } from "@/app/actions";
import { IMPORT_FIELDS, type ImportFieldKey, type PreviewRow } from "@/lib/import-beneficiaries";

type ProgramOpt = { id: number; name: string; minAge: number | null; maxAge: number | null };

export function ImportForm({ programs }: { programs: ProgramOpt[] }) {
  const [fileName, setFileName] = useState<string | null>(null);
  const [headers, setHeaders] = useState<string[]>([]);
  const [rawRows, setRawRows] = useState<Record<string, string>[]>([]);
  const [mapping, setMapping] = useState<Record<ImportFieldKey, string>>({} as Record<ImportFieldKey, string>);
  const [defaultProgramId, setDefaultProgramId] = useState<number | undefined>(undefined);
  const [preview, setPreview] = useState<PreviewRow[] | null>(null);
  const [skipDuplicates, setSkipDuplicates] = useState(true);
  const [filter, setFilter] = useState<"all" | "ready" | "duplicate" | "error">("all");
  const [parseError, setParseError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<ImportCommitResult | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [pendingPreview, startPreview] = useTransition();
  const [pendingCommit, startCommit] = useTransition();

  async function runPreview(
    rows: Record<string, string>[],
    nextMapping: Record<ImportFieldKey, string>,
    nextDefaultProgramId: number | undefined,
  ) {
    startPreview(async () => {
      try {
        const res = await previewBeneficiaryImport({
          rows,
          mapping: nextMapping,
          defaultProgramId: nextDefaultProgramId,
        });
        setPreview(res);
      } catch (err) {
        setParseError(err instanceof Error ? err.message : "Failed to validate rows.");
      }
    });
  }

  async function handleFile(file: File) {
    setParseError(null);
    setResult(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.set("file", file);
      const res = await fetch("/api/beneficiaries/import", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        setParseError(data.error ?? "Could not read the uploaded file.");
        return;
      }
      setFileName(data.fileName);
      setHeaders(data.headers);
      setRawRows(data.rows);
      setMapping(data.suggestedMapping);
      setFilter("all");
      await runPreview(data.rows, data.suggestedMapping, defaultProgramId);
    } catch {
      setParseError("Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  }

  function updateMapping(key: ImportFieldKey, col: string) {
    const next = { ...mapping, [key]: col };
    setMapping(next);
    if (rawRows.length) void runPreview(rawRows, next, defaultProgramId);
  }

  function updateDefaultProgram(val: string) {
    const nextId = val ? Number(val) : undefined;
    setDefaultProgramId(nextId);
    if (rawRows.length) void runPreview(rawRows, mapping, nextId);
  }

  function resetAll() {
    setFileName(null);
    setHeaders([]);
    setRawRows([]);
    setPreview(null);
    setResult(null);
    setParseError(null);
    setFilter("all");
  }

  function handleImport() {
    if (!rawRows.length) return;
    setParseError(null);
    startCommit(async () => {
      try {
        const res = await importBeneficiaries({
          rows: rawRows,
          mapping,
          defaultProgramId,
          skipDuplicates,
        });
        setResult(res);
      } catch (err) {
        setParseError(err instanceof Error ? err.message : "Import failed.");
      }
    });
  }

  const readyCount = preview ? preview.filter((r) => r.errors.length === 0 && !r.duplicate).length : 0;
  const dupCount = preview ? preview.filter((r) => r.errors.length === 0 && r.duplicate).length : 0;
  const errorCount = preview ? preview.filter((r) => r.errors.length > 0).length : 0;
  const importableCount = skipDuplicates ? readyCount : readyCount + dupCount;

  const visibleRows = (preview ?? []).filter((r) => {
    if (filter === "ready") return r.errors.length === 0 && !r.duplicate;
    if (filter === "duplicate") return r.errors.length === 0 && Boolean(r.duplicate);
    if (filter === "error") return r.errors.length > 0;
    return true;
  });

  if (result) {
    return (
      <section className="card p-6">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 shrink-0 text-emerald-600" size={22} />
          <div className="space-y-2">
            <h2 className="text-base font-semibold">Import complete</h2>
            <p className="text-sm text-muted">
              Processed <span className="font-medium text-slate-900">{fileName}</span>. Permanent Nirmaan IDs have been issued for all newly registered beneficiaries.
            </p>
            <div className="flex flex-wrap gap-3 pt-1 text-sm">
              <span className="rounded-lg bg-emerald-50 px-3 py-1.5 font-medium text-emerald-800">
                {result.imported} imported
              </span>
              {result.skippedDuplicates > 0 && (
                <span className="rounded-lg bg-amber-50 px-3 py-1.5 font-medium text-amber-800">
                  {result.skippedDuplicates} duplicates skipped
                </span>
              )}
              {result.failed > 0 && (
                <span className="rounded-lg bg-red-50 px-3 py-1.5 font-medium text-red-800">
                  {result.failed} rows had errors
                </span>
              )}
            </div>
            <div className="flex flex-wrap gap-2 pt-3">
              <Link href="/beneficiaries" className="btn-primary">View beneficiaries</Link>
              <button type="button" onClick={resetAll} className="btn-secondary">Import another file</button>
            </div>
          </div>
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      {/* Step 1: Upload & templates */}
      <section className="card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold">1. Upload Excel or CSV file</h2>
            <p className="mt-1 text-xs text-muted">
              Supports <span className="font-mono">.xlsx</span>, <span className="font-mono">.xls</span>, and <span className="font-mono">.csv</span> up to 1,000 rows (5 MB max). District names are automatically normalized.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a href="/api/beneficiaries/import?format=xlsx" className="btn-secondary text-xs">
              <Download size={14} /> Excel template (.xlsx)
            </a>
            <a href="/api/beneficiaries/import?format=csv" className="btn-secondary text-xs">
              <Download size={14} /> CSV template (.csv)
            </a>
          </div>
        </div>

        <label
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const f = e.dataTransfer.files?.[0];
            if (f) void handleFile(f);
          }}
          className={`mt-4 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition ${
            dragOver ? "border-brand-600 bg-brand-50/40" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50/50"
          }`}
        >
          <input
            type="file"
            accept=".xlsx,.xls,.csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleFile(f);
              e.target.value = "";
            }}
          />
          {uploading ? (
            <p className="text-sm font-medium text-brand-700">Reading spreadsheet…</p>
          ) : fileName ? (
            <div className="flex items-center gap-2 text-sm font-medium text-slate-800">
              <FileSpreadsheet size={18} className="text-brand-700" />
              <span>{fileName}</span>
              <span className="text-xs font-normal text-muted">({rawRows.length} rows) · Click or drop to replace</span>
            </div>
          ) : (
            <>
              <Upload size={22} className="text-muted" />
              <p className="mt-2 text-sm font-medium">Click to choose a file or drag and drop it here</p>
              <p className="mt-1 text-xs text-muted">Columns can be mapped in the next step if your headers differ from the template</p>
            </>
          )}
        </label>

        {parseError && (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <XCircle size={16} className="shrink-0" />
            <span>{parseError}</span>
          </div>
        )}
      </section>

      {/* Step 2: Column mapping & default program */}
      {headers.length > 0 && (
        <section className="card p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold">2. Map spreadsheet columns</h2>
              <p className="mt-0.5 text-xs text-muted">Matching headers are mapped automatically. Adjust any column below if needed.</p>
            </div>
            <div className="w-full sm:w-72">
              <label htmlFor="defaultProgramId" className="label">Default first program (if not in file)</label>
              <select
                id="defaultProgramId"
                value={defaultProgramId ?? ""}
                onChange={(e) => updateDefaultProgram(e.target.value)}
                className="input"
              >
                <option value="">Don&apos;t enroll by default</option>
                {programs.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}{p.minAge != null ? ` (ages ${p.minAge}–${p.maxAge ?? "+"})` : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {IMPORT_FIELDS.map((f) => (
              <div key={f.key}>
                <label htmlFor={`map-${f.key}`} className="label">
                  {f.label} {f.required && <span className="text-red-600">*</span>}
                </label>
                <select
                  id={`map-${f.key}`}
                  value={mapping[f.key] ?? ""}
                  onChange={(e) => updateMapping(f.key, e.target.value)}
                  className="input"
                >
                  <option value="">— Not mapped —</option>
                  {headers.map((h) => (
                    <option key={h} value={h}>{h}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Step 3: Validation preview */}
      {preview && (
        <section className="card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold mr-2">3. Preview &amp; validation</h2>
              <button
                type="button"
                onClick={() => setFilter("all")}
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${filter === "all" ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"}`}
              >
                All ({preview.length})
              </button>
              <button
                type="button"
                onClick={() => setFilter("ready")}
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${filter === "ready" ? "bg-emerald-700 text-white" : "bg-emerald-50 text-emerald-700"}`}
              >
                Ready ({readyCount})
              </button>
              <button
                type="button"
                onClick={() => setFilter("duplicate")}
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${filter === "duplicate" ? "bg-amber-700 text-white" : "bg-amber-50 text-amber-800"}`}
              >
                Duplicates ({dupCount})
              </button>
              <button
                type="button"
                onClick={() => setFilter("error")}
                className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${filter === "error" ? "bg-red-700 text-white" : "bg-red-50 text-red-700"}`}
              >
                Errors ({errorCount})
              </button>
            </div>

            {dupCount > 0 && (
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={skipDuplicates}
                  onChange={(e) => setSkipDuplicates(e.target.checked)}
                  className="size-4 accent-brand-700"
                />
                Skip possible duplicates (recommended)
              </label>
            )}
          </div>

          {pendingPreview ? (
            <div className="p-8 text-center text-sm text-muted">Validating rows and checking for duplicates…</div>
          ) : (
            <div className="max-h-[420px] overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 text-muted">
                  <tr className="border-b border-line">
                    <th className="px-4 py-2.5 font-medium">Row</th>
                    <th className="px-4 py-2.5 font-medium">Name</th>
                    <th className="px-4 py-2.5 font-medium">Gender</th>
                    <th className="px-4 py-2.5 font-medium">DOB</th>
                    <th className="px-4 py-2.5 font-medium">Mobile</th>
                    <th className="px-4 py-2.5 font-medium">District</th>
                    <th className="px-4 py-2.5 font-medium">Program</th>
                    <th className="px-4 py-2.5 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {visibleRows.map((r) => (
                    <tr key={r.rowNumber} className="hover:bg-slate-50/60">
                      <td className="px-4 py-2.5 font-mono text-muted">{r.rowNumber}</td>
                      <td className="px-4 py-2.5 font-medium">{r.data.firstName} {r.data.lastName}</td>
                      <td className="px-4 py-2.5 capitalize">{r.data.gender || "—"}</td>
                      <td className="px-4 py-2.5 font-mono">{r.data.dateOfBirth || "—"}</td>
                      <td className="px-4 py-2.5 font-mono">{r.data.phone ?? "—"}</td>
                      <td className="px-4 py-2.5">{r.data.district || "—"}</td>
                      <td className="px-4 py-2.5">{r.data.programLabel ?? "—"}</td>
                      <td className="px-4 py-2.5">
                        {r.errors.length > 0 ? (
                          <span className="inline-flex items-center gap-1 text-red-700">
                            <XCircle size={13} className="shrink-0" />
                            {r.errors.join("; ")}
                          </span>
                        ) : r.duplicate ? (
                          <span className="inline-flex items-center gap-1 text-amber-800">
                            <AlertTriangle size={13} className="shrink-0" />
                            {r.duplicate.reason} ({r.duplicate.id > 0 ? (
                              <Link href={`/beneficiaries/${r.duplicate.id}`} className="underline" target="_blank">
                                {r.duplicate.uid}
                              </Link>
                            ) : r.duplicate.uid})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-emerald-700">
                            <CheckCircle2 size={13} className="shrink-0" />
                            Ready
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                  {visibleRows.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-4 py-8 text-center text-muted">No rows match this filter.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Actions */}
      <div className="flex justify-end gap-2">
        <Link href="/beneficiaries" className="btn-secondary">Cancel</Link>
        <button
          type="button"
          onClick={handleImport}
          disabled={!preview || pendingPreview || pendingCommit || importableCount === 0}
          className="btn-primary"
        >
          {pendingCommit
            ? "Importing…"
            : preview
              ? `Import ${importableCount} ${importableCount === 1 ? "beneficiary" : "beneficiaries"}`
              : "Import beneficiaries"}
        </button>
      </div>
    </div>
  );
}
