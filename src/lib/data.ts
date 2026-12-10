import "server-only";
import { sql, type SQL } from "drizzle-orm";
import { db, ensureReady } from "@/db";
import { cached } from "./cache";

async function q<T>(query: SQL): Promise<T[]> {
  await ensureReady();
  const res = await db.execute(query);
  return res.rows as T[];
}

/* ───────────────────────── Types ───────────────────────── */

export type ProgramRow = {
  id: number; code: string; name: string; category: string; description: string; stage: number;
  min_age: number | null; max_age: number | null; duration_weeks: number | null; capacity: number | null; status: string;
  total: number; active: number; completed: number; dropped: number;
};

export type EligibleRow = {
  beneficiary_id: number; uid: string; first_name: string; last_name: string; gender: string; district: string; age: number;
  from_id: number; from_code: string; from_name: string; to_id: number; to_code: string; to_name: string;
  completed_at: string; note: string | null; eligible_on: string | null;
};

/* ───────────────────────── Programs ───────────────────────── */

function listProgramsRaw() {
  return q<ProgramRow>(sql`
    SELECT p.*,
      count(e.id)::int AS total,
      count(e.id) FILTER (WHERE e.status IN ('enrolled','in_progress'))::int AS active,
      count(e.id) FILTER (WHERE e.status = 'completed')::int AS completed,
      count(e.id) FILTER (WHERE e.status = 'dropped')::int AS dropped
    FROM programs p LEFT JOIN enrollments e ON e.program_id = p.id
    GROUP BY p.id ORDER BY p.stage, p.id`);
}

async function getProgramRaw(id: number) {
  const [program] = await q<ProgramRow>(sql`
    SELECT p.*,
      count(e.id)::int AS total,
      count(e.id) FILTER (WHERE e.status IN ('enrolled','in_progress'))::int AS active,
      count(e.id) FILTER (WHERE e.status = 'completed')::int AS completed,
      count(e.id) FILTER (WHERE e.status = 'dropped')::int AS dropped
    FROM programs p LEFT JOIN enrollments e ON e.program_id = p.id
    WHERE p.id = ${id} GROUP BY p.id`);
  if (!program) return null;
  const [roster, pathwaysOut, pathwaysIn] = await Promise.all([
    q<{
      enrollment_id: number; beneficiary_id: number; uid: string; first_name: string; last_name: string; gender: string;
      district: string; status: string; progress: number; cohort: string | null; outcome: string | null; enrolled_at: string; completed_at: string | null;
    }>(sql`
      SELECT e.id AS enrollment_id, b.id AS beneficiary_id, b.uid, b.first_name, b.last_name, b.gender, b.district,
             e.status, e.progress, e.cohort, e.outcome, e.enrolled_at, e.completed_at
      FROM enrollments e JOIN beneficiaries b ON b.id = e.beneficiary_id
      WHERE e.program_id = ${id}
      ORDER BY CASE e.status WHEN 'in_progress' THEN 0 WHEN 'enrolled' THEN 1 WHEN 'completed' THEN 2 ELSE 3 END, e.enrolled_at DESC`),
    q<{ id: number; to_id: number; to_name: string; to_code: string; min_age: number | null; gender: string | null; note: string | null }>(sql`
      SELECT pw.id, tp.id AS to_id, tp.name AS to_name, tp.code AS to_code, pw.min_age, pw.gender, pw.note
      FROM pathways pw JOIN programs tp ON tp.id = pw.to_program_id WHERE pw.from_program_id = ${id} ORDER BY tp.stage`),
    q<{ id: number; from_id: number; from_name: string; from_code: string; min_age: number | null; gender: string | null; note: string | null }>(sql`
      SELECT pw.id, fp.id AS from_id, fp.name AS from_name, fp.code AS from_code, pw.min_age, pw.gender, pw.note
      FROM pathways pw JOIN programs fp ON fp.id = pw.from_program_id WHERE pw.to_program_id = ${id} ORDER BY fp.stage`),
  ]);
  return { program, roster, pathwaysOut, pathwaysIn };
}

/* ───────────────────────── Eligibility engine ─────────────────────────
 * A beneficiary is eligible for program T when, for some pathway F → T:
 *   • they completed F,
 *   • they have never been enrolled in T,
 *   • they meet the pathway's age floor / gender rule and T's age ceiling,
 *   • they haven't already moved to a later lifecycle stage than T.
 * "Upcoming" = everything satisfied except the age floor (eligible_on = birthday).
 */
