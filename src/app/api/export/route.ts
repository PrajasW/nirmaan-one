import { getCurrentUser } from "@/lib/session";
import { can } from "@/lib/rbac";
import { exportBeneficiaries, exportEnrollments, getReports } from "@/lib/data";

function toCsv(rows: Record<string, unknown>[]) {
  if (!rows.length) return "";
  const cols = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
}

export async function GET(req: Request) {
  const user = await getCurrentUser();
  if (!user) return new Response("Unauthorized", { status: 401 });
  if (!can(user, "data:export")) return new Response("Forbidden", { status: 403 });
  const type = new URL(req.url).searchParams.get("type") ?? "beneficiaries";
  let rows: Record<string, unknown>[];
  if (type === "enrollments") rows = await exportEnrollments();
  else if (type === "performance") rows = (await getReports()).performance;
  else rows = await exportBeneficiaries();
  const stamp = new Date().toISOString().slice(0, 10);
  return new Response("﻿" + toCsv(rows), {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="nirmaan-one-${type}-${stamp}.csv"`,
    },
  });
}
