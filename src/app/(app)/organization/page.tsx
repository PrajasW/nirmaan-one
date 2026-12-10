import Link from "next/link";
import { ArrowRight, Briefcase, BriefcaseBusiness, Building2, GraduationCap, Map as MapIcon, Users } from "lucide-react";
import { getHome, listPrograms } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { Card, PageHeader } from "@/components/ui";
import { ProgramDonut, SHARE_COLORS } from "@/components/home-charts";

export const metadata = { title: "Organization" };

const fmt = (n: number) => n.toLocaleString("en-IN");

const FUNNEL = [
  { bg: "#0f7a3e", w: 100 },
  { bg: "#5cb85c", w: 84 },
  { bg: "#f6b73c", w: 68 },
  { bg: "#8e6fe0", w: 52 },
];

export default async function OrganizationPage() {
  const [, h, programs] = await Promise.all([requireUser(), getHome(), listPrograms()]);
  const activePrograms = programs.filter((p) => p.status === "active");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nirmaan Organization"
        subtitle="How Nirmaan supports learners from school education to skilling and meaningful employment"
        actions={
          <>
            <Link href="/programs" className="btn-secondary">Explore Programs</Link>
            <Link href="/map" className="btn-primary"><MapIcon size={16} /> Where We Work</Link>
          </>
        }
      />

      <Card className="bg-gradient-to-r from-[#e2f1dc] via-[#eaf5e4] to-[#f3f8ef]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-2 text-xs font-semibold tracking-wide text-brand-700 uppercase">
              <Building2 size={14} /> Our 3-Stage Pathway
            </div>
            <h2 className="mt-1 text-xl font-bold text-ink">One continuous journey — from classroom to career</h2>
            <p className="mt-1.5 text-sm text-slate-700">
              Nirmaan connects every stage of support under one Nirmaan ID so students never lose momentum when graduating from one program to the next.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium text-brand-900">
            {activePrograms.map((p, i) => (
              <span key={p.id} className="flex items-center gap-2">
                <Link href={`/programs/${p.id}`} className="rounded-full bg-white px-3.5 py-1.5 shadow-sm transition hover:bg-brand-50">
                  {p.name}
                </Link>
                {i < activePrograms.length - 1 && <ArrowRight size={14} className="text-brand-700" />}
              </span>
            ))}
          </div>
        </div>
      </Card>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "Learners Supported", value: h.kpis.total.value, icon: Users, tile: "bg-[#e3f4e7] text-[#1f8a48]" },
          { label: "Completed School", value: h.kpis.school.value, icon: GraduationCap, tile: "bg-[#e3edfb] text-[#2f6fd6]" },
          { label: "Joined Skilling", value: h.kpis.skill.value, icon: BriefcaseBusiness, tile: "bg-[#efe9fb] text-[#7c5cd6]" },
          { label: "Placed in Jobs", value: h.kpis.placed.value, icon: Briefcase, tile: "bg-[#fdf0d9] text-[#ee9b12]" },
        ].map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className="card flex items-center gap-4 p-4">
              <span className={`grid size-12 shrink-0 place-items-center rounded-2xl ${k.tile}`}><Icon size={24} /></span>
              <div>
                <div className="text-2xl font-bold tabular-nums">{fmt(k.value)}</div>
                <div className="text-xs text-slate-600">{k.label}</div>
              </div>
            </div>
          );
        })}
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <Card title="Community Pathway Reach" subtitle="How learners progress across Nirmaan's interventions">
          <div className="space-y-2">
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
        </Card>

        <Card title="Program-wise Participation" subtitle="Share of enrollments across active interventions">
          <div className="flex items-center gap-6 py-2">
            <div className="size-[140px] shrink-0"><ProgramDonut data={h.share} /></div>
            <ul className="flex-1 space-y-3">
              {h.share.map((s, i) => (
                <li key={s.code} className="flex items-center gap-2 text-sm">
                  <span className="size-2.5 rounded-full" style={{ background: SHARE_COLORS[i] }} />
                  <span className="flex-1 text-slate-700">{s.name.replace(" Program", "")}</span>
                  <span className="font-semibold tabular-nums">{s.pct}%</span>
                </li>
              ))}
            </ul>
          </div>
        </Card>
      </section>
    </div>
  );
}