function eligibilityQuery(opts: { beneficiaryId?: number; programId?: number; upcoming?: boolean }) {
  const ageExpr = sql`date_part('year', age(b.date_of_birth))::int`;
  return sql`
    SELECT b.id AS beneficiary_id, b.uid, b.first_name, b.last_name, b.gender, b.district, ${ageExpr} AS age,
           fp.id AS from_id, fp.code AS from_code, fp.name AS from_name,
           tp.id AS to_id, tp.code AS to_code, tp.name AS to_name,
           e.completed_at, pw.note,
           CASE WHEN pw.min_age IS NOT NULL THEN (b.date_of_birth + make_interval(years => pw.min_age))::date END AS eligible_on
    FROM pathways pw
    JOIN enrollments e ON e.program_id = pw.from_program_id AND e.status = 'completed'
    JOIN beneficiaries b ON b.id = e.beneficiary_id AND b.status = 'active'
    JOIN programs fp ON fp.id = pw.from_program_id
    JOIN programs tp ON tp.id = pw.to_program_id AND tp.status = 'active'
    WHERE NOT EXISTS (SELECT 1 FROM enrollments x WHERE x.beneficiary_id = b.id AND x.program_id = tp.id)
      AND NOT EXISTS (
        SELECT 1 FROM enrollments y JOIN programs yp ON yp.id = y.program_id
        WHERE y.beneficiary_id = b.id AND yp.stage > tp.stage AND y.status <> 'dropped')
      AND (tp.max_age IS NULL OR ${ageExpr} <= tp.max_age)
      AND (pw.gender IS NULL OR pw.gender = b.gender)
      AND ${opts.upcoming
        ? sql`pw.min_age IS NOT NULL AND ${ageExpr} < pw.min_age AND ${ageExpr} >= pw.min_age - 2`
        : sql`(pw.min_age IS NULL OR ${ageExpr} >= pw.min_age)`}
      ${opts.beneficiaryId ? sql`AND b.id = ${opts.beneficiaryId}` : sql``}
      ${opts.programId ? sql`AND tp.id = ${opts.programId}` : sql``}
    ORDER BY ${opts.upcoming ? sql`eligible_on ASC` : sql`e.completed_at ASC`}`;
}

function getEligibleRaw(opts: { beneficiaryId?: number; programId?: number } = {}) {
  return q<EligibleRow>(eligibilityQuery(opts));
}
function getUpcomingEligibleRaw(opts: { programId?: number } = {}) {
  return q<EligibleRow>(eligibilityQuery({ ...opts, upcoming: true }));
}

/* ───────────────────────── Beneficiaries ───────────────────────── */

export type BeneficiaryListRow = {
  id: number; uid: string; first_name: string; last_name: string; gender: string; age: number; district: string;
  education_level: string; registered_at: string; programs: string | null; current: string | null; status: string;
};

async function listBeneficiariesRaw(f: { q?: string; program?: number; status?: string; page?: number }) {
  const pageSize = 25;
  const page = Math.max(1, f.page ?? 1);
  const term = f.q?.trim() ? `%${f.q.trim().toLowerCase()}%` : null;
  const where = sql`WHERE 1=1
    ${term ? sql`AND (lower(b.first_name || ' ' || b.last_name) LIKE ${term} OR lower(b.uid) LIKE ${term} OR b.phone LIKE ${term} OR lower(b.district) LIKE ${term})` : sql``}
    ${f.program ? sql`AND EXISTS (SELECT 1 FROM enrollments z WHERE z.beneficiary_id = b.id AND z.program_id = ${f.program}
        ${f.status ? sql`AND z.status = ${f.status}` : sql``})` : f.status ? sql`AND EXISTS (SELECT 1 FROM enrollments z WHERE z.beneficiary_id = b.id AND z.status = ${f.status})` : sql``}`;
  const [rows, [{ n }]] = await Promise.all([
    q<BeneficiaryListRow>(sql`
      SELECT b.id, b.uid, b.first_name, b.last_name, b.gender, b.district, b.education_level, b.registered_at, b.status,
             date_part('year', age(b.date_of_birth))::int AS age,
             (SELECT string_agg(p.code, ' → ' ORDER BY e.enrolled_at) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE e.beneficiary_id = b.id) AS programs,
             (SELECT p.name || ' · ' || replace(e.status, '_', ' ') FROM enrollments e JOIN programs p ON p.id = e.program_id
               WHERE e.beneficiary_id = b.id ORDER BY e.enrolled_at DESC LIMIT 1) AS current
      FROM beneficiaries b ${where}
      ORDER BY b.registered_at DESC LIMIT ${pageSize} OFFSET ${(page - 1) * pageSize}`),
    q<{ n: number }>(sql`SELECT count(*)::int AS n FROM beneficiaries b ${where}`),
  ]);
  return { rows, total: n, page, pageSize };
}

