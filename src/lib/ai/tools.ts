import "server-only";
import { z } from "zod";
import { getBeneficiary, getBeneficiaryByEmail, getDashboard, getEligible, getReports, getUpcomingEligible, listBeneficiaries, listPrograms, getProgram } from "@/lib/data";
import { can, maskEmail, maskPhone, type AppUser } from "@/lib/rbac";

/** Human-readable label shown in the chat UI while a tool runs. */
export const TOOL_LABELS: Record<string, string> = {
  search_beneficiaries: "Searching beneficiaries",
  get_beneficiary: "Opening beneficiary profile",
  get_my_journey: "Opening your journey",
  list_programs: "Reading programs",
  get_eligible: "Checking eligibility",
  get_overview: "Reading dashboard",
  get_reports: "Reading reports",
};

const json = (v: unknown) => JSON.stringify(v);

/** Provider-neutral tool: a name, a description, a Zod input schema and a function that returns JSON text. */
export type AssistantTool = {
  name: string;
  description: string;
  inputSchema: z.ZodObject;
  run: (input: never) => Promise<string>;
};
// Typed helper so each tool's run() receives its schema's parsed input.
function tool<S extends z.ZodObject>(t: { name: string; description: string; inputSchema: S; run: (input: z.infer<S>) => Promise<string> }): AssistantTool {
  return t as unknown as AssistantTool;
}

/**
 * Read-only tools the assistant can call. They reuse the same cached queries as
 * the UI, and apply the signed-in user's role (personal details are masked for
 * roles without "pii:view").
 */
