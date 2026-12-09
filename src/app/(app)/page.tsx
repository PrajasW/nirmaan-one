import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight, ArrowUp, BarChart3, Bell, Briefcase, BriefcaseBusiness, Check, ChartNoAxesColumnIncreasing, GraduationCap,
  Lightbulb, Star, Trophy, UserPlus, Users,
} from "lucide-react";
import { getHome, listPrograms } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";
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
  const [user, h, programs] = await Promise.all([requireUser(), getHome(), listPrograms()]);
  const focus = h.focus;
  const nextProgram = h.focusNext;

  // Stepper: every program in lifecycle order, then "Alumni".
  const steps = focus
    ? [
        ...programs
          .filter((p) => p.status === "active")
          .map((p) => {
            const e = focus.journey.find((j) => j.program_id === p.id);
            const isNext = nextProgram?.to_id === p.id;
            const state: "done" | "current" | "next" | "todo" | "dropped" =
              e?.status === "completed" ? "done" : e?.status === "dropped" ? "dropped" : e ? "current" : isNext ? "next" : "todo";
            return { key: String(p.id), label: p.name.replace(" Program", ""), state, when: e ? years(e.enrolled_at, e.completed_at) : state === "todo" ? "(Upcoming)" : "" };
          })
          // Hide programs this person skipped entirely (e.g. joined directly at skilling).
          .filter((s, i, all) => s.state !== "todo" || all.slice(i + 1).every((x) => x.state === "todo")),
        { key: "alumni", label: "Alumni", state: "todo" as const, when: "(Upcoming)" },
      ]
    : [];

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
            Nirmaan Pathways
            <span className="h-[2px] w-9 rounded bg-brand-700" />
            <span className="h-[2px] w-11 rounded bg-brand-300" />
          </div>
          <h1 className="mt-3 text-[28px] leading-[1.15] font-bold tracking-tight text-ink sm:text-[34px]">
            Tracking Every Journey.<br />Building a Brighter Future.
          </h1>
          <p className="mt-3 max-w-[400px] text-[15px] leading-snug text-slate-700">
            A unified view of every beneficiary across our programs — from education to employment.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href="/beneficiaries" className="inline-flex items-center gap-2 rounded-full bg-brand-800 px-5 py-2.5 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-900">
              Explore Journey <ArrowRight size={17} />
            </Link>
            {can(user, "beneficiary:write") && (
              <Link href="/beneficiaries/new" className="inline-flex items-center gap-2 rounded-full bg-white/80 px-4 py-2.5 text-sm font-medium text-brand-800 backdrop-blur transition hover:bg-white">
                <UserPlus size={16} /> Register
              </Link>
            )}
          </div>
        </div>
      </section>

      {/* ── KPI cards ── */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {(Object.keys(KPI_STYLE) as (keyof typeof KPI_STYLE)[]).map((key) => {
          const s = KPI_STYLE[key];
          const k = h.kpis[key];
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
            {h.funnel.map((f, i) => (
              <div key={f.label} className="grid grid-cols-[minmax(0,58%)_1fr] items-center gap-2">
                <div className="flex justify-center">
                  <div
                    className="grid h-11 place-items-center text-[17px] font-bold text-white tabular-nums"
                    style={{
                      width: `${FUNNEL[i].w}%`,
                      background: FUNNEL[i].bg,
                      clipPath: "polygon(0 0, 100% 0, 92% 100%, 8% 100%)",
                      borderRadius: i === 0 ? "14px 14px 4px 4px" : i === h.funnel.length - 1 ? "4px 4px 14px 14px" : 4,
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
          <h2 className="mb-4 flex items-center gap-2 text-[17px] font-semibold"><Star size={20} className="fill-amber-400 text-amber-400" /> Journey in Focus</h2>
          {focus ? (
            <>
              <div className="flex items-center gap-4">
                <span className="grid size-[84px] shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-500 to-brand-800 text-2xl font-semibold text-white ring-4 ring-brand-100">
                  {focus.b.first_name[0]}{focus.b.last_name[0]}
                </span>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link href={`/beneficiaries/${focus.b.id}`} className="text-[19px] font-semibold hover:text-brand-700">{focus.b.first_name} {focus.b.last_name}</Link>
                    <span className="rounded-full bg-brand-100 px-3 py-0.5 text-xs font-semibold text-brand-700">On Track</span>
                  </div>
                  <div className="mt-1 text-[13px] text-slate-600">Nirmaan ID: {focus.b.uid}</div>
                  <div className="text-[13px] text-slate-600">Age: {focus.b.age} &nbsp;|&nbsp; {focus.b.district}, {focus.b.state === "Telangana" ? "TS" : focus.b.state === "Andhra Pradesh" ? "AP" : focus.b.state}</div>
                </div>
              </div>

              <ol className="relative mt-6 grid" style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}>
                {steps.map((s, i) => (
                  <li key={s.key} className="relative flex flex-col items-center text-center">
                    {i < steps.length - 1 && <span className="absolute top-3 left-1/2 h-px w-full border-t border-dashed border-slate-300" />}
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

              {nextProgram && (
                <Link href={`/beneficiaries/${focus.b.id}`} className="mt-5 flex items-center gap-3 rounded-xl bg-brand-50 px-4 py-3 text-[13px] transition hover:bg-brand-100">
                  <Lightbulb size={18} className="text-brand-600" />
                  <span className="flex-1"><b className="text-brand-700">Recommendation:</b> Refer to {nextProgram.to_name}</span>
                  <ArrowRight size={16} className="text-slate-500" />
                </Link>
              )}
            </>
          ) : (
            <p className="text-sm text-muted">No beneficiaries awaiting a next-stage referral.</p>
          )}
        </div>

        <div className="flex flex-col gap-5">
          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-[17px] font-semibold"><Bell size={19} className="fill-amber-400 text-amber-400" /> Alerts &amp; Actions</h2>
              <Link href="/eligibility" className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline">View All <ArrowRight size={13} /></Link>
            </div>
            <ul className="space-y-2.5">
              {h.alerts.map((a) => (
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
          <ImpactChart data={h.transition} />
        </div>

        <div className="card p-5">
          <h2 className="mb-4 text-[15px] font-semibold">Program-wise Progress</h2>
          <div className="flex items-center gap-5">
            <div className="size-[120px] shrink-0"><ProgramDonut data={h.share} /></div>
            <ul className="flex-1 space-y-3">
              {h.share.map((s, i) => (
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
          <div className="mt-4 text-[32px] leading-none font-bold text-brand-800 tabular-nums">{Math.round(h.rateNow)}%</div>
          <div className="mt-1.5 text-[13px] text-slate-700">Overall Transition Rate</div>
          <div className="absolute right-5 bottom-5 flex flex-col items-end">
            <ChartNoAxesColumnIncreasing size={36} className="text-brand-500" />
            {h.rateChange != null && (
              <span className={`mt-1 inline-flex items-center text-[13px] font-semibold ${h.rateChange >= 0 ? "text-brand-700" : "text-red-500"}`} title="Change vs 6 months ago (percentage points)">
                <ArrowUp size={14} strokeWidth={2.5} className={h.rateChange < 0 ? "rotate-180" : ""} />{Math.abs(h.rateChange)}%
              </span>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