async function getBeneficiaryRaw(id: number) {
  const [b] = await q<{
    id: number; uid: string; first_name: string; last_name: string; gender: string; date_of_birth: string; age: number;
    phone: string | null; email: string | null; guardian_name: string | null; education_level: string; institution: string | null;
    district: string; state: string; status: string; registered_at: string;
  }>(sql`SELECT *, date_part('year', age(date_of_birth))::int AS age FROM beneficiaries WHERE id = ${id}`);
  if (!b) return null;
  const [journey, timeline, eligible] = await Promise.all([
    q<{
      id: number; program_id: number; code: string; name: string; category: string; stage: number; status: string; progress: number;
      cohort: string | null; outcome: string | null; enrolled_at: string; completed_at: string | null;
    }>(sql`
      SELECT e.id, e.program_id, p.code, p.name, p.category, p.stage, e.status, e.progress, e.cohort, e.outcome, e.enrolled_at, e.completed_at
      FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE e.beneficiary_id = ${id} ORDER BY e.enrolled_at`),
    q<{ id: number; type: string; title: string; detail: string | null; occurred_at: string; actor: string | null; program_code: string | null }>(sql`
      SELECT t.id, t.type, t.title, t.detail, t.occurred_at, t.actor, p.code AS program_code
      FROM timeline_events t LEFT JOIN programs p ON p.id = t.program_id
      WHERE t.beneficiary_id = ${id} ORDER BY t.occurred_at DESC, t.id DESC`),
    getEligible({ beneficiaryId: id }),
  ]);
  return { b, journey, timeline, eligible };
}

export async function getBeneficiaryByEmail(email: string) {
  const [row] = await q<{ id: number }>(sql`SELECT id FROM beneficiaries WHERE lower(email) = lower(${email}) ORDER BY id ASC LIMIT 1`);
  return row ? getBeneficiary(row.id) : null;
}

/** Duplicate detection used at registration time. */
export function findPossibleDuplicates(input: { firstName: string; lastName: string; dateOfBirth: string; phone?: string | null }) {
  return q<{ id: number; uid: string; first_name: string; last_name: string; date_of_birth: string; phone: string | null; district: string; reason: string }>(sql`
    SELECT id, uid, first_name, last_name, date_of_birth::text, phone, district,
      CASE WHEN ${input.phone ?? null}::text IS NOT NULL AND phone = ${input.phone ?? null} THEN 'Same phone number'
           ELSE 'Same name and date of birth' END AS reason
    FROM beneficiaries
    WHERE (${input.phone ?? null}::text IS NOT NULL AND phone = ${input.phone ?? null})
       OR (lower(first_name) = lower(${input.firstName}) AND lower(last_name) = lower(${input.lastName}) AND date_of_birth = ${input.dateOfBirth}::date)
    LIMIT 5`);
}

/** Fast lookup maps for batch duplicate detection during spreadsheet import. */
export async function getBeneficiaryDuplicateIndex() {
  const rows = await q<{ id: number; uid: string; first_name: string; last_name: string; date_of_birth: string; phone: string | null }>(sql`
    SELECT id, uid, first_name, last_name, date_of_birth::text, phone FROM beneficiaries
  `);
  const byPhone = new Map<string, { id: number; uid: string; name: string }>();
  const byNameDob = new Map<string, { id: number; uid: string; name: string }>();
  for (const r of rows) {
    const info = { id: r.id, uid: r.uid, name: `${r.first_name} ${r.last_name}` };
    if (r.phone) byPhone.set(r.phone, info);
    const key = `${r.first_name.trim().toLowerCase()}|${r.last_name.trim().toLowerCase()}|${r.date_of_birth}`;
    byNameDob.set(key, info);
  }
  return { byPhone, byNameDob };
}

/* ───────────────────────── Dashboard ───────────────────────── */