export function makeTools(user: AppUser): AssistantTool[] {
  const pii = can(user, "pii:view");
  const canLookupOther = can(user, "ai:beneficiary");

  async function programIdByCode(code?: string) {
    if (!code) return undefined;
    const p = (await listPrograms()).find((x) => x.code.toLowerCase() === code.toLowerCase() || x.name.toLowerCase() === code.toLowerCase());
    return p?.id;
  }

  const staffTools: AssistantTool[] = canLookupOther
    ? [
        tool({
          name: "search_beneficiaries",
          description:
            "Search beneficiaries by name, Nirmaan ID (e.g. NO-2026-00012), phone or district, optionally filtered by program and enrollment status. Returns up to 25 matches with their program journey and a profile link. Call with no query to list recent registrations.",
          inputSchema: z.object({
            query: z.string().optional().describe("Free text: name, Nirmaan ID, phone or district"),
            program_code: z.string().optional().describe("Program code or name, e.g. SAP, SDP, IHP"),
            status: z.enum(["enrolled", "in_progress", "completed", "dropped"]).optional(),
            page: z.number().int().min(1).optional(),
          }),
          run: async ({ query, program_code, status, page }) => {
            const program = await programIdByCode(program_code);
            const r = await listBeneficiaries({ q: query, program, status, page });
            return json({
              total_matches: r.total,
              page: r.page,
              results: r.rows.map((b) => ({
                name: `${b.first_name} ${b.last_name}`,
                nirmaan_id: b.uid,
                age: b.age,
                gender: b.gender,
                district: b.district,
                education: b.education_level,
                journey: b.programs,
                latest: b.current,
                registered: b.registered_at,
                url: `/beneficiaries/${b.id}`,
              })),
            });
          },
        }),

        tool({
          name: "get_beneficiary",
          description:
            "Full profile of one beneficiary: personal details, every program enrollment (status, progress, cohort, outcome), recent timeline events and which next-stage programs they are eligible for. Accepts the numeric id from a profile URL or a Nirmaan ID.",
          inputSchema: z.object({
            id_or_nirmaan_id: z.string().describe("e.g. '12' or 'NO-2026-00012'"),
          }),
          run: async ({ id_or_nirmaan_id }) => {
            let id = Number(id_or_nirmaan_id);
            if (!Number.isInteger(id)) {
              const r = await listBeneficiaries({ q: id_or_nirmaan_id });
              const hit = r.rows.find((x) => x.uid.toLowerCase() === id_or_nirmaan_id.toLowerCase()) ?? r.rows[0];
              if (!hit) return json({ error: "No beneficiary found" });
              id = hit.id;
            }
            const d = await getBeneficiary(id);
            if (!d) return json({ error: "No beneficiary found" });
            const { b } = d;
            return json({
              url: `/beneficiaries/${b.id}`,
              nirmaan_id: b.uid,
              name: `${b.first_name} ${b.last_name}`,
              gender: b.gender,
              age: b.age,
              date_of_birth: pii ? b.date_of_birth : "hidden for your role",
              phone: pii ? b.phone : maskPhone(b.phone),
              email: pii ? b.email : maskEmail(b.email),
              guardian: pii ? b.guardian_name : "hidden for your role",
              education: b.education_level,
              institution: b.institution,
              location: `${b.district}, ${b.state}`,
              registered: b.registered_at,
              enrollments: d.journey.map((j) => ({
                program: j.name, code: j.code, stage: j.stage, status: j.status, progress: j.progress,
                cohort: j.cohort, outcome: j.outcome, enrolled: j.enrolled_at, completed: j.completed_at,
              })),
              eligible_next: d.eligible.map((e) => ({ program: e.to_name, via: e.from_name, completed_feeder_on: e.completed_at })),
              recent_timeline: d.timeline.slice(0, 12).map((t) => ({ when: t.occurred_at, event: t.title, detail: t.detail })),
            });
          },
        }),

        tool({
          name: "get_eligible",
          description:
            "Beneficiaries who completed a program and now qualify for the next stage of support but are not yet enrolled. Optionally filter to one target program. Set include_upcoming to also list people who will qualify soon (age threshold).",
          inputSchema: z.object({
            program_code: z.string().optional().describe("Target program code or name, e.g. SDP or IHP"),
            include_upcoming: z.boolean().optional(),
          }),
          run: async ({ program_code, include_upcoming }) => {
            const programId = await programIdByCode(program_code);
            const rows = await getEligible(programId ? { programId } : {});
            const seen = new Set<string>();
            const list = rows.filter((r) => {
              const key = `${r.beneficiary_id}-${r.to_id}`;
              return seen.has(key) ? false : (seen.add(key), true);
            });
            const byProgram: Record<string, number> = {};
            for (const r of list) byProgram[r.to_name] = (byProgram[r.to_name] ?? 0) + 1;
            const upcoming = include_upcoming ? await getUpcomingEligible(programId ? { programId } : {}) : [];
            return json({
              eligible_count: list.length,
              eligible_by_program: byProgram,
              eligible: list.slice(0, 40).map((r) => ({
                name: `${r.first_name} ${r.last_name}`, nirmaan_id: r.uid, age: r.age, district: r.district,
                next_program: r.to_name, completed: r.from_name, completed_on: r.completed_at, url: `/beneficiaries/${r.beneficiary_id}`,
              })),
              truncated: list.length > 40,
              upcoming: upcoming.slice(0, 25).map((r) => ({
                name: `${r.first_name} ${r.last_name}`, age: r.age, next_program: r.to_name, eligible_from: r.eligible_on, url: `/beneficiaries/${r.beneficiary_id}`,
              })),
              bulk_enroll_page: "/eligibility",
            });
          },
        }),
      ]
    : [
        tool({
          name: "get_my_journey",
          description: "Returns the signed-in user's own personal beneficiary profile, program enrollments, timeline, and next-stage eligibility.",
          inputSchema: z.object({}),
          run: async () => {
            const d = await getBeneficiaryByEmail(user.email);
            if (!d) return json({ message: "No personal beneficiary record is linked to your account yet." });
            const { b } = d;
            return json({
              url: `/beneficiaries/${b.id}`,
              nirmaan_id: b.uid,
              name: `${b.first_name} ${b.last_name}`,
              gender: b.gender,
              age: b.age,
              education: b.education_level,
              institution: b.institution,
              location: `${b.district}, ${b.state}`,
              registered: b.registered_at,
              enrollments: d.journey.map((j) => ({
                program: j.name, code: j.code, stage: j.stage, status: j.status, progress: j.progress,
                cohort: j.cohort, outcome: j.outcome, enrolled: j.enrolled_at, completed: j.completed_at,
              })),
              eligible_next: d.eligible.map((e) => ({ program: e.to_name, via: e.from_name, completed_feeder_on: e.completed_at })),
              recent_timeline: d.timeline.slice(0, 12).map((t) => ({ when: t.occurred_at, event: t.title, detail: t.detail })),
            });
          },
        }),
      ];

  return [
    ...staffTools,

    tool({
      name: "list_programs",
      description: "All Nirmaan programs with lifecycle stage, age band, capacity and enrollment counts (total, active, completed, dropped), plus a link to each program page.",
      inputSchema: z.object({}),
      run: async () => {
        const programs = await listPrograms();
        const details = await Promise.all(programs.map((p) => getProgram(p.id)));
        return json(
          programs.map((p, i) => ({
            code: p.code, name: p.name, stage: p.stage, category: p.category, status: p.status,
            ages: p.min_age != null ? `${p.min_age}-${p.max_age ?? "+"}` : null, capacity: p.capacity,
            total: p.total, active: p.active, completed: p.completed, dropped: p.dropped,
            leads_to: details[i]?.pathwaysOut.map((x) => `${x.to_name}${x.min_age ? ` (age ${x.min_age}+)` : ""}`),
            url: `/programs/${p.id}`,
          })),
        );
      },
    }),

    tool({
      name: "get_overview",
      description: "Organisation-wide dashboard numbers: total beneficiaries, active enrollments, completions, multi-program share, placement rate, enrollments by program and status, current lifecycle stage distribution, top districts and monthly registrations/completions for the last 24 months.",
      inputSchema: z.object({}),
      run: async () => {
        const d = await getDashboard();
        return json({ kpis: d.kpis, eligible_for_next_stage: d.eligibleCount, by_program: d.byProgram, current_stage: d.stages, top_districts: d.districts, monthly: d.monthly });
      },
    }),

    tool({
      name: "get_reports",
      description: "Program performance analytics: per-program completion rate, dropout, average progress, average days to complete, female share; program-to-program transition rates; Impact Hiring placements and salary range; completions per year; gender split.",
      inputSchema: z.object({}),
      run: async () => json(await getReports()),
    }),
  ];
}
