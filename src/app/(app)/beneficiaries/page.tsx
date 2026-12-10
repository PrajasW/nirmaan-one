import Link from "next/link";
import { redirect } from "next/navigation";
import { Download, FileSpreadsheet, Search, UserPlus } from "lucide-react";
import { getBeneficiaryByEmail, listBeneficiaries, listPrograms } from "@/lib/data";
import { Card, Empty, PageHeader, fmtDate, fmtNum } from "@/components/ui";
import { Forbidden } from "@/components/forbidden";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";

export const metadata = { title: "Beneficiaries" };

export default async function BeneficiariesPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const user = await requireUser();
  if (!can(user, "beneficiaries:list")) {
    const own = await getBeneficiaryByEmail(user.email);
    if (own) redirect(`/beneficiaries/${own.b.id}`);
    return <Forbidden what="the beneficiary directory" />;
  }
  const sp = await searchParams;
  const filters = { q: sp.q, program: sp.program ? Number(sp.program) : undefined, status: sp.status || undefined, page: Number(sp.page ?? 1) };
  const [{ rows, total, page, pageSize }, programs] = await Promise.all([listBeneficiaries(filters), listPrograms()]);
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const qs = (p: number) => {
    const u = new URLSearchParams(Object.entries({ ...sp, page: String(p) }).filter(([, v]) => v) as [string, string][]);
    return `?${u}`;
  };

  return (
    <>
      <PageHeader
        title="Beneficiaries"
        subtitle={`${fmtNum(total)} people tracked with a single Nirmaan ID`}
        actions={
          <>
            {can(user, "data:export") && <a href="/api/export?type=beneficiaries" className="btn-secondary"><Download size={16} /> Export CSV</a>}
            {can(user, "beneficiary:write") && <Link href="/beneficiaries/new?mode=import" className="btn-secondary"><FileSpreadsheet size={16} /> Import Excel / CSV</Link>}
            {can(user, "beneficiary:write") && <Link href="/beneficiaries/new" className="btn-primary"><UserPlus size={16} /> Register</Link>}
          </>
        }
      />
      <Card bodyClass="p-0">
        <form className="flex flex-wrap gap-3 border-b border-line p-4">
          <div className="relative min-w-60 flex-1">
            <Search size={16} className="absolute top-2.5 left-3 text-slate-400" />
            <input name="q" defaultValue={sp.q} placeholder="Search name, Nirmaan ID, phone or district…" className="input pl-9" />
          </div>
          <select name="program" defaultValue={sp.program ?? ""} className="input w-auto">
            <option value="">All programs</option>
            {programs.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          <select name="status" defaultValue={sp.status ?? ""} className="input w-auto">
            <option value="">Any status</option>
            <option value="enrolled">Enrolled</option>
            <option value="in_progress">In progress</option>
            <option value="completed">Completed</option>
            <option value="dropped">Dropped</option>
          </select>
          <button className="btn-secondary">Apply</button>
          {(sp.q || sp.program || sp.status) && <Link href="/beneficiaries" className="btn-ghost">Clear</Link>}
        </form>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr>
                <th className="th">Beneficiary</th>
                <th className="th">Nirmaan ID</th>
                <th className="th">Age</th>
                <th className="th">District</th>
                <th className="th">Journey</th>
                <th className="th">Latest</th>
                <th className="th">Registered</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50/70">
                  <td className="td">
                    <Link href={`/beneficiaries/${b.id}`} className="flex items-center gap-3">
                      <span className="grid size-8 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                        {b.first_name[0]}{b.last_name[0]}
                      </span>
                      <span>
                        <span className="block font-medium hover:text-brand-700">{b.first_name} {b.last_name}</span>
                        <span className="block text-xs text-muted capitalize">{b.gender} · {b.education_level}</span>
                      </span>
                    </Link>
                  </td>
                  <td className="td font-mono text-xs">{b.uid}</td>
                  <td className="td tabular-nums">{b.age}</td>
                  <td className="td">{b.district}</td>
                  <td className="td text-xs font-medium whitespace-nowrap text-slate-700">{b.programs ?? "—"}</td>
                  <td className="td text-xs text-slate-600 capitalize">{b.current ?? "Not enrolled"}</td>
                  <td className="td text-xs whitespace-nowrap text-muted">{fmtDate(b.registered_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && <Empty>No beneficiaries match these filters.</Empty>}
        </div>
        <div className="flex items-center justify-between border-t border-line px-4 py-3 text-sm text-muted">
          <span>Page {page} of {pages}</span>
          <div className="flex gap-2">
            {page > 1 && <Link className="btn-secondary" href={qs(page - 1)}>Previous</Link>}
            {page < pages && <Link className="btn-secondary" href={qs(page + 1)}>Next</Link>}
          </div>
        </div>
      </Card>
    </>
  );
}
