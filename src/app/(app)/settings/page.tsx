import Link from "next/link";
import { ArrowRight, Bot, Database, ShieldCheck } from "lucide-react";
import { requireUser } from "@/lib/session";
import { can, ROLE_DESCRIPTION, ROLE_LABEL } from "@/lib/rbac";
import { listPrograms } from "@/lib/data";
import { dbDriver } from "@/db";
import { Card, PageHeader } from "@/components/ui";
import { PasswordForm } from "./password-form";

export const metadata = { title: "Settings" };

export default async function SettingsPage() {
  const user = await requireUser();
  const programs = await listPrograms();
  const scope = user.programId ? programs.find((p) => p.id === user.programId)?.name : null;
  const aiReady = !!process.env.GEMINI_API_KEY;

  return (
    <>
      <PageHeader title="Settings" subtitle="Your account, access level and system status" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Your account">
          <div className="flex items-center gap-4">
            <span className="grid size-14 place-items-center rounded-full bg-gradient-to-br from-brand-600 to-brand-800 text-lg font-semibold text-white">
              {user.name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
            </span>
            <div>
              <div className="font-semibold">{user.name}</div>
              <div className="text-sm text-muted">{user.email}</div>
            </div>
          </div>
          <div className="mt-5 rounded-xl bg-brand-50 p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-brand-800"><ShieldCheck size={16} /> {ROLE_LABEL[user.role]}{scope ? ` · ${scope}` : ""}</div>
            <p className="mt-1 text-sm text-slate-600">{ROLE_DESCRIPTION[user.role]}</p>
          </div>
          {can(user, "users:manage") && (
            <Link href="/users" className="mt-4 flex items-center justify-between rounded-xl border border-line px-4 py-3 text-sm font-medium hover:border-brand-300 hover:bg-brand-50">
              Manage users &amp; roles <ArrowRight size={16} />
            </Link>
          )}
        </Card>

        <Card title="Change password"><PasswordForm /></Card>

        <Card title="System status">
          <ul className="space-y-3 text-sm">
            <li className="flex items-center gap-3">
              <Database size={18} className="text-slate-500" />
              <span className="flex-1">Database</span>
              <span className="rounded-full bg-brand-100 px-2.5 py-0.5 text-xs font-medium text-brand-800">{dbDriver() === "postgres" ? "PostgreSQL server" : "Embedded PostgreSQL"}</span>
            </li>
            <li className="flex items-center gap-3">
              <Bot size={18} className="text-slate-500" />
              <span className="flex-1">AI assistant</span>
              <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${aiReady ? "bg-brand-100 text-brand-800" : "bg-amber-100 text-amber-800"}`}>
                {aiReady ? `Gemini · ${process.env.GEMINI_MODEL || "gemini-3.5-flash-lite"}` : "Needs GEMINI_API_KEY"}
              </span>
            </li>
          </ul>
        </Card>
      </div>
    </>
  );
}
