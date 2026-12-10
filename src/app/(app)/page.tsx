import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight, ArrowUp, BarChart3, Bell, Briefcase, BriefcaseBusiness, Building2, Check, CheckCircle2,
  ChartNoAxesColumnIncreasing, GraduationCap, Lightbulb, Sparkles, Star, Trophy, UserPlus, Users,
} from "lucide-react";
import { getBeneficiaryByEmail, getEligible, getHome, getProgram, listBeneficiaries, listPrograms } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { ROLE_LABEL, can } from "@/lib/rbac";
import { ProgressBar, StatusBadge, fmtDate } from "@/components/ui";
import { ImpactChart, ProgramDonut, SHARE_COLORS, Sparkline } from "@/components/home-charts";
import { ALERT_BG, ALERT_ICON, timeAgo } from "@/components/alert-style";

export const metadata = { title: "Dashboard" };

const fmt = (n: number) => n.toLocaleString("en-IN");

const KPI_STYLE = {
  total: { icon: Users, tile: "bg-[#e3f4e7] text-[#1f8a48]", color: "#34a35a", label: "Total Beneficiaries" },
  school: { icon: GraduationCap, tile: "bg-[#e3edfb] text-[#2f6fd6]", color: "#5b9ae6", label: "Completed School" },
  skill: { icon: BriefcaseBusiness, tile: "bg-[#efe9fb] text-[#7c5cd6]", color: "#9b82e6", label: "Joined Skilling" },
  placed: { icon: Briefcase, tile: "bg-[#fdf0d9] text-[#ee9b12]", color: "#f4b23f", label: "Placed in Jobs" },
} as const;

const FUNNEL = [
  { bg: "#0f7a3e", w: 100 },
  { bg: "#5cb85c", w: 84 },
  { bg: "#f6b73c", w: 68 },
  { bg: "#8e6fe0", w: 52 },
];

function years(from: string, to: string | null) {
  const a = new Date(from).getFullYear();
  const b = to ? new Date(to).getFullYear() : null;
  return b && b !== a ? `(${a}–${b})` : `(${a})`;
}

