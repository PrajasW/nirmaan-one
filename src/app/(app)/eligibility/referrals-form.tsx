"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import { bulkEnroll } from "@/app/actions";
import { Card } from "@/components/ui";
import { SubmitButton } from "@/components/submit-button";

export type ReferralRow = {
  beneficiary_id: number;
  uid: string;
  first_name: string;
  last_name: string;
  age: number;
  district: string;
  from_name: string;
  completed_at_label: string;
  days: number;
};

export function ReferralsForm({
  programId,
  programName,
  canEnroll,
  rows,
}: {
  programId: number;
  programName: string;
  canEnroll: boolean;
  rows: ReferralRow[];
}) {
  const [selected, setSelected] = useState<Set<number>>(() => new Set(rows.map((r) => r.beneficiary_id)));
  const masterRef = useRef<HTMLInputElement>(null);

  // Reset selection when switching target program tab
  useEffect(() => {
    setSelected(new Set(rows.map((r) => r.beneficiary_id)));
  }, [programId, rows]);

  const allSelected = rows.length > 0 && selected.size === rows.length;
  const someSelected = selected.size > 0 && selected.size < rows.length;

  useEffect(() => {
    if (masterRef.current) masterRef.current.indeterminate = someSelected;
  }, [someSelected]);

  function toggleAll() {
    setSelected(allSelected ? new Set() : new Set(rows.map((r) => r.beneficiary_id)));
  }

  function toggleOne(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <form action={bulkEnroll}>
      <input type="hidden" name="programId" value={programId} />
      <Card
        bodyClass="p-0"
        title={
          <span className="inline-flex items-center gap-2">
            <Sparkles size={16} className="text-brand-600" /> Eligible for {programName}
          </span>
        }
        subtitle={canEnroll ? "Select beneficiaries and enroll them into the next cohort in one step" : "Read-only for your role"}
        actions={
          canEnroll && (
            <SubmitButton pendingText="Enrolling…" disabled={selected.size === 0}>
              Enroll selected ({selected.size})
            </SubmitButton>
          )
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr>
                <th className="th w-10">
                  {canEnroll ? (
                    <input
                      ref={masterRef}
                      type="checkbox"
                      checked={allSelected}
                      onChange={toggleAll}
                      aria-label={allSelected ? "Deselect all beneficiaries" : "Select all beneficiaries"}
                      title={allSelected ? "Deselect all" : "Select all"}
                      className="size-4 accent-brand-700"
                    />
                  ) : (
                    <span className="sr-only">Select</span>
                  )}
                </th>
                <th className="th">Beneficiary</th>
                <th className="th">Age</th>
                <th className="th">District</th>
                <th className="th">Qualified via</th>
                <th className="th">Completed on</th>
                <th className="th">Waiting</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((r) => (
                <tr key={`${r.beneficiary_id}-${programId}`} className="hover:bg-slate-50/70">
                  <td className="td">
                    {canEnroll && (
                      <input
                        type="checkbox"
                        name="beneficiaryIds"
                        value={r.beneficiary_id}
                        checked={selected.has(r.beneficiary_id)}
                        onChange={() => toggleOne(r.beneficiary_id)}
                        className="size-4 accent-brand-700"
                      />
                    )}
                  </td>
                  <td className="td">
                    <Link href={`/beneficiaries/${r.beneficiary_id}`} className="font-medium hover:text-brand-700">
                      {r.first_name} {r.last_name}
                    </Link>
                    <div className="font-mono text-xs text-muted">{r.uid}</div>
                  </td>
                  <td className="td tabular-nums">{r.age}</td>
                  <td className="td">{r.district}</td>
                  <td className="td text-sm">{r.from_name}</td>
                  <td className="td text-xs whitespace-nowrap text-muted">{r.completed_at_label}</td>
                  <td className="td text-xs whitespace-nowrap">
                    <span className={r.days > 180 ? "font-medium text-amber-700" : "text-muted"}>{r.days} days</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </form>
  );
}
