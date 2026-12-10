import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, CheckCircle2, CircleDot, LogIn, Sparkles, StickyNote, UserPlus, XCircle } from "lucide-react";
import { getBeneficiary, getBeneficiaryByEmail, listPrograms } from "@/lib/data";
import { addNote, enrollBeneficiary, updateEnrollment } from "@/app/actions";
import { Card, ProgressBar, StatusBadge, fmtDate, programColor } from "@/components/ui";
import { Forbidden } from "@/components/forbidden";
import { SubmitButton } from "@/components/submit-button";
import { requireUser } from "@/lib/session";
import { can, canActOnProgram, maskEmail, maskPhone } from "@/lib/rbac";

const EVENT_STYLE: Record<string, { icon: React.ReactNode; cls: string }> = {
  registered: { icon: <UserPlus size={14} />, cls: "bg-brand-50 text-brand-700" },
  enrolled: { icon: <LogIn size={14} />, cls: "bg-sky-50 text-sky-700" },
  completed: { icon: <CheckCircle2 size={14} />, cls: "bg-emerald-50 text-emerald-700" },
  dropped: { icon: <XCircle size={14} />, cls: "bg-slate-100 text-slate-600" },
  progress: { icon: <CircleDot size={14} />, cls: "bg-blue-50 text-blue-700" },
  note: { icon: <StickyNote size={14} />, cls: "bg-amber-50 text-amber-700" },
};