export default async function Dashboard() {
  const user = await requireUser();
  const isViewer = user.role === "viewer";
  const isManager = user.role === "program_manager";
  const isField = user.role === "field_officer";

  const [h, programs, own, eligible, fieldRecent, fieldEligible] = await Promise.all([
    isViewer ? Promise.resolve(null) : getHome(),
    listPrograms(),
    isViewer ? getBeneficiaryByEmail(user.email) : Promise.resolve(null),
    isManager && user.programId ? getEligible({ programId: user.programId }) : Promise.resolve([]),
    isField ? listBeneficiaries({ page: 1 }) : Promise.resolve(null),
    isField ? getEligible() : Promise.resolve([]),
  ]);

  const scopedProgram = isManager && user.programId ? programs.find((p) => p.id === user.programId) ?? null : null;
  const scopedData = scopedProgram ? await getProgram(scopedProgram.id) : null;
  const scopedReferrals = new Set(eligible.map((e) => `${e.beneficiary_id}-${e.to_id}`)).size;

  // Dedicated personal Beneficiary Dashboard (no org analytics charts; those live on /organization).
  if (isViewer) {
    const b = own?.b ?? null;
    const journey = own?.journey ?? [];
    const timeline = own?.timeline ?? [];
    const next = own?.eligible[0] ?? null;
    const completedCount = journey.filter((j) => j.status === "completed").length;
    const activeEnroll = journey.find((j) => j.status === "in_progress" || j.status === "enrolled");
    const latestProgress = activeEnroll ? activeEnroll.progress : completedCount > 0 ? 100 : 0;

    const viewerSteps = own
      ? [
          ...programs
            .filter((p) => p.status === "active")
            .map((p) => {
              const e = journey.find((j) => j.program_id === p.id);
              const isNext = next?.to_id === p.id;
              const state: "done" | "current" | "next" | "todo" | "dropped" =
                e?.status === "completed" ? "done" : e?.status === "dropped" ? "dropped" : e ? "current" : isNext ? "next" : "todo";
              return { key: String(p.id), label: p.name.replace(" Program", ""), state, when: e ? years(e.enrolled_at, e.completed_at) : state === "todo" ? "(Upcoming)" : "" };
            })
            .filter((s, i, all) => s.state !== "todo" || all.slice(i + 1).every((x) => x.state === "todo")),
          { key: "alumni", label: "Alumni", state: "todo" as const, when: "(Upcoming)" },
        ]
      : [];

    return (
      <div className="space-y-5">
        {/* ── Personal Hero ── */}
        <section className="relative h-[236px] overflow-hidden rounded-3xl bg-gradient-to-r from-[#e2f1dc] via-[#eaf5e4] to-[#f3f8ef] shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
          <div className="absolute inset-y-0 right-0 hidden w-[56%] md:block">
            <Image src="/images/hero.jpg" alt="Nirmaan students" fill priority sizes="(min-width: 1024px) 56vw, 100vw" className="object-cover object-center" />
            <div className="absolute inset-y-0 left-0 w-2/5 bg-gradient-to-r from-[#e8f3e2] to-transparent" />
          </div>
          <div className="relative z-10 flex h-full max-w-[540px] flex-col justify-center px-6 sm:px-7">
            <div className="flex items-center gap-3 text-[15px] font-semibold text-brand-700">
              {b ? `Nirmaan ID · ${b.uid}` : `Nirmaan Pathways · ${ROLE_LABEL[user.role]}`}
              <span className="h-[2px] w-9 rounded bg-brand-700" />
            </div>
            <h1 className="mt-2.5 text-[26px] leading-[1.15] font-bold tracking-tight text-ink sm:text-[32px]">
              Welcome back, {b ? b.first_name : user.name.split(" ")[0]}
            </h1>
            <p className="mt-2.5 max-w-[420px] text-[14px] leading-snug text-slate-700">
              {next
                ? `You completed ${next.from_name} and are now eligible for ${next.to_name}.`
                : b
                  ? `Track your learning milestones, program progress, and upcoming opportunities in ${b.district}.`
                  : "Your account is signed in. Once your Nirmaan beneficiary profile is linked to your email, your personal journey will appear here."}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {b ? (
                <Link href={`/beneficiaries/${b.id}`} className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  Full Journey &amp; Timeline <ArrowRight size={16} />
                </Link>
              ) : (
                <Link href="/programs" className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  Explore Programs <ArrowRight size={16} />
                </Link>
              )}
              <Link href="/organization" className="inline-flex items-center gap-2 rounded-full bg-white/85 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                <Building2 size={16} /> Organization Impact
              </Link>
            </div>
          </div>
        </section>

        {/* ── Personal KPIs ── */}
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: "Programs Joined", value: String(journey.length), icon: Users, tile: "bg-[#e3f4e7] text-[#1f8a48]" },
            { label: "Completed", value: String(completedCount), icon: CheckCircle2, tile: "bg-[#e3edfb] text-[#2f6fd6]" },
            { label: activeEnroll ? `${activeEnroll.code} Progress` : "Latest Progress", value: `${latestProgress}%`, icon: GraduationCap, tile: "bg-[#efe9fb] text-[#7c5cd6]" },
            { label: "Next Stage", value: next ? next.to_code : activeEnroll ? "In Progress" : "On Track", icon: Sparkles, tile: "bg-[#fdf0d9] text-[#ee9b12]" },
          ].map((k) => {
            const Icon = k.icon;
            return (
              <div key={k.label} className="card flex h-[92px] items-center gap-4 px-4">
                <span className={`grid size-13 shrink-0 place-items-center rounded-2xl ${k.tile}`}><Icon size={26} /></span>
                <div className="min-w-0">
                  <div className="truncate text-[22px] leading-tight font-bold tabular-nums">{k.value}</div>
                  <div className="truncate text-[13px] text-slate-700">{k.label}</div>
                </div>
              </div>
            );
          })}
        </section>

        {/* ── My Lifecycle Journey & Personal Details ── */}
        <section className="grid gap-5 xl:grid-cols-[1.35fr_0.95fr]">
          <div className="card p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold">
                <Star size={20} className="fill-amber-400 text-amber-400" /> My Lifecycle Journey
              </h2>
              {b && <Link href={`/beneficiaries/${b.id}`} className="text-xs font-medium text-brand-700 hover:underline">Open Full Profile</Link>}
            </div>

            {b ? (
              <>
                <ol className="relative mt-2 grid" style={{ gridTemplateColumns: `repeat(${viewerSteps.length}, minmax(0, 1fr))` }}>
                  {viewerSteps.map((s, i) => (
                    <li key={s.key} className="relative flex flex-col items-center text-center">
                      {i < viewerSteps.length - 1 && <span className="absolute top-3 left-1/2 h-px w-full border-t border-dashed border-slate-300" />}
                      <span
                        className={`relative z-10 grid size-6 place-items-center rounded-full ${
                          s.state === "done" ? "bg-brand-600 text-white"
                          : s.state === "next" || s.state === "current" ? "bg-amber-400 text-white ring-4 ring-amber-100"
                          : s.state === "dropped" ? "bg-slate-400 text-white"
                          : "border-2 border-slate-300 bg-white"
                        }`}
                      >
                        {s.state === "done" && <Check size={14} strokeWidth={3} />}
                        {(s.state === "next" || s.state === "current") && <Briefcase size={12} strokeWidth={2.5} />}
                      </span>
                      <span className={`mt-2 text-[13px] leading-tight font-semibold ${s.state === "next" || s.state === "current" ? "text-amber-500" : s.state === "todo" ? "font-normal text-slate-400" : "text-ink"}`}>
                        {s.state === "next" ? <>Next: <span className="text-ink">{s.label.split(" ")[0]}</span><br />{s.label.split(" ").slice(1).join(" ")}</> : s.label}
                      </span>
                      <span className="mt-0.5 text-[11px] text-slate-500">{s.when}</span>
                    </li>
                  ))}
                </ol>

                {next && (
                  <div className="mt-5 flex items-center gap-3 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-[13px]">
                    <Lightbulb size={18} className="shrink-0 text-brand-700" />
                    <span className="flex-1">
                      <b className="text-brand-800">Next-Stage Opportunity:</b> You completed <b>{next.from_name}</b> and qualify for <b>{next.to_name}</b>. Contact your Nirmaan coordinator to enroll in the next cohort.
                    </span>
                  </div>
                )}

                <div className="mt-5 space-y-3">
                  {journey.map((j) => (
                    <div key={j.id} className="rounded-xl border border-line p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="text-xs font-semibold text-muted">STAGE {j.stage} · {j.code}</div>
                          <Link href={`/programs/${j.program_id}`} className="font-semibold hover:text-brand-700">{j.name}</Link>
                        </div>
                        <StatusBadge status={j.status} />
                      </div>
                      <div className="mt-3 flex items-center gap-3">
                        <div className="flex-1"><ProgressBar value={j.progress} /></div>
                        {j.cohort && <span className="text-xs text-muted">Cohort {j.cohort}</span>}
                      </div>
                      {j.outcome && <p className="mt-2 text-xs text-slate-600">{j.outcome}</p>}
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="text-sm text-muted">No beneficiary profile is linked to {user.email} yet.</p>
            )}
          </div>

          <div className="card p-5">
            <h2 className="mb-4 text-[17px] font-semibold">My Profile Details</h2>
            {b ? (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                <div><dt className="text-xs text-muted">Full Name</dt><dd className="font-medium">{b.first_name} {b.last_name}</dd></div>
                <div><dt className="text-xs text-muted">Nirmaan ID</dt><dd className="font-mono font-medium">{b.uid}</dd></div>
                <div><dt className="text-xs text-muted">Date of Birth</dt><dd>{fmtDate(b.date_of_birth)} ({b.age} yrs)</dd></div>
                <div><dt className="text-xs text-muted">Gender</dt><dd className="capitalize">{b.gender}</dd></div>
                <div><dt className="text-xs text-muted">Education</dt><dd>{b.education_level}</dd></div>
                <div><dt className="text-xs text-muted">Institution</dt><dd>{b.institution ?? "—"}</dd></div>
                <div><dt className="text-xs text-muted">Location</dt><dd>{b.district}, {b.state}</dd></div>
                <div><dt className="text-xs text-muted">Registered On</dt><dd>{fmtDate(b.registered_at)}</dd></div>
                <div><dt className="text-xs text-muted">Phone</dt><dd>{b.phone ?? "—"}</dd></div>
                <div><dt className="text-xs text-muted">Email</dt><dd className="truncate">{b.email ?? "—"}</dd></div>
                <div className="col-span-2"><dt className="text-xs text-muted">Guardian</dt><dd>{b.guardian_name ?? "—"}</dd></div>
              </dl>
            ) : (
              <p className="text-sm text-muted">Signed in as {user.name} ({user.email}).</p>
            )}
          </div>
        </section>

        {/* ── Recent Milestones & Organization Link ── */}
        <section className="grid gap-5 xl:grid-cols-[1.35fr_0.95fr]">
          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[17px] font-semibold">Recent Milestones</h2>
              {b && <Link href={`/beneficiaries/${b.id}`} className="text-xs font-medium text-brand-700 hover:underline">View All</Link>}
            </div>
            {timeline.length ? (
              <ul className="divide-y divide-line">
                {timeline.slice(0, 5).map((t) => (
                  <li key={t.id} className="flex items-start justify-between gap-3 py-2.5 text-sm">
                    <div>
                      <div className="font-medium text-ink">{t.title}</div>
                      {t.detail && <div className="text-xs text-muted">{t.detail}</div>}
                    </div>
                    <span className="shrink-0 text-xs text-muted">{fmtDate(t.occurred_at)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">No milestones recorded yet.</p>
            )}
          </div>

          <div className="card flex flex-col justify-between bg-gradient-to-br from-[#e9f5ea] to-[#f4faf1] p-5">
            <div>
              <div className="inline-flex items-center gap-2 text-xs font-semibold tracking-wide text-brand-700 uppercase">
                <Building2 size={14} /> Nirmaan Community
              </div>
              <h2 className="mt-2 text-lg font-bold text-ink">See Nirmaan&apos;s Organization Impact</h2>
              <p className="mt-1.5 text-sm text-slate-700">
                Explore how Nirmaan supports students across Telangana from School Adoption to Skill Development and Impact Hiring.
              </p>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href="/organization" className="btn-primary">Organization Overview <ArrowRight size={15} /></Link>
              <Link href="/map" className="btn-secondary">District Map</Link>
            </div>
          </div>
        </section>
      </div>
    );
  }

  // Program Manager Dashboard (scoped to their assigned program)
  if (scopedProgram && scopedData) {
    const activeRoster = scopedData.roster.filter((r) => r.status === "in_progress" || r.status === "enrolled");
    const uniqueEligible = [...new Map(eligible.map((e) => [e.beneficiary_id, e])).values()];
    const closed = scopedProgram.completed + scopedProgram.dropped;
    const rate = closed ? Math.round((100 * scopedProgram.completed) / closed) : 0;
    const scopedAlerts = h!.alerts.filter((a) => a.kind === "ok" || a.href.includes(`program=${scopedProgram.id}`));

    return (
      <div className="space-y-5">
        <section className="relative h-[236px] overflow-hidden rounded-3xl bg-gradient-to-r from-[#e2f1dc] via-[#eaf5e4] to-[#f3f8ef] shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
          <div className="absolute inset-y-0 right-0 hidden w-[56%] md:block">
            <Image src="/images/hero.jpg" alt="Nirmaan learners" fill priority sizes="(min-width: 1024px) 56vw, 100vw" className="object-cover object-center" />
            <div className="absolute inset-y-0 left-0 w-2/5 bg-gradient-to-r from-[#e8f3e2] to-transparent" />
          </div>
          <div className="relative z-10 flex h-full max-w-[540px] flex-col justify-center px-6 sm:px-7">
            <div className="flex items-center gap-3 text-[15px] font-semibold text-brand-700">
              {scopedProgram.name} ({scopedProgram.code}) · {ROLE_LABEL[user.role]}
              <span className="h-[2px] w-9 rounded bg-brand-700" />
            </div>
            <h1 className="mt-2.5 text-[26px] leading-[1.15] font-bold tracking-tight text-ink sm:text-[32px]">
              Welcome back, {user.name.split(" ")[0]}
            </h1>
            <p className="mt-2.5 max-w-[420px] text-[14px] leading-snug text-slate-700">
              Manage {scopedProgram.name} cohorts, review {scopedReferrals} incoming referrals, and track learner progress.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href={`/programs/${scopedProgram.id}`} className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-900">
                Open {scopedProgram.code} Roster <ArrowRight size={16} />
              </Link>
              <Link href={`/eligibility?program=${scopedProgram.id}`} className="inline-flex items-center gap-2 rounded-full bg-white/85 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                {scopedReferrals} Referrals Ready
              </Link>
            </div>
          </div>
        </section>

        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: `Total in ${scopedProgram.code}`, value: scopedProgram.total, icon: Users, tile: "bg-[#e3f4e7] text-[#1f8a48]" },
            { label: "Currently Active", value: scopedProgram.active, icon: BriefcaseBusiness, tile: "bg-[#e3edfb] text-[#2f6fd6]" },
            { label: "Completed", value: scopedProgram.completed, icon: CheckCircle2, tile: "bg-[#efe9fb] text-[#7c5cd6]" },
            { label: "Eligible Referrals", value: scopedReferrals, icon: Sparkles, tile: "bg-[#fdf0d9] text-[#ee9b12]" },
          ].map((k) => {
            const Icon = k.icon;
            return (
              <div key={k.label} className="card flex h-[92px] items-center gap-4 px-4">
                <span className={`grid size-13 shrink-0 place-items-center rounded-2xl ${k.tile}`}><Icon size={26} /></span>
                <div className="min-w-0">
                  <div className="text-[24px] leading-tight font-bold tabular-nums">{fmt(k.value)}</div>
                  <div className="truncate text-[13px] text-slate-700">{k.label}</div>
                </div>
              </div>
            );
          })}
        </section>

        <section className="grid gap-5 xl:grid-cols-2">
          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold">
                <Sparkles size={18} className="text-brand-600" /> Incoming Referrals for {scopedProgram.code}
              </h2>
              <Link href={`/eligibility?program=${scopedProgram.id}`} className="text-xs font-medium text-brand-700 hover:underline">Enroll All →</Link>
            </div>
            {uniqueEligible.length ? (
              <ul className="divide-y divide-line">
                {uniqueEligible.slice(0, 6).map((e) => (
                  <li key={e.beneficiary_id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <div className="min-w-0">
                      <Link href={`/beneficiaries/${e.beneficiary_id}`} className="font-medium hover:text-brand-700">{e.first_name} {e.last_name}</Link>
                      <div className="text-xs text-muted">{e.uid} · {e.district} · from {e.from_code}</div>
                    </div>
                    <span className="shrink-0 rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand-700">Age {e.age}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">No pending referrals for {scopedProgram.name}.</p>
            )}
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[17px] font-semibold">Active Learners in {scopedProgram.code}</h2>
              <Link href={`/programs/${scopedProgram.id}?status=in_progress`} className="text-xs font-medium text-brand-700 hover:underline">View Roster →</Link>
            </div>
            {activeRoster.length ? (
              <ul className="divide-y divide-line">
                {activeRoster.slice(0, 6).map((r) => (
                  <li key={r.enrollment_id} className="flex items-center gap-3 py-2.5 text-sm">
                    <div className="min-w-0 flex-1">
                      <Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">{r.first_name} {r.last_name}</Link>
                      <div className="text-xs text-muted">{r.cohort ?? "—"}</div>
                    </div>
                    <div className="w-28"><ProgressBar value={r.progress} /></div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">No active learners in {scopedProgram.name}.</p>
            )}
          </div>
        </section>

        <section className="grid gap-5 xl:grid-cols-[1.2fr_1fr_0.8fr]">
          <div className="card p-5">
            <h2 className="mb-3 text-[17px] font-semibold">{scopedProgram.code} Pathways</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <div className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">Fed By</div>
                {scopedData.pathwaysIn.length ? scopedData.pathwaysIn.map((p) => (
                  <Link key={p.id} href={`/programs/${p.from_id}`} className="mb-2 block rounded-lg border border-line px-3 py-2 text-sm hover:border-brand-300">
                    <div className="font-medium">{p.from_name}</div>
                    <div className="text-xs text-muted">{p.min_age ? `Age ${p.min_age}+` : "Completion required"}</div>
                  </Link>
                )) : <p className="text-xs text-muted">Entry-point program</p>}
              </div>
              <div>
                <div className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">Feeds Into</div>
                {scopedData.pathwaysOut.length ? scopedData.pathwaysOut.map((p) => (
                  <Link key={p.id} href={`/programs/${p.to_id}`} className="mb-2 block rounded-lg border border-line px-3 py-2 text-sm hover:border-brand-300">
                    <div className="font-medium">{p.to_name}</div>
                    <div className="text-xs text-muted">{p.min_age ? `Age ${p.min_age}+` : "Completion required"}</div>
                  </Link>
                )) : <p className="text-xs text-muted">Final stage</p>}
              </div>
            </div>
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold"><Bell size={18} className="fill-amber-400 text-amber-400" /> Program Alerts</h2>
              <Link href={`/eligibility?program=${scopedProgram.id}`} className="text-xs font-medium text-blue-600 hover:underline">View All</Link>
            </div>
            <ul className="space-y-2.5">
              {scopedAlerts.map((a) => (
                <li key={a.text}>
                  <Link href={a.href} className="flex items-center gap-2.5 rounded-lg text-[13px] text-slate-700 hover:text-brand-800">
                    <span className={`grid size-5 shrink-0 place-items-center rounded-full ${ALERT_BG[a.kind]} [&>svg]:size-3`}>{ALERT_ICON[a.kind]}</span>
                    <span className="flex-1">{a.n} {a.text}</span>
                    <span className="shrink-0 text-[11px] text-slate-400">{timeAgo(a.at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#e9f5ea] to-[#f4faf1] p-5 shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
            <Trophy size={36} className="text-brand-700" strokeWidth={1.8} />
            <div className="mt-4 text-[32px] leading-none font-bold text-brand-800 tabular-nums">{rate}%</div>
            <div className="mt-1.5 text-[13px] text-slate-700">{scopedProgram.code} Completion Rate</div>
            <div className="mt-2 text-xs text-muted">{scopedProgram.completed} completed · {scopedProgram.dropped} dropped</div>
          </div>
        </section>
      </div>
    );
  }

  // Field Officer Dashboard (registration + follow-up action queue)
  if (isField && fieldRecent) {
    const home = h!;
    const pendingList = [...new Map(fieldEligible.map((e) => [`${e.beneficiary_id}-${e.to_id}`, e])).values()];
    return (
      <div className="space-y-5">
        <section className="relative h-[236px] overflow-hidden rounded-3xl bg-gradient-to-r from-[#e2f1dc] via-[#eaf5e4] to-[#f3f8ef] shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
          <div className="absolute inset-y-0 right-0 hidden w-[56%] md:block">
            <Image src="/images/hero.jpg" alt="Nirmaan field operations" fill priority sizes="(min-width: 1024px) 56vw, 100vw" className="object-cover object-center" />
            <div className="absolute inset-y-0 left-0 w-2/5 bg-gradient-to-r from-[#e8f3e2] to-transparent" />
          </div>
          <div className="relative z-10 flex h-full max-w-[540px] flex-col justify-center px-6 sm:px-7">
            <div className="flex items-center gap-3 text-[15px] font-semibold text-brand-700">
              Field Operations · {ROLE_LABEL[user.role]}
              <span className="h-[2px] w-9 rounded bg-brand-700" />
            </div>
            <h1 className="mt-2.5 text-[26px] leading-[1.15] font-bold tracking-tight text-ink sm:text-[32px]">
              Welcome back, {user.name.split(" ")[0]}
            </h1>
            <p className="mt-2.5 max-w-[420px] text-[14px] leading-snug text-slate-700">
              Register new beneficiaries, update enrollment progress, and follow up on {pendingList.length} pending referrals.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href="/beneficiaries/new" className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-900">
                <UserPlus size={16} /> Register Beneficiary
              </Link>
              <Link href="/eligibility" className="inline-flex items-center gap-2 rounded-full bg-white/85 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                {pendingList.length} Pending Referrals
              </Link>
            </div>
          </div>
        </section>

        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {(Object.keys(KPI_STYLE) as (keyof typeof KPI_STYLE)[]).map((key) => {
            const s = KPI_STYLE[key];
            const k = home.kpis[key];
            const Icon = s.icon;
            return (
              <div key={key} className="card relative flex h-[92px] items-center gap-4 overflow-hidden px-4">
                <span className={`grid size-14 shrink-0 place-items-center rounded-2xl ${s.tile}`}><Icon size={28} strokeWidth={1.9} /></span>
                <div className="relative z-10 min-w-0">
                  <div className="text-[24px] leading-tight font-bold tabular-nums">{fmt(k.value)}</div>
                  <div className="truncate text-[13px] text-slate-700">{s.label}</div>
                </div>
                <div className="absolute right-0 bottom-0 h-11 w-[42%] opacity-90"><Sparkline data={k.spark} color={s.color} id={`field-${key}`} /></div>
              </div>
            );
          })}
        </section>

        <section className="grid gap-5 xl:grid-cols-2">
          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold"><Sparkles size={18} className="text-brand-600" /> Referrals Needing Follow-Up</h2>
              <Link href="/eligibility" className="text-xs font-medium text-brand-700 hover:underline">Open Referrals →</Link>
            </div>
            <ul className="divide-y divide-line">
              {pendingList.slice(0, 6).map((r) => (
                <li key={`${r.beneficiary_id}-${r.to_id}`} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <div className="min-w-0">
                    <Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">{r.first_name} {r.last_name}</Link>
                    <div className="text-xs text-muted">{r.uid} · {r.district} · {r.from_code} → {r.to_code}</div>
                  </div>
                  <span className="shrink-0 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700">Eligible</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[17px] font-semibold">Recent Registrations</h2>
              <Link href="/beneficiaries" className="text-xs font-medium text-brand-700 hover:underline">All Beneficiaries →</Link>
            </div>
            <ul className="divide-y divide-line">
              {fieldRecent.rows.slice(0, 6).map((b) => (
                <li key={b.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <div className="min-w-0">
                    <Link href={`/beneficiaries/${b.id}`} className="font-medium hover:text-brand-700">{b.first_name} {b.last_name}</Link>
                    <div className="text-xs text-muted">{b.uid} · {b.district}</div>
                  </div>
                  <span className="shrink-0 text-xs text-muted">{b.current ?? "Registered"}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>
    );
  }

  // Staff Dashboard (Admin)
  const home = h!;
  const visibleAlerts = home.alerts;
  const activePrograms = programs.filter((p) => p.status === "active");

  return (
    <div className="space-y-5">
      {/* ── Hero ── */}
      <section className="relative h-[252px] overflow-hidden rounded-3xl bg-gradient-to-r from-[#e2f1dc] via-[#eaf5e4] to-[#f3f8ef] shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
        <div className="absolute inset-y-0 right-0 hidden w-[63%] md:block">
          <Image src="/images/hero.jpg" alt="Smiling students from Nirmaan's School Adoption Program" fill priority sizes="(min-width: 1024px) 63vw, 100vw" className="object-cover object-center" />
          <div className="absolute inset-y-0 left-0 w-2/5 bg-gradient-to-r from-[#e8f3e2] to-transparent" />
        </div>
        <div className="relative z-10 flex h-full max-w-[520px] flex-col justify-center px-6 sm:px-7">
          <div className="flex items-center gap-3 text-[17px] font-semibold text-brand-700">
            Nirmaan Pathways · {ROLE_LABEL[user.role]}
            <span className="h-[2px] w-9 rounded bg-brand-700" />
            <span className="h-[2px] w-11 rounded bg-brand-300" />
          </div>
          <h1 className="mt-3 text-[28px] leading-[1.15] font-bold tracking-tight text-ink sm:text-[34px]">
            {isViewer ? <>Your Learning Journey.<br />Our Collective Impact.</> : <>Tracking Every Journey.<br />Building a Brighter Future.</>}
          </h1>
          <p className="mt-3 max-w-[400px] text-[15px] leading-snug text-slate-700">
            {isViewer
              ? "View Nirmaan's organization-wide impact alongside your personal program progress."
              : scopedProgram
                ? `Managing ${scopedProgram.name} (${scopedProgram.code}) — track cohorts, progress, and incoming referrals.`
                : isField
                  ? "Register beneficiaries, update program progress, and follow up on next-stage referrals."
                  : "A unified view of every beneficiary across our programs — from education to employment."}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {isViewer ? (
              own ? (
                <Link href={`/beneficiaries/${own.b.id}`} className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  My Journey <ArrowRight size={17} />
                </Link>
              ) : (
                <Link href="/programs" className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  Explore Programs <ArrowRight size={17} />
                </Link>
              )
            ) : scopedProgram ? (
              <>
                <Link href={`/programs/${scopedProgram.id}`} className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  Open {scopedProgram.code} Roster <ArrowRight size={17} />
                </Link>
                <Link href={`/eligibility?program=${scopedProgram.id}`} className="inline-flex items-center gap-2 rounded-full bg-white/80 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                  {scopedReferrals} Referrals Ready
                </Link>
              </>
            ) : (
              <>
                <Link href={isField ? "/beneficiaries/new" : "/beneficiaries"} className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-900">
                  {isField ? <><UserPlus size={17} /> Register Beneficiary</> : <>Explore Journey <ArrowRight size={17} /></>}
                </Link>
                {can(user, "beneficiary:write") && !isField && (
                  <Link href="/beneficiaries/new" className="inline-flex items-center gap-2 rounded-full bg-white/80 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                    <UserPlus size={16} /> Register
                  </Link>
                )}
                {isField && (
                  <Link href="/eligibility" className="inline-flex items-center gap-2 rounded-full bg-white/80 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                    Pending Referrals
                  </Link>
                )}
              </>
            )}
          </div>
        </div>
      </section>

      {/* ── Scoped Program Manager summary ── */}
      {scopedProgram && (
        <section className="card flex flex-wrap items-center justify-between gap-4 border-l-4 border-l-brand-700 p-4">
          <div>
            <div className="text-xs font-semibold tracking-wide text-brand-700 uppercase">Your Assigned Program · Stage {scopedProgram.stage}</div>
            <div className="text-lg font-semibold text-ink">{scopedProgram.name} ({scopedProgram.code})</div>
          </div>
          <div className="flex flex-wrap gap-6 text-center">
            <div><div className="text-xl font-bold tabular-nums">{scopedProgram.active}</div><div className="text-xs text-muted">Active</div></div>
            <div><div className="text-xl font-bold tabular-nums">{scopedProgram.completed}</div><div className="text-xs text-muted">Completed</div></div>
            <div><div className="text-xl font-bold text-brand-700 tabular-nums">{scopedReferrals}</div><div className="text-xs text-muted">Eligible Referrals</div></div>
          </div>
        </section>
      )}

      {/* ── KPI cards ── */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {(Object.keys(KPI_STYLE) as (keyof typeof KPI_STYLE)[]).map((key) => {
          const s = KPI_STYLE[key];
          const k = home.kpis[key];
          const Icon = s.icon;
          return (
            <div key={key} className="card relative flex h-[92px] items-center gap-4 overflow-hidden px-4">
              <span className={`grid size-14 shrink-0 place-items-center rounded-2xl ${s.tile}`}><Icon size={28} strokeWidth={1.9} /></span>
              <div className="relative z-10 min-w-0">
                <div className="text-[24px] leading-tight font-bold tabular-nums">{fmt(k.value)}</div>
                <div className="truncate text-[13px] text-slate-700">{s.label}</div>
              </div>
              {k.growth != null && (
                <span className="absolute top-3 right-4 inline-flex items-center gap-0.5 text-[13px] font-semibold text-brand-700" title="Change over the last 6 months">
                  <ArrowUp size={14} strokeWidth={2.5} className={k.growth < 0 ? "rotate-180 text-red-500" : ""} />{Math.abs(k.growth)}%
                </span>
              )}
              <div className="absolute right-0 bottom-0 h-11 w-[42%] opacity-90"><Sparkline data={k.spark} color={s.color} id={key} /></div>
            </div>
          );
        })}
      </section>

      {/* ── Funnel · Journey in focus · Alerts ── */}
      <section className="grid gap-5 xl:grid-cols-[1fr_1.3fr_0.95fr]">
        <div className="card p-5">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-[17px] font-semibold"><BarChart3 size={20} className="text-brand-600" /> Beneficiary Funnel</h2>
            <Link href="/reports" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">View Details <ArrowRight size={13} /></Link>
          </div>
          <div className="space-y-1.5">
            {home.funnel.map((f, i) => (
              <div key={f.label} className="grid grid-cols-[minmax(0,58%)_1fr] items-center gap-2">
                <div className="flex justify-center">
                  <div
                    className="grid h-11 place-items-center text-[17px] font-bold text-white tabular-nums"
                    style={{
                      width: `${FUNNEL[i].w}%`,
                      background: FUNNEL[i].bg,
                      clipPath: "polygon(0 0, 100% 0, 92% 100%, 8% 100%)",
                      borderRadius: i === 0 ? "14px 14px 4px 4px" : i === home.funnel.length - 1 ? "4px 4px 14px 14px" : 4,
                    }}
                  >
                    {fmt(f.n)}
                  </div>
                </div>
                <div className="flex items-center gap-2 text-[13px] text-slate-700">
                  <span className="h-px w-5 border-t border-dashed border-slate-300" />
                  {f.label}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-[17px] font-semibold">
              <BriefcaseBusiness size={20} className="text-brand-600" /> Program Pipeline &amp; Capacity
            </h2>
            <Link href="/programs" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">All Programs <ArrowRight size={13} /></Link>
          </div>
          <div className="space-y-3">
            {activePrograms.map((p) => {
              const closed = p.completed + p.dropped;
              const rate = closed ? Math.round((100 * p.completed) / closed) : 0;
              const fill = p.capacity ? Math.min(100, Math.round((100 * p.active) / p.capacity)) : null;
              return (
                <Link key={p.id} href={`/programs/${p.id}`} className="block rounded-xl border border-line p-3.5 transition hover:border-brand-300 hover:bg-slate-50/60">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="text-[11px] font-semibold text-muted">STAGE {p.stage} · {p.code}</span>
                      <div className="font-semibold text-ink">{p.name}</div>
                    </div>
                    <div className="text-right text-xs">
                      <div className="font-semibold text-brand-700 tabular-nums">{rate}% completion</div>
                      <div className="text-muted tabular-nums">{fmt(p.active)} active · {fmt(p.completed)} done</div>
                    </div>
                  </div>
                  {fill != null && (
                    <div className="mt-2.5">
                      <div className="mb-1 flex justify-between text-[11px] text-muted">
                        <span>Capacity utilization</span>
                        <span className="tabular-nums">{fmt(p.active)} / {fmt(p.capacity!)} ({fill}%)</span>
                      </div>
                      <ProgressBar value={fill} />
                    </div>
                  )}
                </Link>
              );
            })}
          </div>
        </div>

        <div className="flex flex-col gap-5">
          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold"><Bell size={19} className="fill-amber-400 text-amber-400" /> {isViewer ? "My Updates" : "Alerts & Actions"}</h2>
              {can(user, "eligibility:view") && (
                <Link href={scopedProgram ? `/eligibility?program=${scopedProgram.id}` : "/eligibility"} className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline">View All <ArrowRight size={13} /></Link>
              )}
            </div>
            <ul className="space-y-2.5">
              {visibleAlerts.map((a) => (
                <li key={a.text}>
                  <Link href={a.href} className="flex items-center gap-2.5 rounded-lg text-[13px] text-slate-700 hover:text-brand-800">
                    <span className={`grid size-5 shrink-0 place-items-center rounded-full ${ALERT_BG[a.kind]} [&>svg]:size-3`}>{ALERT_ICON[a.kind]}</span>
                    <span className="flex-1">{a.n} {a.text}</span>
                    <span className="shrink-0 text-[11px] text-slate-400">{timeAgo(a.at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="relative min-h-[138px] flex-1 overflow-hidden rounded-2xl bg-gradient-to-r from-[#e6f3df] to-[#eef7e9] shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
            <div className="absolute inset-y-0 right-0 w-[58%]">
              <Image src="/images/promo.jpg" alt="Nirmaan youth" fill sizes="240px" className="object-cover object-left" />
              <div className="absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-[#e6f3df] to-transparent" />
            </div>
            <div className="relative z-10 max-w-[55%] p-5">
              <div className="text-[18px] leading-tight font-bold text-ink">Empowering Young India</div>
              <p className="mt-1.5 text-[13px] leading-snug text-slate-700">Together, we build stronger futures.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ── Impact analytics · Program-wise progress · Overall rate ── */}
      <section className="grid gap-5 xl:grid-cols-[1.95fr_1fr_0.75fr]">
        <div className="card relative p-5">
          <h2 className="mb-3 flex items-center gap-2 text-[17px] font-semibold"><BarChart3 size={20} className="text-brand-600" /> Impact Analytics</h2>
          <ImpactChart data={home.transition} />
        </div>

        <div className="card p-5">
          <h2 className="mb-4 text-[15px] font-semibold">Program-wise Progress</h2>
          <div className="flex items-center gap-5">
            <div className="size-[120px] shrink-0"><ProgramDonut data={home.share} /></div>
            <ul className="flex-1 space-y-3">
              {home.share.map((s, i) => (
                <li key={s.code} className="flex items-center gap-2 text-[13px]">
                  <span className="size-2.5 rounded-full" style={{ background: SHARE_COLORS[i] }} />
                  <span className="flex-1 text-slate-700">{s.name.replace(" Program", "")}</span>
                  <span className="font-semibold tabular-nums">{s.pct}%</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#e9f5ea] to-[#f4faf1] p-5 shadow-[0_2px_10px_rgba(16,24,40,0.06)]">
          <Trophy size={40} className="text-brand-700" strokeWidth={1.8} />
          <div className="mt-4 text-[32px] leading-none font-bold text-brand-800 tabular-nums">{Math.round(home.rateNow)}%</div>
          <div className="mt-1.5 text-[13px] text-slate-700">Overall Transition Rate</div>
          <div className="absolute right-5 bottom-5 flex flex-col items-end">
            <ChartNoAxesColumnIncreasing size={36} className="text-brand-500" />
            {home.rateChange != null && (
              <span className={`mt-1 inline-flex items-center text-[13px] font-semibold ${home.rateChange >= 0 ? "text-brand-700" : "text-red-500"}`} title="Change vs 6 months ago (percentage points)">
                <ArrowUp size={14} strokeWidth={2.5} className={home.rateChange < 0 ? "rotate-180" : ""} />{Math.abs(home.rateChange)}%
              </span>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
