import Link from "next/link";
import { Plus } from "lucide-react";
import { listPrograms } from "@/lib/data";
import { PageHeader, StatusBadge, programColor } from "@/components/ui";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";

export const metadata = { title: "Programs" };

export default async function ProgramsPage() {
  const [user, programs] = await Promise.all([requireUser(), listPrograms()]);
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
          return (
            <Link key={p.id} href={`/programs/${p.id}`} className="card flex flex-col p-5 transition hover:border-slate-300 hover:shadow-sm">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-2 text-xs font-semibold text-muted">
                  <span className="size-2.5 rounded-full" style={{ background: programColor(i) }} />
                  STAGE {p.stage} · {p.code}
                </span>
                <StatusBadge status={p.status} />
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
    </>
  );
}
