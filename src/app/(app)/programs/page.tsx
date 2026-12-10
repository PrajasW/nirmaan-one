import Link from "next/link";
import { ArrowRight, Plus, Sparkles } from "lucide-react";
import { getBeneficiaryByEmail, listPrograms } from "@/lib/data";
import { Card, PageHeader, ProgressBar, StatusBadge, fmtDate, programColor } from "@/components/ui";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";

export const metadata = { title: "Programs" };

export default async function ProgramsPage() {
  const user = await requireUser();
  const isViewer = user.role === "viewer";
  const [programs, own] = await Promise.all([
    listPrograms(),
    isViewer ? getBeneficiaryByEmail(user.email) : Promise.resolve(null),
  ]);
  const enrolledByProg = new Map((own?.journey ?? []).map((j) => [j.program_id, j]));
  const eligibleByProg = new Map((own?.eligible ?? []).map((e) => [e.to_id, e]));

  return (
    <>
      <PageHeader
        title="Programs"
        subtitle="Nirmaan's interventions, ordered by lifecycle stage"
        actions={can(user, "program:create") && <Link href="/programs/new" className="btn-primary"><Plus size={16} /> New program</Link>}
      />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {programs.map((p, i) => {
          const closed = p.completed + p.dropped;
          const rate = closed ? Math.round((100 * p.completed) / closed) : null;
          const fill = p.capacity ? Math.min(100, Math.round((100 * p.active) / p.capacity)) : null;
          const myEnroll = enrolledByProg.get(p.id);
          const myEligible = eligibleByProg.get(p.id);
          const isAssigned = user.role === "program_manager" && user.programId === p.id;
          return (
            <Link key={p.id} href={`/programs/${p.id}`} className={`card flex flex-col p-5 transition hover:border-slate-300 hover:shadow-sm ${isAssigned ? "ring-2 ring-brand-500" : ""}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-2 text-xs font-semibold text-muted">
                  <span className="size-2.5 rounded-full" style={{ background: programColor(i) }} />
                  STAGE {p.stage} · {p.code}
                </span>
                <div className="flex items-center gap-1.5">
                  {isAssigned && <span className="rounded-full bg-brand-100 px-2 py-0.5 text-[11px] font-medium text-brand-800">Your Program</span>}
                  {myEnroll && <StatusBadge status={myEnroll.status} />}
                  {!myEnroll && myEligible && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
                      <Sparkles size={11} /> Eligible
                    </span>
                  )}
                  {!myEnroll && !myEligible && <StatusBadge status={p.status} />}
                </div>
              </div>
              <h2 className="mt-2 text-lg font-semibold">{p.name}</h2>
              <p className="text-xs text-muted">{p.category}{p.min_age != null ? ` · ages ${p.min_age}–${p.max_age ?? "+"}` : ""}{p.duration_weeks ? ` · ${p.duration_weeks} weeks` : ""}</p>
              <p className="mt-3 line-clamp-2 flex-1 text-sm text-slate-600">{p.description}</p>
              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-4 text-center">
                <div><div className="text-lg font-semibold tabular-nums">{p.active}</div><div className="text-[11px] text-muted">Active</div></div>
                <div><div className="text-lg font-semibold tabular-nums">{p.completed}</div><div className="text-[11px] text-muted">Completed</div></div>
                <div><div className="text-lg font-semibold tabular-nums">{rate == null ? "—" : `${rate}%`}</div><div className="text-[11px] text-muted">Completion</div></div>
              </div>
              {fill != null && (
                <div className="mt-3">
                  <div className="mb-1 flex justify-between text-[11px] text-muted"><span>Capacity</span><span>{p.active}/{p.capacity}</span></div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${fill}%` }} /></div>
                </div>
              )}
            </Link>
          );
        })}
      </div>

      {isViewer && (
        <section className="mt-8 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xl font-semibold tracking-tight">My Enrolled Programs &amp; Details</h2>
              <p className="text-sm text-muted">
                {own ? `Showing enrollment records for ${own.b.first_name} ${own.b.last_name} (${own.b.uid})` : `No beneficiary record linked to ${user.email} yet.`}
              </p>
            </div>
            {own && (
              <Link href={`/beneficiaries/${own.b.id}`} className="btn-secondary">
                Full Journey &amp; Timeline <ArrowRight size={15} />
              </Link>
            )}
          </div>

          {own?.journey.length ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {own.journey.map((j) => {
                const prog = programs.find((p) => p.id === j.program_id);
                const unlocked = own.eligible.filter((e) => e.from_id === j.program_id);
                return (
                  <Card key={j.id} className="space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="text-xs font-semibold text-muted">STAGE {j.stage} · {j.code} · {j.category}</div>
                        <Link href={`/programs/${j.program_id}`} className="mt-0.5 block text-lg font-semibold hover:text-brand-700">{j.name}</Link>
                      </div>
                      <StatusBadge status={j.status} />
                    </div>

                    <div>
                      <div className="mb-1 flex justify-between text-xs text-muted">
                        <span>Program Progress</span>
                        <span className="font-semibold text-ink">{j.progress}%</span>
                      </div>
                      <ProgressBar value={j.progress} />
                    </div>

                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 border-t border-line pt-3 text-sm">
                      <div><dt className="text-xs text-muted">Cohort</dt><dd className="font-medium">{j.cohort ?? "—"}</dd></div>
                      <div><dt className="text-xs text-muted">Duration</dt><dd>{prog?.duration_weeks ? `${prog.duration_weeks} weeks` : "—"}</dd></div>
                      <div><dt className="text-xs text-muted">Enrolled On</dt><dd>{fmtDate(j.enrolled_at)}</dd></div>
                      <div><dt className="text-xs text-muted">{j.status === "completed" ? "Completed On" : "Status Date"}</dt><dd>{j.completed_at ? fmtDate(j.completed_at) : j.status === "dropped" ? "Exited early" : "Ongoing"}</dd></div>
                      <div className="col-span-2"><dt className="text-xs text-muted">Outcome / Remarks</dt><dd className="text-slate-700">{j.outcome ?? "In progress"}</dd></div>
                    </dl>

                    {unlocked.length > 0 && (
                      <div className="rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-2.5 text-xs text-brand-900">
                        <span className="font-semibold">Unlocked Next Stage:</span>{" "}
                        {unlocked.map((u) => u.to_name).join(", ")}
                      </div>
                    )}
                  </Card>
                );
              })}
            </div>
          ) : (
            <Card>
              <p className="text-sm text-muted">You are not enrolled in any program yet.</p>
            </Card>
          )}
        </section>
      )}
    </>
  );
}
