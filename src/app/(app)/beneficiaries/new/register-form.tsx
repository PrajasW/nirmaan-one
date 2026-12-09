"use client";

import Link from "next/link";
import { useActionState } from "react";
import { AlertTriangle } from "lucide-react";
import { registerBeneficiary, type RegisterState } from "@/app/actions";

const EDUCATION = ["Class 5", "Class 6", "Class 7", "Class 8", "Class 9", "Class 10", "Class 12", "Intermediate", "ITI", "Diploma", "B.A", "B.Com", "B.Sc", "B.Tech", "Postgraduate", "Other"];
const STATES = ["Telangana", "Andhra Pradesh", "Maharashtra", "Karnataka", "Tamil Nadu", "Other"];

function Field({ label, name, error, children }: { label: string; name: string; error?: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={name} className="label">{label}</label>
      {children}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}

export function RegisterForm({ programs }: { programs: { id: number; name: string; minAge: number | null; maxAge: number | null }[] }) {
  const [state, action, pending] = useActionState<RegisterState, FormData>(registerBeneficiary, {});
  const v = state.values ?? {};
  const e = state.errors ?? {};

  return (
    <form action={action} className="space-y-6">
      {state.duplicates && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-5">
          <div className="flex items-center gap-2 font-semibold text-amber-900">
            <AlertTriangle size={18} /> Possible existing record
          </div>
          <p className="mt-1 text-sm text-amber-900/80">
            To avoid fragmented records, check whether this person is already registered. If so, open their profile and enroll them there.
          </p>
          <ul className="mt-3 space-y-2">
            {state.duplicates.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-3 rounded-lg bg-white px-3 py-2 text-sm">
                <span className="font-mono text-xs">{d.uid}</span>
                <span className="font-medium">{d.first_name} {d.last_name}</span>
                <span className="text-muted">DOB {d.date_of_birth} · {d.district}</span>
                <span className="rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-900">{d.reason}</span>
                <Link href={`/beneficiaries/${d.id}`} className="ml-auto text-xs font-medium text-brand-700 hover:underline">Open profile →</Link>
              </li>
            ))}
          </ul>
          <label className="mt-4 flex items-center gap-2 text-sm text-amber-900">
            <input type="checkbox" name="confirmNew" value="yes" className="size-4 accent-brand-700" />
            This is a different person — create a new record anyway
          </label>
        </div>
      )}

      <section className="card p-6">
        <h2 className="mb-4 text-sm font-semibold">Personal details</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="First name *" name="firstName" error={e.firstName}><input id="firstName" name="firstName" defaultValue={v.firstName} className="input" /></Field>
          <Field label="Last name *" name="lastName" error={e.lastName}><input id="lastName" name="lastName" defaultValue={v.lastName} className="input" /></Field>
          <Field label="Gender *" name="gender" error={e.gender}>
            <select id="gender" name="gender" defaultValue={v.gender ?? ""} className="input">
              <option value="" disabled>Select…</option>
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </Field>
          <Field label="Date of birth *" name="dateOfBirth" error={e.dateOfBirth}><input id="dateOfBirth" type="date" name="dateOfBirth" defaultValue={v.dateOfBirth} className="input" /></Field>
          <Field label="Mobile number" name="phone" error={e.phone}><input id="phone" name="phone" inputMode="numeric" maxLength={10} placeholder="10 digits" defaultValue={v.phone} className="input" /></Field>
          <Field label="Email" name="email" error={e.email}><input id="email" type="email" name="email" defaultValue={v.email} className="input" /></Field>
          <Field label="Parent / guardian (for minors)" name="guardianName"><input id="guardianName" name="guardianName" defaultValue={v.guardianName} className="input" /></Field>
        </div>
      </section>

      <section className="card p-6">
        <h2 className="mb-4 text-sm font-semibold">Education & location</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Education level *" name="educationLevel" error={e.educationLevel}>
            <select id="educationLevel" name="educationLevel" defaultValue={v.educationLevel ?? ""} className="input">
              <option value="" disabled>Select…</option>
              {EDUCATION.map((x) => <option key={x}>{x}</option>)}
            </select>
          </Field>
          <Field label="School / institution" name="institution"><input id="institution" name="institution" defaultValue={v.institution} className="input" /></Field>
          <Field label="District *" name="district" error={e.district}><input id="district" name="district" defaultValue={v.district} className="input" /></Field>
          <Field label="State *" name="state" error={e.state}>
            <select id="state" name="state" defaultValue={v.state ?? "Telangana"} className="input">
              {STATES.map((x) => <option key={x}>{x}</option>)}
            </select>
          </Field>
        </div>
      </section>

      <section className="card p-6">
        <h2 className="mb-1 text-sm font-semibold">First program (optional)</h2>
        <p className="mb-4 text-xs text-muted">Enroll the beneficiary in an intervention right away. More programs can be added from their profile.</p>
        <select name="programId" defaultValue={v.programId ?? ""} className="input max-w-md">
          <option value="">Don&apos;t enroll yet</option>
          {programs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}{p.minAge != null ? ` (ages ${p.minAge}–${p.maxAge ?? "+"})` : ""}
            </option>
          ))}
        </select>
      </section>

      <div className="flex justify-end gap-2">
        <Link href="/beneficiaries" className="btn-secondary">Cancel</Link>
        <button className="btn-primary" disabled={pending}>{pending ? "Saving…" : "Register & generate ID"}</button>
      </div>
    </form>
  );
}