async function getDashboardRaw() {
  const [[k], byProgram, monthly, stages, districts, recent, eligible] = await Promise.all([
    q<{ beneficiaries: number; active_enrollments: number; completions: number; multi: number; placed: number; ihp_closed: number; new_30d: number }>(sql`
      SELECT
        (SELECT count(*) FROM beneficiaries)::int AS beneficiaries,
        (SELECT count(*) FROM enrollments WHERE status IN ('enrolled','in_progress'))::int AS active_enrollments,
        (SELECT count(*) FROM enrollments WHERE status = 'completed')::int AS completions,
        (SELECT count(*) FROM (SELECT beneficiary_id FROM enrollments GROUP BY beneficiary_id HAVING count(*) > 1) s)::int AS multi,
        (SELECT count(*) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'IHP' AND e.status = 'completed')::int AS placed,
        (SELECT count(*) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'IHP' AND e.status IN ('completed','dropped'))::int AS ihp_closed,
        (SELECT count(*) FROM beneficiaries WHERE registered_at > now() - interval '30 days')::int AS new_30d`),
    q<{ id: number; code: string; name: string; enrolled: number; in_progress: number; completed: number; dropped: number }>(sql`
      SELECT p.id, p.code, p.name,
        count(e.id) FILTER (WHERE e.status = 'enrolled')::int AS enrolled,
        count(e.id) FILTER (WHERE e.status = 'in_progress')::int AS in_progress,
        count(e.id) FILTER (WHERE e.status = 'completed')::int AS completed,
        count(e.id) FILTER (WHERE e.status = 'dropped')::int AS dropped
      FROM programs p LEFT JOIN enrollments e ON e.program_id = p.id GROUP BY p.id ORDER BY p.stage, p.id`),
    q<{ month: string; registrations: number; completions: number }>(sql`
      WITH months AS (
        SELECT generate_series(date_trunc('month', now()) - interval '23 months', date_trunc('month', now()), interval '1 month') AS m)
      SELECT to_char(m, 'Mon YY') AS month,
        (SELECT count(*) FROM beneficiaries b WHERE date_trunc('month', b.registered_at) = m)::int AS registrations,
        (SELECT count(*) FROM enrollments e WHERE date_trunc('month', e.completed_at) = m)::int AS completions
      FROM months ORDER BY m`),
    q<{ stage: string; n: number }>(sql`
      WITH cur AS (
        SELECT DISTINCT ON (e.beneficiary_id) e.beneficiary_id, p.name, p.stage
        FROM enrollments e JOIN programs p ON p.id = e.program_id
        WHERE e.status <> 'dropped'
        ORDER BY e.beneficiary_id, p.stage DESC, e.enrolled_at DESC)
      SELECT name AS stage, count(*)::int AS n FROM cur GROUP BY name, stage ORDER BY min(stage), name`),
    q<{ district: string; n: number }>(sql`
      SELECT district, count(*)::int AS n FROM beneficiaries GROUP BY district ORDER BY n DESC LIMIT 8`),
    q<{ id: number; type: string; title: string; occurred_at: string; beneficiary_id: number; name: string; uid: string }>(sql`
      SELECT t.id, t.type, t.title, t.occurred_at, b.id AS beneficiary_id, b.first_name || ' ' || b.last_name AS name, b.uid
      FROM timeline_events t JOIN beneficiaries b ON b.id = t.beneficiary_id
      ORDER BY t.occurred_at DESC, t.id DESC LIMIT 8`),
    getEligible(),
  ]);
  return { kpis: k, byProgram, monthly, stages, districts, recent, eligibleCount: eligible.length, eligibleByProgram: countBy(eligible, (e) => e.to_name) };
}

function countBy<T>(rows: T[], key: (r: T) => string) {
  const m = new Map<string, number>();
  for (const r of rows) m.set(key(r), (m.get(key(r)) ?? 0) + 1);
  return [...m.entries()].map(([name, n]) => ({ name, n })).sort((a, b) => b.n - a.n);
}

/* ───────────────────────── Reports ───────────────────────── */

