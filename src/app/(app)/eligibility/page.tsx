import Link from "next/link";
import { CalendarClock, Sparkles } from "lucide-react";
import { getEligible, getUpcomingEligible, listPrograms, type EligibleRow } from "@/lib/data";
import { bulkEnroll } from "@/app/actions";
import { Card, Empty, PageHeader, fmtDate, programColor } from "@/components/ui";
import { SubmitButton } from "@/components/submit-button";
import { requireUser } from "@/lib/session";
import { canActOnProgram } from "@/lib/rbac";

export const metadata = { title: "Referrals" };

export default async function EligibilityPage({ searchParams }: { searchParams: Promise<{ program?: string }> }) {
  const { program } = await searchParams;
  const [user, eligible, upcoming, programs] = await Promise.all([requireUser(), getEligible(), getUpcomingEligible(), listPrograms()]);
  const idx = new Map(programs.map((p, i) => [p.id, i]));

  // One row per (beneficiary, target program) — a person may qualify via several feeder programs.
  const dedupe = (rows: EligibleRow[]) => [...new Map(rows.map((r) => [`${r.beneficiary_id}-${r.to_id}`, r])).values()];
  const all = dedupe(eligible);
  const targets = programs.filter((p) => all.some((r) => r.to_id === p.id));
  const active = targets.find((t) => t.name === program || String(t.id) === program) ?? targets[0];
  const rows = active ? all.filter((r) => r.to_id === active.id) : [];
  const soon = dedupe(upcoming);
  const canEnroll = !!active && canActOnProgram(user, active.id);

  return (
    <>
      <PageHeader
        title="Referrals"
        subtitle="Beneficiaries who completed one program and now qualify for the next stage of support, detected automatically from pathway rules."
      />

      {targets.length === 0 ? (
        <Card><Empty>Nobody is currently waiting for a next-stage program. 🎉</Empty></Card>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2">
            {targets.map((t) => {
              const count = all.filter((r) => r.to_id === t.id).length;
              const on = t.id === active?.id;
              return (
                <Link key={t.id} href={`?program=${t.id}`}
                  className={`inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm transition ${on ? "border-brand-700 bg-brand-700 text-white" : "border-line bg-white hover:border-slate-300"}`}>
                  <span className="size-2.5 rounded-full ring-2 ring-white" style={{ background: programColor(idx.get(t.id) ?? 9) }} />
                  {t.name}
                  <span className={`rounded-full px-2 text-xs font-semibold ${on ? "bg-white/20" : "bg-slate-100"}`}>{count}</span>
                </Link>
              );
            })}
          </div>

          <form action={bulkEnroll}>
            <input type="hidden" name="programId" value={active?.id} />
            <Card
              bodyClass="p-0"
              title={<span className="inline-flex items-center gap-2"><Sparkles size={16} className="text-brand-600" /> Eligible for {active?.name}</span>}
              subtitle={canEnroll ? "Select beneficiaries and enroll them into the next cohort in one step" : "Read-only for your role"}
              actions={canEnroll && <SubmitButton pendingText="Enrolling…">Enroll selected</SubmitButton>}
            >
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="border-b border-line bg-slate-50/60">
                    <tr>
                      <th className="th w-10"><span className="sr-only">Select</span></th>
                      <th className="th">Beneficiary</th><th className="th">Age</th><th className="th">District</th>
                      <th className="th">Qualified via</th><th className="th">Completed on</th><th className="th">Waiting</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {rows.map((r) => {
                      const days = Math.floor((Date.now() - new Date(r.completed_at).getTime()) / 86_400_000);
                      return (
                        <tr key={`${r.beneficiary_id}-${r.to_id}`} className="hover:bg-slate-50/70">
                          <td className="td">{canEnroll && <input type="checkbox" name="beneficiaryIds" value={r.beneficiary_id} defaultChecked className="size-4 accent-brand-700" />}</td>
                          <td className="td">
                            <Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">{r.first_name} {r.last_name}</Link>
                            <div className="font-mono text-xs text-muted">{r.uid}</div>
                          </td>
                          <td className="td tabular-nums">{r.age}</td>
                          <td className="td">{r.district}</td>
                          <td className="td text-sm">{r.from_name}</td>
                          <td className="td text-xs whitespace-nowrap text-muted">{fmtDate(r.completed_at)}</td>
                          <td className="td text-xs whitespace-nowrap">
                            <span className={days > 180 ? "font-medium text-amber-700" : "text-muted"}>{days} days</span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          </form>
        </>
      )}

      <Card className="mt-6" bodyClass="p-0"
        title={<span className="inline-flex items-center gap-2"><CalendarClock size={16} className="text-slate-500" /> Becoming eligible soon</span>}
        subtitle="Completed a feeder program but below the age threshold — plan outreach ahead of time">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr><th className="th">Beneficiary</th><th className="th">Age</th><th className="th">Next program</th><th className="th">Eligible from</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {soon.slice(0, 25).map((r) => (
                <tr key={`${r.beneficiary_id}-${r.to_id}`}>
                  <td className="td"><Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">{r.first_name} {r.last_name}</Link></td>
                  <td className="td tabular-nums">{r.age}</td>
                  <td className="td">{r.to_name}</td>
                  <td className="td text-xs">{fmtDate(r.eligible_on)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!soon.length && <Empty>No upcoming transitions in the next two years.</Empty>}
        </div>
      </Card>
    </>
  );
}
