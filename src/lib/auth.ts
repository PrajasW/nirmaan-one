import { betterAuth } from "better-auth";
import { drizzleAdapter } from "better-auth/adapters/drizzle";
import { nextCookies } from "better-auth/next-js";
import { sql } from "drizzle-orm";
import { db } from "@/db";
import * as schema from "@/db/schema";

const adminEmails = (process.env.ADMIN_EMAILS ?? "")
  .split(",")
  .map((e) => e.trim().toLowerCase())
  .filter(Boolean);

export const auth = betterAuth({
  appName: "Nirmaan One",
  baseURL: process.env.BETTER_AUTH_URL,
  secret: process.env.BETTER_AUTH_SECRET ?? "dev-only-secret-change-me-in-production-0123456789",
  database: drizzleAdapter(db, {
    provider: "pg",
    schema: { user: schema.user, session: schema.session, account: schema.account, verification: schema.verification },
  }),
  /**
   * Origins allowed to call the auth API:
   * - BETTER_AUTH_URL plus any comma-separated TRUSTED_ORIGINS (e.g. your Azure domain);
   * - the address the site itself was opened on (localhost, 127.0.0.1, LAN IP…). This is a
   *   same-origin check: a cross-site request still carries the other site's Origin and is rejected.
   */
  trustedOrigins: (request) => {
    const list = (process.env.TRUSTED_ORIGINS ?? "")
      .split(",")
      .map((o) => o.trim())
      .filter(Boolean);
    if (process.env.BETTER_AUTH_URL) list.push(process.env.BETTER_AUTH_URL);
    if (request) {
      const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
      const proto = request.headers.get("x-forwarded-proto") ?? "http";
      if (host) list.push(`${proto}://${host}`);
    }
    return list;
  },
  emailAndPassword: { enabled: true, minPasswordLength: 8 },
  user: {
    additionalFields: {
      role: { type: "string", defaultValue: "viewer", input: false },
      programId: { type: "number", required: false, input: false },
    },
  },
  databaseHooks: {
    user: {
      create: {
        // Self sign-ups start as read-only viewers. The very first account, and any
        // email listed in ADMIN_EMAILS, becomes an administrator.
        before: async (user) => {
          const rows = (await db.execute(sql`select count(*)::int as n from "user"`)).rows as { n: number }[];
          const isAdmin = rows[0]?.n === 0 || adminEmails.includes(user.email.toLowerCase());
          return { data: { ...user, role: isAdmin ? "admin" : "viewer" } };
        },
      },
    },
  },
  session: {
    expiresIn: 60 * 60 * 24 * 7,
    // Validate sessions from a signed cookie instead of hitting the database on every request.
    cookieCache: { enabled: true, maxAge: 5 * 60 },
  },
  plugins: [nextCookies()],
});