async function getReportsRaw() {
  const [performance, transitions, gender, yearly, placement] = await Promise.all([
    q<{
      id: number; code: string; name: string; total: number; active: number; completed: number; dropped: number;
      completion_rate: number | null; avg_progress: number | null; avg_days: number | null; female: number;
    }>(sql`
      SELECT p.id, p.code, p.name,
        count(e.id)::int AS total,
        count(e.id) FILTER (WHERE e.status IN ('enrolled','in_progress'))::int AS active,
        count(e.id) FILTER (WHERE e.status = 'completed')::int AS completed,
        count(e.id) FILTER (WHERE e.status = 'dropped')::int AS dropped,
        round(100.0 * count(e.id) FILTER (WHERE e.status = 'completed')
          / nullif(count(e.id) FILTER (WHERE e.status IN ('completed','dropped')), 0), 1)::float AS completion_rate,
        round(avg(e.progress) FILTER (WHERE e.status IN ('enrolled','in_progress')), 0)::float AS avg_progress,
        round(avg(extract(epoch FROM e.completed_at - e.enrolled_at) / 86400) FILTER (WHERE e.status = 'completed'), 0)::float AS avg_days,
        count(e.id) FILTER (WHERE b.gender = 'female')::int AS female
      FROM programs p
      LEFT JOIN enrollments e ON e.program_id = p.id
      LEFT JOIN beneficiaries b ON b.id = e.beneficiary_id
      GROUP BY p.id ORDER BY p.stage, p.id`),
    q<{ from_code: string; from_name: string; to_code: string; to_name: string; moved: number; completed_from: number }>(sql`
      SELECT fp.code AS from_code, fp.name AS from_name, tp.code AS to_code, tp.name AS to_name,
        count(DISTINCT a.beneficiary_id)::int AS moved,
        (SELECT count(*) FROM enrollments c WHERE c.program_id = fp.id AND c.status = 'completed')::int AS completed_from
      FROM enrollments a
      JOIN enrollments bnext ON bnext.beneficiary_id = a.beneficiary_id AND bnext.program_id <> a.program_id
        AND bnext.enrolled_at >= a.completed_at
      JOIN programs fp ON fp.id = a.program_id
      JOIN programs tp ON tp.id = bnext.program_id
      WHERE a.status = 'completed' AND tp.stage > fp.stage
        AND NOT EXISTS (                 -- only the *next* hop, not every later program
          SELECT 1 FROM enrollments mid JOIN programs mp ON mp.id = mid.program_id
          WHERE mid.beneficiary_id = a.beneficiary_id AND mid.enrolled_at > a.completed_at AND mid.enrolled_at < bnext.enrolled_at)
      GROUP BY fp.id, fp.code, fp.name, tp.id, tp.code, tp.name, fp.stage, tp.stage
      ORDER BY fp.stage, tp.stage`),
    q<{ code: string; female: number; male: number; other: number }>(sql`
      SELECT p.code,
        count(*) FILTER (WHERE b.gender = 'female')::int AS female,
        count(*) FILTER (WHERE b.gender = 'male')::int AS male,
        count(*) FILTER (WHERE b.gender NOT IN ('female','male'))::int AS other
      FROM enrollments e JOIN programs p ON p.id = e.program_id JOIN beneficiaries b ON b.id = e.beneficiary_id
      GROUP BY p.id, p.code, p.stage ORDER BY p.stage, p.id`),
    q<{ year: number; code: string; completions: number }>(sql`
      SELECT extract(year FROM e.completed_at)::int AS year, p.code, count(*)::int AS completions
      FROM enrollments e JOIN programs p ON p.id = e.program_id
      WHERE e.status = 'completed' GROUP BY 1, 2, p.stage ORDER BY 1, p.stage`),
    q<{ placed: number; avg_salary: number | null; min_salary: number | null; max_salary: number | null }>(sql`
      SELECT count(*)::int AS placed,
        round(avg(substring(e.outcome FROM '₹([0-9]+)')::int))::float AS avg_salary,
        min(substring(e.outcome FROM '₹([0-9]+)')::int)::float AS min_salary,
        max(substring(e.outcome FROM '₹([0-9]+)')::int)::float AS max_salary
      FROM enrollments e JOIN programs p ON p.id = e.program_id
      WHERE p.code = 'IHP' AND e.status = 'completed'`),
  ]);
  return { performance, transitions, gender, yearly, placement: placement[0] };
}

/* ───────────────────────── Exports ───────────────────────── */

export function exportBeneficiaries() {
  return q<Record<string, unknown>>(sql`
    SELECT b.uid AS nirmaan_id, b.first_name, b.last_name, b.gender, b.date_of_birth::text, b.phone, b.email,
      b.education_level, b.institution, b.district, b.state, b.registered_at::text,
      (SELECT string_agg(p.code || ':' || e.status, '; ' ORDER BY e.enrolled_at) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE e.beneficiary_id = b.id) AS journey
    FROM beneficiaries b ORDER BY b.id`);
}
export function exportEnrollments() {
  return q<Record<string, unknown>>(sql`
    SELECT b.uid AS nirmaan_id, b.first_name || ' ' || b.last_name AS name, p.code AS program, p.name AS program_name,
      e.status, e.progress, e.cohort, e.outcome, e.enrolled_at::text, e.completed_at::text
    FROM enrollments e JOIN beneficiaries b ON b.id = e.beneficiary_id JOIN programs p ON p.id = e.program_id
    ORDER BY b.id, e.enrolled_at`);
}

/* ───────────────────────── Cached read API ─────────────────────────
 * Every read below is memoised in-process and invalidated on any write
 * (see invalidateAll() in app/actions.ts), so pages render from memory.
 */
const k = (name: string, args: unknown) => `${name}:${JSON.stringify(args ?? null)}`;

export const listPrograms = () => cached(k("programs", null), listProgramsRaw);
export const getProgram = (id: number) => cached(k("program", id), () => getProgramRaw(id));
export const getEligible = (opts: { beneficiaryId?: number; programId?: number } = {}) => cached(k("eligible", opts), () => getEligibleRaw(opts));
export const getUpcomingEligible = (opts: { programId?: number } = {}) => cached(k("upcoming", opts), () => getUpcomingEligibleRaw(opts));
export const listBeneficiaries = (f: Parameters<typeof listBeneficiariesRaw>[0]) => cached(k("beneficiaries", f), () => listBeneficiariesRaw(f));
export const getBeneficiary = (id: number) => cached(k("beneficiary", id), () => getBeneficiaryRaw(id));
export const getDashboard = () => cached(k("dashboard", null), getDashboardRaw);
export const getReports = () => cached(k("reports", null), getReportsRaw);

