export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs") {
    // Never open the database while `next build` is collecting pages.
    if (process.env.NEXT_PHASE === "phase-production-build") return;
    const { ensureReady } = await import("./db");
    await ensureReady();
    // Warm the dashboard/referral/report caches so the first page load is instant.
    const { warmCaches } = await import("./lib/data");
    const t0 = Date.now();
    void warmCaches().then(() => console.log(`[nirmaan-one] caches warmed in ${Date.now() - t0}ms`));
  }
}
