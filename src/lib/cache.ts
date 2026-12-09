import "server-only";

/**
 * Tiny in-process query cache. Reads are served from memory; every write
 * (server action) calls invalidateAll(), so users always see fresh data
 * after a change. TTL is a safety net for multi-instance deployments.
 */
type Entry = { at: number; p: Promise<unknown> };
const g = globalThis as unknown as { __nirmaanCache?: Map<string, Entry> };
const store = () => (g.__nirmaanCache ??= new Map());

const TTL_MS = Number(process.env.QUERY_CACHE_TTL_MS ?? 60_000);
const SLOW_MS = Number(process.env.SLOW_QUERY_MS ?? 150);

export function cached<T>(key: string, fn: () => Promise<T>, ttl = TTL_MS): Promise<T> {
  const m = store();
  const hit = m.get(key);
  if (hit && Date.now() - hit.at < ttl) return hit.p as Promise<T>;
  const t0 = performance.now();
  const p = fn()
    .then((v) => {
      const ms = performance.now() - t0;
      if (ms > SLOW_MS) console.warn(`[nirmaan-one] slow query ${key.split(":")[0]} ${Math.round(ms)}ms`);
      return v;
    })
    .catch((e) => {
      m.delete(key);
      throw e;
    });
  m.set(key, { at: Date.now(), p });
  return p;
}

export function invalidateAll() {
  store().clear();
}
