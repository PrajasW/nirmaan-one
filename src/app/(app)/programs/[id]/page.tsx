import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, Trash2 } from "lucide-react";
import { getProgram, getEligible, listPrograms } from "@/lib/data";
import { addPathway, removePathway, setProgramStatus } from "@/app/actions";
import { Card, Empty, ProgressBar, Stat, StatusBadge, fmtDate } from "@/components/ui";
import { SubmitButton } from "@/components/submit-button";
import { requireUser } from "@/lib/session";
import { canActOnProgram } from "@/lib/rbac";

export default async function ProgramPage({ params, searchParams }: {
  params: Promise<{ id: string }>; searchParams: Promise<{ status?: string; all?: string }>;
}) {
  const { id } = await params;
  const { status, all: showAll } = await searchParams;
  const [user, data, all, eligible] = await Promise.all([requireUser(), getProgram(Number(id)), listPrograms(), getEligible({ programId: Number(id) })]);
  if (!data) notFound();
  const { program: p, roster, pathwaysOut, pathwaysIn } = data;
  const filtered = status ? roster.filter((r) => r.status === status) : roster;
  const PAGE = 40;
  const rows = showAll ? filtered : filtered.slice(0, PAGE);
  const closed = p.completed + p.dropped;
  const others = all.filter((o) => o.id !== p.id);
  const manage = canActOnProgram(user, p.id, "program:manage");

  return (
    <>
      <Link href="/programs" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><ArrowLeft size={14} /> Programs</Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs font-semibold text-muted">STAGE {p.stage} · {p.code} · {p.category}</div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">{p.name}</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">{p.description}</p>
          <p className="mt-2 text-xs text-muted">
            {p.min_age != null && `Ages ${p.min_age}–${p.max_age ?? "+"} · `}{p.duration_weeks && `${p.duration_weeks} weeks · `}{p.capacity && `Capacity ${p.capacity}`}
          </p>
        </div>
        <form action={setProgramStatus} className="flex items-center gap-2">
          <StatusBadge status={p.status} />
          {manage && (
            <>
              <input type="hidden" name="programId" value={p.id} />
              <input type="hidden" name="status" value={p.status === "active" ? "archived" : "active"} />
              <SubmitButton variant="secondary">{p.status === "active" ? "Archive" : "Reactivate"}</SubmitButton>
            </>
          )}
        </form>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Total enrolled (all-time)" value={p.total} />
        <Stat label="Currently active" value={p.active} hint={p.capacity ? `${Math.round((100 * p.active) / p.capacity)}% of capacity` : undefined} />
        <Stat label="Completion rate" value={closed ? `${Math.round((100 * p.completed) / closed)}%` : "—"} hint={`${p.completed} completed · ${p.dropped} dropped`} />
        <Stat label="Eligible to join" value={eligible.length} hint="Completed a feeder program" href="/eligibility" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Feeds into (next stage)" subtitle="Completing this program qualifies people for…">
          <PathwayList items={pathwaysOut.map((x) => ({ id: x.id, otherId: x.to_id, name: x.to_name, code: x.to_code, minAge: x.min_age, gender: x.gender, note: x.note }))} dir="out" manage={manage} />
          {manage && <form action={addPathway} className="mt-4 grid gap-2 border-t border-line pt-4 sm:grid-cols-6">
            <input type="hidden" name="fromProgramId" value={p.id} />
            <select name="toProgramId" required defaultValue="" className="input sm:col-span-3">
              <option value="" disabled>Add next-stage program…</option>
              {others.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
            <input type="number" name="minAge" placeholder="Min age" className="input sm:col-span-1" />
            <select name="gender" defaultValue="" className="input sm:col-span-1">
              <option value="">Any gender</option><option value="female">Female</option><option value="male">Male</option>
            </select>
            <SubmitButton variant="secondary" className="sm:col-span-1">Add</SubmitButton>
          </form>}
        </Card>
        <Card title="Fed by (previous stage)" subtitle="People become eligible for this program after completing…">
          <PathwayList items={pathwaysIn.map((x) => ({ id: x.id, otherId: x.from_id, name: x.from_name, code: x.from_code, minAge: x.min_age, gender: x.gender, note: x.note }))} dir="in" manage={manage} />
        </Card>
      </div>

      <Card
        className="mt-6"
        title="Beneficiary roster"
        bodyClass="p-0"
        actions={
          <div className="flex flex-wrap gap-1 text-xs">
            {["", "enrolled", "in_progress", "completed", "dropped"].map((s) => (
              <Link key={s} href={s ? `?status=${s}` : "?"} className={`rounded-md px-2.5 py-1 capitalize ${(status ?? "") === s ? "bg-brand-700 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>
                {s ? s.replace("_", " ") : "All"}
              </Link>
            ))}
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr><th className="th">Beneficiary</th><th className="th">Cohort</th><th className="th">Status</th><th className="th">Progress</th><th className="th">Outcome</th><th className="th">Enrolled</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((r) => (
                <tr key={r.enrollment_id} className="hover:bg-slate-50/70">
                  <td className="td">
                    <Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">{r.first_name} {r.last_name}</Link>
                    <div className="font-mono text-xs text-muted">{r.uid}</div>
                  </td>
                  <td className="td text-xs">{r.cohort}</td>
                  <td className="td"><StatusBadge status={r.status} /></td>
                  <td className="td"><ProgressBar value={r.progress} /></td>
                  <td className="td max-w-xs text-xs text-slate-600">{r.outcome ?? "—"}</td>
                  <td className="td text-xs whitespace-nowrap text-muted">{fmtDate(r.enrolled_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && <Empty>No beneficiaries in this view.</Empty>}
          {filtered.length > rows.length && (
            <div className="border-t border-line px-4 py-3 text-center">
              <Link href={`?${status ? `status=${status}&` : ""}all=1`} className="text-sm font-medium text-brand-700 hover:underline">
                Show all {filtered.length} beneficiaries
              </Link>
            </div>
          )}
        </div>
      </Card>
    </>
  );
}

function PathwayList({ items, dir, manage }: {
  items: { id: number; otherId: number; name: string; code: string; minAge: number | null; gender: string | null; note: string | null }[];
  dir: "in" | "out";
  manage: boolean;
}) {
  if (!items.length) return <p className="text-sm text-muted">{dir === "out" ? "No next-stage pathway defined yet." : "This is an entry-point program."}</p>;
  return (
    <ul className="space-y-2">
      {items.map((x) => (
        <li key={x.id} className="flex items-center gap-3 rounded-lg border border-line px-3 py-2.5">
          {dir === "in" && <span className="text-xs font-semibold text-muted">{x.code}</span>}
          {dir === "out" && <ArrowRight size={14} className="text-brand-600" />}
          <div className="min-w-0 flex-1">
            <Link href={`/programs/${x.otherId}`} className="text-sm font-medium hover:text-brand-700">{x.name}</Link>
            <div className="text-xs text-muted">
              {[x.minAge != null && `Age ${x.minAge}+`, x.gender && `${x.gender} only`, x.note].filter(Boolean).join(" · ") || "Completion required"}
            </div>
          </div>
          {manage && <form action={removePathway}>
            <input type="hidden" name="pathwayId" value={x.id} />
            <button className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600" title="Remove pathway"><Trash2 size={14} /></button>
          </form>}
        </li>
      ))}
    </ul>
  );
}
