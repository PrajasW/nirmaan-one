import "server-only";
import fs from "node:fs";
import path from "node:path";
import { drizzle as drizzlePg, type NodePgDatabase } from "drizzle-orm/node-postgres";
import { drizzle as drizzlePglite } from "drizzle-orm/pglite";
import { PGlite } from "@electric-sql/pglite";
import { Pool } from "pg";
import * as schema from "./schema";
import { MIGRATION_SQL } from "./migrate";

export type DB = NodePgDatabase<typeof schema>;

type Store = {
  db: DB;
  exec: (sql: string) => Promise<unknown>;
  driver: "postgres" | "pglite";
  ready?: Promise<void>;
};

/**
 * One database handle per Node process. Kept on globalThis so that hot reloads
 * and separately bundled entry points (instrumentation, routes) share it —
 * important for PGlite, which must only be opened once.
 */
const g = globalThis as unknown as { __nirmaanDb?: Store };

function createStore(): Store {
  const url = process.env.DATABASE_URL;
  if (url) {
    const pool = new Pool({
      connectionString: url,
      ssl: process.env.DATABASE_SSL === "true" ? { rejectUnauthorized: false } : undefined,
      max: 10,
    });
    return {
      db: drizzlePg(pool, { schema }),
      exec: (sql) => pool.query(sql),
      driver: "postgres",
    };
  }
  // No DATABASE_URL → embedded PostgreSQL (PGlite) persisted to ./.data/pg
  const dir = process.env.PGLITE_DIR ?? path.join(process.cwd(), ".data", "pg");
  fs.mkdirSync(dir, { recursive: true });
  const client = new PGlite(dir);

  // PGlite only flushes to disk on a clean close — close it on Ctrl+C / stop,
  // otherwise the data directory can be left unreadable.
  let closing = false;
  const shutdown = (signal: NodeJS.Signals) => {
    if (closing) return;
    closing = true;
    client
      .close()
      .catch(() => {})
      .finally(() => process.kill(process.pid, signal));
  };
  for (const sig of ["SIGINT", "SIGTERM"] as const) process.once(sig, () => shutdown(sig));

  // Belt and braces for hard kills (closing the terminal, Task Manager…):
  // flush everything to disk every few seconds so the files stay consistent.
  const timer = setInterval(() => {
    if (!closing) client.exec("CHECKPOINT").catch(() => {});
  }, 5_000);
  timer.unref();

  return {
    db: drizzlePglite(client, { schema }) as unknown as DB,
    exec: async (sql) => {
      try {
        return await client.exec(sql);
      } catch (err) {
        if (String((err as Error)?.message).includes("failed to initialize")) {
          throw new Error(
            `Could not open the embedded database at ${dir}.\n` +
              `  • Make sure no other "npm run dev" / "npm start" is running for this project (only one process can open it).\n` +
              `  • If none is running, the files were left in a bad state by a forced stop — run "npm run db:reset" to recreate it with demo data.`,
            { cause: err },
          );
        }
        throw err;
      }
    },
    driver: "pglite",
  };
}

function store(): Store {
  if (!g.__nirmaanDb) g.__nirmaanDb = createStore();
  return g.__nirmaanDb;
}

export const db: DB = new Proxy({} as DB, {
  get(_t, prop) {
    const real = store().db as unknown as Record<string | symbol, unknown>;
    const v = real[prop];
    return typeof v === "function" ? (v as (...a: unknown[]) => unknown).bind(real) : v;
  },
});

export const dbDriver = () => store().driver;

/** Creates tables (idempotent) and seeds demo data on first run. */
export function ensureReady(): Promise<void> {
  const s = store();
  if (!s.ready) {
    s.ready = (async () => {
      await s.exec(MIGRATION_SQL);
      if (process.env.SEED_DEMO_DATA !== "false") {
        const { seedIfEmpty, seedDemoUsers, seedDemoDuplicates, seedDemoViewerBeneficiary } = await import("./seed");
        await seedIfEmpty();
        await seedDemoUsers();
        await seedDemoDuplicates();
        await seedDemoViewerBeneficiary();
      }
    })().catch((err) => {
      s.ready = undefined;
      throw err;
    });
  }
  return s.ready;
}