/** Instant search used by the Ctrl+K quick-find box. */
export function quickSearch(term: string) {
  const t = term.trim().toLowerCase();
  if (t.length < 2) return Promise.resolve([]);
  return cached(k("quick", t), () =>
    q<{ id: number; uid: string; name: string; district: string; current: string | null }>(sql`
      SELECT b.id, b.uid, b.first_name || ' ' || b.last_name AS name, b.district,
        (SELECT p.code || ' · ' || replace(e.status, '_', ' ') FROM enrollments e JOIN programs p ON p.id = e.program_id
          WHERE e.beneficiary_id = b.id ORDER BY e.enrolled_at DESC LIMIT 1) AS current
      FROM beneficiaries b
      WHERE lower(b.first_name || ' ' || b.last_name) LIKE ${"%" + t + "%"} OR lower(b.uid) LIKE ${"%" + t + "%"} OR b.phone LIKE ${"%" + t + "%"}
      ORDER BY (lower(b.first_name) LIKE ${t + "%"}) DESC, b.first_name LIMIT 8`),
  );
}

/** Users (admin screen). */
export function listUsers() {
  return q<{ id: string; name: string; email: string; role: string; program_id: number | null; program_name: string | null; created_at: string }>(sql`
    SELECT u.id, u.name, u.email, u.role, u.program_id, p.name AS program_name, u.created_at
    FROM "user" u LEFT JOIN programs p ON p.id = u.program_id
    ORDER BY CASE u.role WHEN 'admin' THEN 0 WHEN 'program_manager' THEN 1 WHEN 'field_officer' THEN 2 ELSE 3 END, u.created_at`);
}

/* ───────────────────────── Home dashboard (redesign) ───────────────────────── */

type Series = { month: string; v: number }[];

