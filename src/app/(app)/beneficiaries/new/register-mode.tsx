"use client";

import { useState } from "react";
import { FileSpreadsheet, UserPlus } from "lucide-react";
import { RegisterForm } from "./register-form";
import { ImportForm } from "./import-form";

type ProgramOpt = { id: number; name: string; minAge: number | null; maxAge: number | null };

export function RegisterMode({ programs, initialMode = "manual" }: { programs: ProgramOpt[]; initialMode?: "manual" | "import" }) {
  const [mode, setMode] = useState<"manual" | "import">(initialMode);

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2">
        <button
          type="button"
          onClick={() => setMode("manual")}
          className={`flex items-start gap-3 rounded-xl border p-4 text-left transition ${
            mode === "manual"
              ? "border-brand-700 bg-brand-50/40 ring-1 ring-brand-700"
              : "border-line bg-white hover:border-slate-300"
          }`}
        >
          <div className={`rounded-lg p-2 ${mode === "manual" ? "bg-brand-700 text-white" : "bg-slate-100 text-slate-600"}`}>
            <UserPlus size={18} />
          </div>
          <div>
            <div className="text-sm font-semibold">Enter details manually</div>
            <div className="mt-0.5 text-xs text-muted">Register one beneficiary at a time with instant duplicate checks.</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setMode("import")}
          className={`flex items-start gap-3 rounded-xl border p-4 text-left transition ${
            mode === "import"
              ? "border-brand-700 bg-brand-50/40 ring-1 ring-brand-700"
              : "border-line bg-white hover:border-slate-300"
          }`}
        >
          <div className={`rounded-lg p-2 ${mode === "import" ? "bg-brand-700 text-white" : "bg-slate-100 text-slate-600"}`}>
            <FileSpreadsheet size={18} />
          </div>
          <div>
            <div className="text-sm font-semibold">Import from Excel / CSV file</div>
            <div className="mt-0.5 text-xs text-muted">Upload a spreadsheet, map columns, preview errors/duplicates, and bulk-register.</div>
          </div>
        </button>
      </div>

      {mode === "manual" ? <RegisterForm programs={programs} /> : <ImportForm programs={programs} />}
    </div>
  );
}