export default async function BeneficiaryPage({ params, searchParams }: {
  params: Promise<{ id: string }>; searchParams: Promise<{ registered?: string }>;
}) {
  const { id } = await params;
  const { registered } = await searchParams;
  const user = await requireUser();
  const canList = can(user, "beneficiaries:list");
  if (!canList) {
    const own = await getBeneficiaryByEmail(user.email);
    if (!own || own.b.id !== Number(id)) return <Forbidden what="other beneficiaries' profiles" />;
  }
  const [data, programs] = await Promise.all([getBeneficiary(Number(id)), listPrograms()]);
  if (!data) notFound();
  const { b, journey, timeline, eligible } = data;
  const idx = new Map(programs.map((p, i) => [p.id, i]));
  const enrolledIds = new Set(journey.map((j) => j.program_id));
  const available = programs.filter((p) => p.status === "active" && !enrolledIds.has(p.id) && canActOnProgram(user, p.id));
  const pii = can(user, "pii:view") || !canList;
  const hidden = <span className="text-xs text-muted italic">Hidden for your role</span>;
  const eligibleTargets = [...new Map(eligible.map((e) => [e.to_id, e])).values()];

  return (
    <>
      <Link href={canList ? "/beneficiaries" : "/"} className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowLeft size={14} /> {canList ? "Beneficiaries" : "Dashboard"}
      </Link>

      {registered && (
        <div className="mb-4 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-800">
          Registered successfully. Nirmaan ID <span className="font-mono font-semibold">{b.uid}</span> issued.
        </div>
      )}

      <div className="card mb-6 flex flex-wrap items-center gap-5 p-6">
        <div className="grid size-16 place-items-center rounded-full bg-brand-700 text-xl font-semibold text-white">
          {b.first_name[0]}{b.last_name[0]}
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold tracking-tight">{b.first_name} {b.last_name}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-ink">{b.uid}</span>
            <span><span className="capitalize">{b.gender}</span>, {b.age} yrs</span>
            <span>{b.district}, {b.state}</span>
            <span>Registered {fmtDate(b.registered_at)}</span>
          </div>
        </div>
        <div className="flex gap-6 text-center">
          <div><div className="text-2xl font-semibold">{journey.length}</div><div className="text-xs text-muted">Programs</div></div>
          <div><div className="text-2xl font-semibold">{journey.filter((j) => j.status === "completed").length}</div><div className="text-xs text-muted">Completed</div></div>
        </div>
      </div>

      {/* Lifecycle journey */}
      <Card title="Lifecycle journey" subtitle="Every Nirmaan intervention this person has been part of, in order" className="mb-6">
        {journey.length ? (
          <ol className="flex flex-col gap-3 md:flex-row md:items-stretch">
            {journey.map((j, i) => (
              <li key={j.id} className="flex flex-1 items-center gap-3 md:flex-col md:items-stretch">
                <div className="flex-1 rounded-lg border border-line p-4" style={{ borderTop: `3px solid ${programColor(idx.get(j.program_id) ?? 9)}` }}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-muted">STAGE {j.stage} · {j.code}</span>
                    <StatusBadge status={j.status} />
                  </div>
                  <Link href={`/programs/${j.program_id}`} className="mt-1 block font-medium hover:text-brand-700">{j.name}</Link>
                  <div className="mt-1 text-xs text-muted">
                    {fmtDate(j.enrolled_at)} → {j.completed_at ? fmtDate(j.completed_at) : j.status === "dropped" ? "exited" : "ongoing"}
                  </div>
                  {j.outcome && <div className="mt-2 text-xs text-slate-700">{j.outcome}</div>}
                </div>
                {i < journey.length - 1 && <span className="hidden text-center text-slate-300 md:block">→</span>}
              </li>
            ))}
            {eligibleTargets.map((e) => (
              <li key={`el-${e.to_id}`} className="flex flex-1">
                <div className="flex-1 rounded-lg border border-dashed border-brand-500 bg-brand-50/50 p-4">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-brand-700"><Sparkles size={13} /> ELIGIBLE NEXT</div>
                  <div className="mt-1 font-medium">{e.to_name}</div>
                  <div className="mt-1 text-xs text-muted">Completed {e.from_code} on {fmtDate(e.completed_at)}</div>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-sm text-muted">Not yet enrolled in any program.</p>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {eligibleTargets.length > 0 && (
            <div className="rounded-xl border border-brand-200 bg-brand-50 p-5">
              <div className="flex items-center gap-2 font-semibold text-brand-800"><Sparkles size={18} /> Ready for the next stage of support</div>
              <ul className="mt-3 space-y-2">
                {eligibleTargets.map((e) => (
                  <li key={e.to_id} className="flex flex-wrap items-center gap-3 rounded-lg bg-white px-4 py-3">
                    <div className="flex-1 text-sm">
                      <span className="font-medium">{e.to_name}</span>
                      <span className="text-muted"> — completed {e.from_name}{e.note ? `. ${e.note}` : ""}</span>
                    </div>
                    {canActOnProgram(user, e.to_id) && (
                      <form action={enrollBeneficiary}>
                        <input type="hidden" name="beneficiaryId" value={b.id} />
                        <input type="hidden" name="programId" value={e.to_id} />
                        <input type="hidden" name="via" value={e.from_name} />
                        <SubmitButton pendingText="Enrolling…">Enroll</SubmitButton>
                      </form>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <Card title="Program enrollments" subtitle={can(user, "enrollment:write") ? "Update progress, status and outcomes" : "Your program enrollments and progress"} bodyClass="divide-y divide-line">
            {journey.length === 0 && <p className="p-5 text-sm text-muted">No enrollments yet.</p>}
            {journey.map((j) => !canActOnProgram(user, j.program_id) ? (
              <div key={j.id} className="flex flex-wrap items-center gap-3 p-5">
                <span className="size-2.5 rounded-full" style={{ background: programColor(idx.get(j.program_id) ?? 9) }} />
                <span className="font-medium">{j.name}</span>
                <StatusBadge status={j.status} />
                <span className="text-xs text-muted">Cohort {j.cohort ?? "—"}</span>
                {j.outcome && <span className="text-xs text-slate-600">{j.outcome}</span>}
                <span className="ml-auto"><ProgressBar value={j.progress} /></span>
              </div>
            ) : (
              <form key={j.id} action={updateEnrollment} className="grid gap-3 p-5 sm:grid-cols-12 sm:items-end">
                <input type="hidden" name="enrollmentId" value={j.id} />
                <div className="sm:col-span-12 flex flex-wrap items-center gap-3">
                  <span className="size-2.5 rounded-full" style={{ background: programColor(idx.get(j.program_id) ?? 9) }} />
                  <span className="font-medium">{j.name}</span>
                  <StatusBadge status={j.status} />
                  <span className="text-xs text-muted">Cohort {j.cohort ?? "—"}</span>
                  <span className="ml-auto"><ProgressBar value={j.progress} /></span>
                </div>
                <div className="sm:col-span-3">
                  <label className="label">Status</label>
                  <select name="status" defaultValue={j.status} className="input">
                    <option value="enrolled">Enrolled</option>
                    <option value="in_progress">In progress</option>
                    <option value="completed">Completed</option>
                    <option value="dropped">Dropped</option>
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="label">Progress %</label>
                  <input type="number" name="progress" min={0} max={100} defaultValue={j.progress} className="input" />
                </div>
                <div className="sm:col-span-5">
                  <label className="label">Outcome / remarks</label>
                  <input name="outcome" defaultValue={j.outcome ?? ""} placeholder="e.g. Placed as Data Entry Operator — ₹16000/month" className="input" />
                </div>
                <div className="sm:col-span-2">
                  <SubmitButton variant="secondary" className="w-full" pendingText="Saving…">Save</SubmitButton>
                </div>
              </form>
            ))}
            {available.length > 0 && (
              <form action={enrollBeneficiary} className="flex flex-wrap items-end gap-3 bg-slate-50/60 p-5">
                <input type="hidden" name="beneficiaryId" value={b.id} />
                <div className="min-w-60 flex-1">
                  <label className="label">Enroll in another program</label>
                  <select name="programId" className="input" required defaultValue="">
                    <option value="" disabled>Select program…</option>
                    {available.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </div>
                <SubmitButton pendingText="Enrolling…">Enroll</SubmitButton>
              </form>
            )}
          </Card>

          <Card title="Timeline" subtitle="Complete history across all programs">
            {can(user, "note:write") && (
              <form action={addNote} className="mb-5 flex gap-2">
                <input type="hidden" name="beneficiaryId" value={b.id} />
                <input name="note" required placeholder="Add a field note (home visit, follow-up call…)" className="input" />
                <SubmitButton variant="secondary" className="shrink-0">Add note</SubmitButton>
              </form>
            )}
            <ol className="relative ml-3 border-l border-line">
              {timeline.map((t) => {
                const st = EVENT_STYLE[t.type] ?? EVENT_STYLE.note;
                return (
                  <li key={t.id} className="mb-5 ml-6 last:mb-0">
                    <span className={`absolute -left-3.5 grid size-7 place-items-center rounded-full ring-4 ring-white ${st.cls}`}>{st.icon}</span>
                    <div className="flex flex-wrap items-baseline gap-x-2">
                      <span className="text-sm font-medium">{t.title}</span>
                      {t.program_code && <span className="rounded bg-slate-100 px-1.5 text-[11px] font-medium text-slate-600">{t.program_code}</span>}
                    </div>
                    {t.detail && <p className="mt-0.5 text-sm text-slate-600">{t.detail}</p>}
                    <p className="mt-0.5 text-xs text-muted">{fmtDate(t.occurred_at)}{t.actor && t.actor !== "seed" ? ` · ${t.actor}` : ""}</p>
                  </li>
                );
              })}
            </ol>
          </Card>
        </div>

        <Card title="Profile details" className="h-fit">
          <dl className="space-y-3 text-sm">
            {[
              ["Nirmaan ID", <span key="u" className="font-mono">{b.uid}</span>],
              ["Date of birth", pii ? fmtDate(b.date_of_birth) : hidden],
              ["Gender", <span key="g" className="capitalize">{b.gender}</span>],
              ["Mobile", (pii ? b.phone : maskPhone(b.phone)) ?? "—"],
              ["Email", (pii ? b.email : maskEmail(b.email)) ?? "—"],
              ["Guardian", pii ? b.guardian_name ?? "—" : hidden],
              ["Education", b.education_level],
              ["Institution", b.institution ?? "—"],
              ["District", b.district],
              ["State", b.state],
              ["Record status", <StatusBadge key="s" status={b.status} />],
            ].map(([k, v]) => (
              <div key={String(k)} className="flex justify-between gap-4 border-b border-line pb-2 last:border-0">
                <dt className="text-muted">{k}</dt>
                <dd className="text-right break-all">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>
    </>
  );
}
