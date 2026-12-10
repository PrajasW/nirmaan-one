import { Download } from "lucide-react";
import { getReports, listPrograms } from "@/lib/data";
import { Card, PageHeader, Stat, programColor } from "@/components/ui";
import { Forbidden } from "@/components/forbidden";
import { GenderChart, YearlyCompletions } from "@/components/charts";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";

export const metadata = { title: "Analytics" };

export default async function ReportsPage() {
  const user = await requireUser();
  if (!can(user, "reports:view")) return <Forbidden what="organization analytics" />;
  const [r, programs] = await Promise.all([getReports(), listPrograms()]);
  const progs = programs.map((p, i) => ({ code: p.code, color: programColor(i) }));
  const years = [...new Set(r.yearly.map((y) => y.year))].sort();
  const yearly = years.map((year) => ({
    year: String(year),
    ...Object.fromEntries(progs.map((p) => [p.code, r.yearly.find((y) => y.year === year && y.code === p.code)?.completions ?? 0])),
  }));
  const totalMoved = r.transitions.reduce((s, t) => s + t.moved, 0);
  const totals = r.performance.reduce((a, p) => ({ completed: a.completed + p.completed, dropped: a.dropped + p.dropped }), { completed: 0, dropped: 0 });

  return (
    <>
      <PageHeader
        title="Analytics"
        subtitle="Program performance, completion rates and how beneficiaries move between interventions"
        actions={
          can(user, "data:export") && <>
            <a href="/api/export?type=performance" className="btn-secondary"><Download size={16} /> Performance CSV</a>
            <a href="/api/export?type=enrollments" className="btn-secondary"><Download size={16} /> Enrollments CSV</a>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Overall completion rate" value={`${Math.round((100 * totals.completed) / Math.max(1, totals.completed + totals.dropped))}%`} hint="Completed ÷ (completed + dropped)" />
        <Stat label="Program-to-program transitions" value={totalMoved} hint="Completed one, then joined the next" />
        <Stat label="Placed via Impact Hiring" value={r.placement.placed} />
        <Stat label="Avg. starting salary" value={r.placement.avg_salary ? `₹${r.placement.avg_salary.toLocaleString("en-IN")}` : "—"}
          hint={r.placement.min_salary ? `Range ₹${r.placement.min_salary.toLocaleString("en-IN")} – ₹${r.placement.max_salary?.toLocaleString("en-IN")}/month` : undefined} />
      </div>

      <Card className="mt-6" title="Program performance" bodyClass="p-0">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr>
                <th className="th">Program</th><th className="th text-right">Enrolled</th><th className="th text-right">Active</th>
                <th className="th text-right">Completed</th><th className="th text-right">Dropped</th><th className="th">Completion rate</th>
                <th className="th text-right">Avg. progress (active)</th><th className="th text-right">Avg. days to complete</th><th className="th text-right">Female share</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {r.performance.map((p, i) => (
                <tr key={p.id}>
                  <td className="td"><span className="inline-flex items-center gap-2 font-medium"><span className="size-2.5 rounded-full" style={{ background: programColor(i) }} />{p.name}</span></td>
                  <td className="td text-right tabular-nums">{p.total}</td>
                  <td className="td text-right tabular-nums">{p.active}</td>
                  <td className="td text-right tabular-nums">{p.completed}</td>
                  <td className="td text-right tabular-nums">{p.dropped}</td>
                  <td className="td">
                    {p.completion_rate == null ? "—" : (
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${p.completion_rate}%` }} /></div>
                        <span className="text-xs tabular-nums">{p.completion_rate}%</span>
                      </div>
                    )}
                  </td>
                  <td className="td text-right tabular-nums">{p.avg_progress == null ? "—" : `${p.avg_progress}%`}</td>
                  <td className="td text-right tabular-nums">{p.avg_days ?? "—"}</td>
                  <td className="td text-right tabular-nums">{p.total ? `${Math.round((100 * p.female) / p.total)}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="mt-6" title="Beneficiary transitions" subtitle="Who completed a program and went on to the next intervention (next hop only)">
        {r.transitions.length ? (
          <div className="space-y-3">
            {r.transitions.map((t) => {
              const pct = Math.round((100 * t.moved) / Math.max(1, t.completed_from));
              return (
                <div key={`${t.from_code}-${t.to_code}`} className="grid items-center gap-3 sm:grid-cols-12">
                  <div className="text-sm sm:col-span-5">
                    <span className="font-medium">{t.from_name}</span> <span className="text-slate-400">→</span> <span className="font-medium">{t.to_name}</span>
                  </div>
                  <div className="sm:col-span-5">
                    <div className="h-2.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full" style={{ width: `${pct}%`, background: "var(--series-1)" }} /></div>
                  </div>
                  <div className="text-right text-sm tabular-nums sm:col-span-2">
                    <span className="font-semibold">{t.moved}</span> <span className="text-xs text-muted">of {t.completed_from} ({pct}%)</span>
                  </div>
                </div>
              );
            })}
          </div>
        ) : <p className="text-sm text-muted">No transitions recorded yet.</p>}
      </Card>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Completions per year" subtitle="By program"><YearlyCompletions data={yearly} programs={progs} /></Card>
        <Card title="Gender split by program" subtitle="All-time enrollments"><GenderChart data={r.gender} /></Card>
      </div>
    </>
  );
}
