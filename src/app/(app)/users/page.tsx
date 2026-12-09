import { listPrograms, listUsers } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { can, asRole, ROLES, ROLE_DESCRIPTION, ROLE_LABEL } from "@/lib/rbac";
import { updateUserRole } from "@/app/actions";
import { Card, PageHeader, fmtDate } from "@/components/ui";
import { Forbidden } from "@/components/forbidden";
import { SubmitButton } from "@/components/submit-button";

export const metadata = { title: "Users & Roles" };

const ROLE_STYLE: Record<string, string> = {
  admin: "bg-purple-50 text-purple-700 ring-purple-200",
  program_manager: "bg-blue-50 text-blue-700 ring-blue-200",
  field_officer: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  viewer: "bg-slate-100 text-slate-600 ring-slate-200",
};

export default async function UsersPage() {
  const me = await requireUser();
  if (!can(me, "users:manage")) return <Forbidden what="user management" />;
  const [users, programs] = await Promise.all([listUsers(), listPrograms()]);

  return (
    <>
      <PageHeader title="Users & Roles" subtitle="Control who can see and change what. New sign-ups start as Viewers until an administrator promotes them." />

      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {ROLES.map((r, i) => (
          <div key={r} className="card p-4">
            <div className="flex items-center justify-between">
              <span className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${ROLE_STYLE[r]}`}>{ROLE_LABEL[r]}</span>
              <span className="text-xs text-muted">Level {ROLES.length - i}</span>
            </div>
            <p className="mt-2 text-xs text-slate-600">{ROLE_DESCRIPTION[r]}</p>
            <p className="mt-2 text-lg font-semibold">{users.filter((u) => asRole(u.role) === r).length} <span className="text-xs font-normal text-muted">users</span></p>
          </div>
        ))}
      </div>

      <Card bodyClass="p-0" title="All users">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-line bg-slate-50/60">
              <tr><th className="th">User</th><th className="th">Current role</th><th className="th">Joined</th><th className="th">Change role</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {users.map((u) => {
                const role = asRole(u.role);
                return (
                  <tr key={u.id}>
                    <td className="td">
                      <div className="font-medium">{u.name}{u.id === me.id && <span className="ml-1.5 text-xs text-muted">(you)</span>}</div>
                      <div className="text-xs text-muted">{u.email}</div>
                    </td>
                    <td className="td">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${ROLE_STYLE[role]}`}>{ROLE_LABEL[role]}</span>
                      {role === "program_manager" && <div className="mt-1 text-xs text-muted">{u.program_name ?? "All programs"}</div>}
                    </td>
                    <td className="td text-xs text-muted">{fmtDate(u.created_at)}</td>
                    <td className="td">
                      {u.id === me.id ? (
                        <span className="text-xs text-muted">You can&apos;t change your own role</span>
                      ) : (
                        <form action={updateUserRole} className="flex flex-wrap items-center gap-2">
                          <input type="hidden" name="userId" value={u.id} />
                          <select name="role" defaultValue={role} className="input w-auto py-1.5">
                            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
                          </select>
                          <select name="programId" defaultValue={u.program_id ?? ""} className="input w-auto py-1.5" title="Program scope (Program Managers only)">
                            <option value="">All programs</option>
                            {programs.map((p) => <option key={p.id} value={p.id}>{p.code} only</option>)}
                          </select>
                          <SubmitButton variant="secondary" className="py-1.5">Save</SubmitButton>
                        </form>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