async function getHomeRaw() {
  const [cum, funnelRows, transition, share, alertsRaw] = await Promise.all([
    // Cumulative monthly counts for the last 12 months (sparklines) + 6-month growth — single pass.
    q<{ m: string; total: number; school: number; skill: number; placed: number }>(sql`
      WITH months AS (SELECT generate_series(date_trunc('month', now()) - interval '12 months', date_trunc('month', now()), interval '1 month') AS m),
      ev AS (
        SELECT 'total' AS k, registered_at AS t FROM beneficiaries
        UNION ALL
        SELECT 'school', min(e.completed_at) FROM enrollments e JOIN programs p ON p.id = e.program_id
          WHERE p.code = 'SAP' AND e.status = 'completed' GROUP BY e.beneficiary_id
        UNION ALL
        SELECT 'skill', e.enrolled_at FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'SDP'
        UNION ALL
        SELECT 'placed', e.completed_at FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'IHP' AND e.status = 'completed')
      SELECT to_char(months.m, 'Mon YY') AS m,
        count(*) FILTER (WHERE ev.k = 'total' AND ev.t < months.m + interval '1 month')::int AS total,
        count(*) FILTER (WHERE ev.k = 'school' AND ev.t < months.m + interval '1 month')::int AS school,
        count(*) FILTER (WHERE ev.k = 'skill' AND ev.t < months.m + interval '1 month')::int AS skill,
        count(*) FILTER (WHERE ev.k = 'placed' AND ev.t < months.m + interval '1 month')::int AS placed
      FROM months CROSS JOIN ev
      GROUP BY months.m ORDER BY months.m`),
    q<{ registered: number; skilling: number; qualified: number; placed: number; in_skill_now: number }>(sql`
      SELECT
        (SELECT count(*) FROM beneficiaries)::int AS registered,
        (SELECT count(DISTINCT e.beneficiary_id) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'SDP')::int AS skilling,
        (SELECT count(DISTINCT e.beneficiary_id) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'SDP' AND e.status = 'completed')::int AS qualified,
        (SELECT count(DISTINCT e.beneficiary_id) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'IHP' AND e.status = 'completed')::int AS placed,
        (SELECT count(*) FROM enrollments e JOIN programs p ON p.id = e.program_id WHERE p.code = 'SDP' AND e.status IN ('enrolled','in_progress'))::int AS in_skill_now`),
    // Monthly transition rate: of everyone who completed a feeder program by month end,
    // the share who had moved on to a later-stage program by then. Each completion's
    // "moved on" date is computed once, then aggregated per month.
    q<{ m: string; rate: number | null }>(sql`
      WITH done AS (
        SELECT e.beneficiary_id, e.completed_at, p.stage FROM enrollments e JOIN programs p ON p.id = e.program_id
        WHERE e.status = 'completed' AND EXISTS (SELECT 1 FROM pathways pw WHERE pw.from_program_id = p.id)),
      fd AS (
        SELECT d.completed_at,
          (SELECT min(n.enrolled_at) FROM enrollments n JOIN programs np ON np.id = n.program_id
            WHERE n.beneficiary_id = d.beneficiary_id AND np.stage > d.stage AND n.enrolled_at >= d.completed_at) AS moved_at
        FROM done d),
      months AS (
        SELECT generate_series(date_trunc('month', (SELECT min(completed_at) FROM done)), date_trunc('month', now()), interval '1 month') AS m)
      SELECT to_char(months.m, 'Mon YY') AS m,
        round(100.0 * count(*) FILTER (WHERE fd.moved_at < months.m + interval '1 month') / nullif(count(*), 0), 1)::float AS rate
      FROM months JOIN fd ON fd.completed_at < months.m + interval '1 month'
      GROUP BY months.m ORDER BY months.m`),
    q<{ id: number; code: string; name: string; n: number }>(sql`
      SELECT p.id, p.code, p.name, count(e.id)::int AS n FROM programs p LEFT JOIN enrollments e ON e.program_id = p.id
      GROUP BY p.id ORDER BY p.stage, p.id`),
    q<{ transitions_30d: number; last_transition: string | null }>(sql`
      SELECT count(*)::int AS transitions_30d, max(n.enrolled_at) AS last_transition
      FROM enrollments n JOIN programs np ON np.id = n.program_id
      WHERE n.enrolled_at > now() - interval '30 days' AND EXISTS (
        SELECT 1 FROM enrollments d JOIN programs dp ON dp.id = d.program_id
        WHERE d.beneficiary_id = n.beneficiary_id AND d.status = 'completed' AND dp.stage < np.stage)`),
  ]);

  const eligible = await getEligible();
  const uniq = [...new Map(eligible.map((e) => [`${e.beneficiary_id}-${e.to_id}`, e])).values()];
  const byTarget = (code: string) => uniq.filter((e) => e.to_code === code);
  const latest = (rows: EligibleRow[]) => rows.reduce<string | null>((a, r) => (!a || r.completed_at > a ? r.completed_at : a), null);

  // Journey in focus: someone who has completed skilling and is ready for Impact Hiring,
  // preferring a full School → Skilling journey.
  const ihp = byTarget("IHP");
  const withSchool = ihp.length
    ? new Set(
        (await q<{ id: number }>(sql`
          SELECT DISTINCT e.beneficiary_id AS id FROM enrollments e JOIN programs p ON p.id = e.program_id
          WHERE p.code = 'SAP' AND e.status = 'completed'
            AND e.beneficiary_id IN (${sql.join(ihp.map((r) => sql`${r.beneficiary_id}`), sql`, `)})`)).map((r) => r.id),
      )
    : new Set<number>();
  const newestFirst = [...ihp].sort((a, b) => (a.completed_at < b.completed_at ? 1 : -1));
  const focusId: number | null =
    newestFirst.find((r) => withSchool.has(r.beneficiary_id))?.beneficiary_id ?? newestFirst[0]?.beneficiary_id ?? uniq[0]?.beneficiary_id ?? null;
  const focus = focusId ? await getBeneficiary(focusId) : null;

  const pick = (k: "total" | "school" | "skill" | "placed"): { value: number; growth: number | null; spark: Series } => {
    const last = cum[cum.length - 1]?.[k] ?? 0;
    const prev = cum[cum.length - 7]?.[k] ?? 0;
    return { value: last, growth: prev ? Math.round(((last - prev) / prev) * 100) : null, spark: cum.map((c) => ({ month: c.m, v: c[k] })) };
  };

  const series = transition.filter((t) => t.rate != null).map((t) => ({ month: t.m, v: t.rate as number }));
  const rateNow = series[series.length - 1]?.v ?? 0;
  const rate6 = series[series.length - 7]?.v ?? null;
  const f = funnelRows[0];
  const totalEnroll = share.reduce((s, p) => s + p.n, 0) || 1;

  return {
    kpis: { total: pick("total"), school: pick("school"), skill: { ...pick("skill"), active: f.in_skill_now }, placed: pick("placed") },
    funnel: [
      { label: "Registered", n: f.registered },
      { label: "Moved to Skilling", n: f.skilling },
      { label: "Qualified for Hiring", n: f.qualified },
      { label: "Placed in Jobs", n: f.placed },
    ],
    focus,
    focusNext: focus ? uniq.find((e) => e.beneficiary_id === focus.b.id) ?? null : null,
    alerts: [
      { kind: "warn" as const, n: byTarget("SDP").length, text: "beneficiaries eligible for Skill Development", at: latest(byTarget("SDP")), href: `/eligibility?program=${byTarget("SDP")[0]?.to_id ?? ""}` },
      { kind: "info" as const, n: ihp.length, text: "referrals pending review for Impact Hiring", at: latest(ihp), href: `/eligibility?program=${ihp[0]?.to_id ?? ""}` },
      { kind: "ok" as const, n: alertsRaw[0].transitions_30d, text: "successful program transitions this month", at: alertsRaw[0].last_transition, href: "/reports" },
    ],
    transition: series,
    rateNow,
    rateChange: rate6 == null ? null : Math.round((rateNow - rate6) * 10) / 10,
    share: share.map((p) => ({ code: p.code, name: p.name, pct: Math.round((100 * p.n) / totalEnroll) })),
  };
}

