import Link from "next/link";
import { GitCompareArrows } from "lucide-react";
import { findMatches } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";
import { dismissMatch, mergeRecords } from "@/app/actions";
import { Card, PageHeader, fmtDate } from "@/components/ui";
import { Forbidden } from "@/components/forbidden";
import { SubmitButton } from "@/components/submit-button";

export const metadata = { title: "Match Review" };

export default async function MatchReview() {
  const user = await requireUser();
  if (!can(user, "records:merge")) return <Forbidden what="match review" />;
  const pairs = await findMatches();

  return (
    <>
      <PageHeader
        title="Match Review"
        subtitle="Possible duplicate registrations. Merge them so each person keeps one Nirmaan ID and one complete journey."
      />
      {pairs.length === 0 ? (
        <Card><div className="py-10 text-center text-sm text-muted"><GitCompareArrows className="mx-auto mb-2 text-brand-600" />No possible duplicates — every beneficiary has a single record.</div></Card>
      ) : (
        <div className="space-y-4">
          {pairs.map((p) => {
            const rec = (side: "a" | "b") => ({
              id: p[`${side}_id`], uid: p[`${side}_uid`], name: p[`${side}_name`], dob: p[`${side}_dob`], phone: p[`${side}_phone`],
              district: p[`${side}_district`], registered: p[`${side}_registered`], enrollments: p[`${side}_enrollments`],
            });
            const a = rec("a");
            const b = rec("b");
            // Suggest keeping the record with more history (or the older one).
            const [keep, dup] = b.enrollments > a.enrollments ? [b, a] : [a, b];
            return (
              <Card key={`${p.a_id}-${p.b_id}`} title={<span className="inline-flex items-center gap-2"><GitCompareArrows size={16} className="text-amber-500" /> {p.reason}</span>}>
                <div className="grid gap-3 md:grid-cols-2">
                  {[keep, dup].map((r, i) => (
                    <div key={r.id} className={`rounded-xl border p-4 ${i === 0 ? "border-brand-300 bg-brand-50/50" : "border-line"}`}>
                      <div className="flex items-center justify-between">
                        <Link href={`/beneficiaries/${r.id}`} className="font-semibold hover:text-brand-700">{r.name}</Link>
                        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${i === 0 ? "bg-brand-100 text-brand-800" : "bg-slate-100 text-slate-600"}`}>
                          {i === 0 ? "Suggested to keep" : "Possible duplicate"}
                        </span>
                      </div>
                      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                        <dt className="text-muted">Nirmaan ID</dt><dd className="font-mono">{r.uid}</dd>
                        <dt className="text-muted">Date of birth</dt><dd>{fmtDate(r.dob)}</dd>
                        <dt className="text-muted">Mobile</dt><dd>{r.phone ?? "—"}</dd>
                        <dt className="text-muted">District</dt><dd>{r.district}</dd>
                        <dt className="text-muted">Registered</dt><dd>{fmtDate(r.registered)}</dd>
                        <dt className="text-muted">Enrollments</dt><dd>{r.enrollments}</dd>
                      </dl>
                    </div>
                  ))}
                </div>
                <div className="mt-4 flex flex-wrap justify-end gap-2">
                  <form action={dismissMatch}>
                    <input type="hidden" name="aId" value={p.a_id} />
                    <input type="hidden" name="bId" value={p.b_id} />
                    <SubmitButton variant="secondary">Not the same person</SubmitButton>
                  </form>
                  <form action={mergeRecords}>
                    <input type="hidden" name="keepId" value={keep.id} />
                    <input type="hidden" name="removeId" value={dup.id} />
                    <SubmitButton pendingText="Merging…">Merge into {keep.uid}</SubmitButton>
                  </form>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}
