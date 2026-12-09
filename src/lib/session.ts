import "server-only";
import { cache } from "react";
import { eq } from "drizzle-orm";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { auth } from "./auth";
import { db, ensureReady } from "@/db";
import { user as userTable } from "@/db/schema";
import { cached } from "./cache";
import { asRole, can, type AppUser, type Permission } from "./rbac";

/**
 * The signed-in user, resolved once per request (React cache). The session comes
 * from Better Auth's cookie cache; role/program are read from the DB (memoised and
 * invalidated on writes) so a role change applies immediately.
 */
export const getCurrentUser = cache(async (): Promise<AppUser | null> => {
  await ensureReady();
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) return null;
  const id = session.user.id;
  const row = await cached(`user:${id}`, async () => {
    const [r] = await db.select({ role: userTable.role, programId: userTable.programId }).from(userTable).where(eq(userTable.id, id));
    return r ?? null;
  });
  if (!row) return null;
  return { id, name: session.user.name, email: session.user.email, role: asRole(row.role), programId: row.programId ?? null };
});

export async function requireUser(): Promise<AppUser> {
  const u = await getCurrentUser();
  if (!u) redirect("/login");
  return u;
}

export class ForbiddenError extends Error {
  constructor(msg = "You do not have permission to do this.") {
    super(msg);
  }
}

export async function requirePermission(perm: Permission): Promise<AppUser> {
  const u = await requireUser();
  if (!can(u, perm)) throw new ForbiddenError();
  return u;
}