export const getHome = () => cached(k("home", null), getHomeRaw);
export type HomeData = Awaited<ReturnType<typeof getHomeRaw>>;

/* ───────────────────────── Match review (possible duplicates) ───────────────────────── */

export type MatchPair = {
  a_id: number; a_uid: string; a_name: string; a_dob: string; a_phone: string | null; a_district: string; a_registered: string; a_enrollments: number;
  b_id: number; b_uid: string; b_name: string; b_dob: string; b_phone: string | null; b_district: string; b_registered: string; b_enrollments: number;
  reason: string;
};

function findMatchesRaw() {
  return q<MatchPair>(sql`
    SELECT a.id AS a_id, a.uid AS a_uid, a.first_name || ' ' || a.last_name AS a_name, a.date_of_birth::text AS a_dob, a.phone AS a_phone,
           a.district AS a_district, a.registered_at AS a_registered,
           (SELECT count(*) FROM enrollments e WHERE e.beneficiary_id = a.id)::int AS a_enrollments,
           b.id AS b_id, b.uid AS b_uid, b.first_name || ' ' || b.last_name AS b_name, b.date_of_birth::text AS b_dob, b.phone AS b_phone,
           b.district AS b_district, b.registered_at AS b_registered,
           (SELECT count(*) FROM enrollments e WHERE e.beneficiary_id = b.id)::int AS b_enrollments,
           CASE
             WHEN a.phone IS NOT NULL AND a.phone = b.phone THEN 'Same mobile number'
             WHEN lower(a.first_name) = lower(b.first_name) AND lower(a.last_name) = lower(b.last_name) AND a.date_of_birth = b.date_of_birth THEN 'Same name and date of birth'
             ELSE 'Similar name, same date of birth and district'
           END AS reason
    FROM beneficiaries a
    JOIN beneficiaries b ON a.id < b.id
    WHERE (
        (a.phone IS NOT NULL AND a.phone = b.phone)
     OR (lower(a.first_name) = lower(b.first_name) AND lower(a.last_name) = lower(b.last_name) AND a.date_of_birth = b.date_of_birth)
     OR (a.date_of_birth = b.date_of_birth AND a.district = b.district AND lower(a.last_name) = lower(b.last_name)
         AND left(lower(a.first_name), 3) = left(lower(b.first_name), 3))
    )
    AND NOT EXISTS (SELECT 1 FROM match_dismissals d WHERE d.a_id = a.id AND d.b_id = b.id)
    ORDER BY b.registered_at DESC`);
}
export const findMatches = () => cached(k("matches", null), findMatchesRaw);

/** Pre-compute the heavy shared views (startup and right after every write). */
export function warmCaches() {
  return Promise.allSettled([listPrograms(), getEligible(), getUpcomingEligible(), getHome(), getDashboard(), getReports(), findMatches(), getDistrictStats()]);
}

/* ───────────────────────── District map ───────────────────────── */

export type DistrictRow = {
  district: string; beneficiaries: number; active: number; completed: number; closed: number; placed: number; eligible: number;
};

async function getDistrictStatsRaw(): Promise<DistrictRow[]> {
  const [rows, eligible] = await Promise.all([
    q<Omit<DistrictRow, "eligible">>(sql`
      SELECT b.district,
        count(DISTINCT b.id)::int AS beneficiaries,
        count(e.id) FILTER (WHERE e.status IN ('enrolled','in_progress'))::int AS active,
        count(e.id) FILTER (WHERE e.status = 'completed')::int AS completed,
        count(e.id) FILTER (WHERE e.status IN ('completed','dropped'))::int AS closed,
        count(e.id) FILTER (WHERE p.code = 'IHP' AND e.status = 'completed')::int AS placed
      FROM beneficiaries b
      LEFT JOIN enrollments e ON e.beneficiary_id = b.id
      LEFT JOIN programs p ON p.id = e.program_id
      GROUP BY b.district ORDER BY beneficiaries DESC`),
    getEligible(),
  ]);
  const elig = new Map<string, Set<number>>();
  for (const e of eligible) {
    if (!elig.has(e.district)) elig.set(e.district, new Set());
    elig.get(e.district)!.add(e.beneficiary_id);
  }
  return rows.map((r) => ({ ...r, eligible: elig.get(r.district)?.size ?? 0 }));
}
export const getDistrictStats = () => cached(k("districts", null), getDistrictStatsRaw);
