"use server";

import { eq, sql } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { db } from "@/db";
import { beneficiaries, enrollments, pathways, programs, timelineEvents, user as userTable } from "@/db/schema";
import { invalidateAll } from "@/lib/cache";
import { findPossibleDuplicates, getBeneficiaryDuplicateIndex, listPrograms, warmCaches } from "@/lib/data";
import {
  normalizeAndValidateRow,
  type DuplicateHit,
  type ImportFieldKey,
  type PreviewRow,
} from "@/lib/import-beneficiaries";
import { ROLES, canActOnProgram } from "@/lib/rbac";
import { ForbiddenError, requirePermission } from "@/lib/session";

/** After any write: drop the query cache and re-render. */
function refresh() {
  invalidateAll();
  // Start recomputing shared views now; the next page render reuses these in-flight queries.
  void warmCaches();
  revalidatePath("/", "layout");
}

const s = (v: FormDataEntryValue | null) => (typeof v === "string" && v.trim() !== "" ? v.trim() : undefined);
const n = (v: FormDataEntryValue | null) => (s(v) !== undefined ? Number(v) : undefined);

/* ───────────── Beneficiary registration ───────────── */

const BeneficiarySchema = z.object({
  firstName: z.string().min(1, "First name is required"),
  lastName: z.string().min(1, "Last name is required"),
  gender: z.enum(["female", "male", "other"]),
  dateOfBirth: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Date of birth is required"),
  phone: z.string().regex(/^[6-9]\d{9}$/, "Enter a 10-digit Indian mobile number").optional(),
  email: z.email("Invalid email").optional(),
  guardianName: z.string().optional(),
  educationLevel: z.string().min(1, "Education level is required"),
  institution: z.string().optional(),
  district: z.string().min(1, "District is required"),
  state: z.string().min(1, "State is required"),
  programId: z.number().int().positive().optional(),
});

export type RegisterState = {
  errors?: Record<string, string>;
  duplicates?: Awaited<ReturnType<typeof findPossibleDuplicates>>;
  values?: Record<string, string>;
};

export async function registerBeneficiary(_prev: RegisterState, form: FormData): Promise<RegisterState> {
  const user = await requirePermission("beneficiary:write");
  const values = Object.fromEntries([...form.entries()].map(([k, v]) => [k, String(v)]));
  const parsed = BeneficiarySchema.safeParse({
    firstName: s(form.get("firstName")),
    lastName: s(form.get("lastName")),
    gender: s(form.get("gender")),
    dateOfBirth: s(form.get("dateOfBirth")),
    phone: s(form.get("phone")),
    email: s(form.get("email")),
    guardianName: s(form.get("guardianName")),
    educationLevel: s(form.get("educationLevel")),
    institution: s(form.get("institution")),
    district: s(form.get("district")),
    state: s(form.get("state")),
    programId: n(form.get("programId")),
  });
  if (!parsed.success) {
    const errors: Record<string, string> = {};
    for (const issue of parsed.error.issues) errors[String(issue.path[0])] = issue.message;
    return { errors, values };
  }
  const d = parsed.data;
  if (d.programId && !canActOnProgram(user, d.programId))
    return { errors: { programId: "You can only enroll beneficiaries into the program you manage." }, values };
  if (new Date(d.dateOfBirth) > new Date()) return { errors: { dateOfBirth: "Date of birth is in the future" }, values };

  // Prevent fragmented records: warn if this person may already exist.
  if (form.get("confirmNew") !== "yes") {
    const dups = await findPossibleDuplicates(d);
    if (dups.length) return { duplicates: dups, values };
  }

  const now = new Date();
  const id = await db.transaction(async (tx) => {
    const [b] = await tx
      .insert(beneficiaries)
      .values({ ...d, uid: `TMP-${crypto.randomUUID()}`, registeredAt: now, createdBy: user.email })
      .returning({ id: beneficiaries.id });
    const uid = `NO-${now.getFullYear()}-${String(b.id).padStart(5, "0")}`;
    await tx.update(beneficiaries).set({ uid }).where(eq(beneficiaries.id, b.id));
    await tx.insert(timelineEvents).values({
      beneficiaryId: b.id, type: "registered", title: "Registered with Nirmaan", detail: `Nirmaan ID ${uid} issued`, occurredAt: now, actor: user.name,
    });
    if (d.programId) {
      const [p] = await tx.select().from(programs).where(eq(programs.id, d.programId));
      if (p) {
        await tx.insert(enrollments).values({ beneficiaryId: b.id, programId: p.id, status: "enrolled", enrolledAt: now, cohort: cohortFor(p.code, now) });
        await tx.insert(timelineEvents).values({ beneficiaryId: b.id, programId: p.id, type: "enrolled", title: `Enrolled in ${p.name}`, occurredAt: now, actor: user.name });
      }
    }
    return b.id;
  });
  refresh();
  redirect(`/beneficiaries/${id}?registered=1`);
}

function cohortFor(code: string, d: Date) {
  return `${code}-${d.getFullYear()}-${d.getMonth() < 6 ? "A" : "B"}`;
}

/* ───────────── Bulk import from Excel / CSV ───────────── */

export type ImportBatchInput = {
  rows: Record<string, string>[];
  mapping: Record<ImportFieldKey, string>;
  defaultProgramId?: number;
};

export type ImportCommitResult = {
  imported: number;
  skippedDuplicates: number;
  failed: number;
  createdIds: number[];
};

async function evaluateImportRows(
  user: Awaited<ReturnType<typeof requirePermission>>,
  input: ImportBatchInput,
): Promise<PreviewRow[]> {
  if (input.defaultProgramId && !canActOnProgram(user, input.defaultProgramId)) {
    throw new ForbiddenError("You can only enroll beneficiaries into the program you manage.");
  }
  const allowedPrograms = (await listPrograms())
    .filter((p) => p.status === "active" && canActOnProgram(user, p.id))
    .map((p) => ({ id: p.id, code: p.code, name: p.name }));

  const dbIndex = await getBeneficiaryDuplicateIndex();
  const seenPhones = new Map<string, number>();
  const seenNameDob = new Map<string, number>();

  return input.rows.map((raw, idx) => {
    const rowNumber = idx + 2; // 1-based sheet row (row 1 is headers)
    const { data, errors } = normalizeAndValidateRow(raw, input.mapping, allowedPrograms, input.defaultProgramId);

    let duplicate: DuplicateHit | null = null;
    if (!errors.length) {
      const nameDobKey = `${data.firstName.trim().toLowerCase()}|${data.lastName.trim().toLowerCase()}|${data.dateOfBirth}`;
      const dbPhone = data.phone ? dbIndex.byPhone.get(data.phone) : undefined;
      const dbName = dbIndex.byNameDob.get(nameDobKey);
      if (dbPhone) {
        duplicate = { ...dbPhone, reason: "Same mobile number" };
      } else if (dbName) {
        duplicate = { ...dbName, reason: "Same name and date of birth" };
      } else if (data.phone && seenPhones.has(data.phone)) {
        duplicate = { id: 0, uid: `Row ${seenPhones.get(data.phone)}`, name: `${data.firstName} ${data.lastName}`, reason: "Duplicate mobile in file" };
      } else if (seenNameDob.has(nameDobKey)) {
        duplicate = { id: 0, uid: `Row ${seenNameDob.get(nameDobKey)}`, name: `${data.firstName} ${data.lastName}`, reason: "Duplicate name & DOB in file" };
      }
      if (data.phone && !seenPhones.has(data.phone)) seenPhones.set(data.phone, rowNumber);
      if (!seenNameDob.has(nameDobKey)) seenNameDob.set(nameDobKey, rowNumber);
    }

    return { rowNumber, data, errors, duplicate };
  });
}

export async function previewBeneficiaryImport(input: ImportBatchInput): Promise<PreviewRow[]> {
  const user = await requirePermission("beneficiary:write");
  return evaluateImportRows(user, input);
}

export async function importBeneficiaries(input: ImportBatchInput & { skipDuplicates: boolean }): Promise<ImportCommitResult> {
  const user = await requirePermission("beneficiary:write");
  const evaluated = await evaluateImportRows(user, input);

  let imported = 0;
  let skippedDuplicates = 0;
  let failed = 0;
  const createdIds: number[] = [];

  const allPrograms = await listPrograms();
  const programMap = new Map(allPrograms.map((p) => [p.id, p]));
  const now = new Date();

  await db.transaction(async (tx) => {
    for (const row of evaluated) {
      if (row.errors.length) {
        failed++;
        continue;
      }
      if (row.duplicate && input.skipDuplicates) {
        skippedDuplicates++;
        continue;
      }

      const d = row.data;
      const [b] = await tx
        .insert(beneficiaries)
        .values({
          firstName: d.firstName,
          lastName: d.lastName,
          gender: d.gender,
          dateOfBirth: d.dateOfBirth,
          phone: d.phone ?? null,
          email: d.email ?? null,
          guardianName: d.guardianName ?? null,
          educationLevel: d.educationLevel,
          institution: d.institution ?? null,
          district: d.district,
          state: d.state,
          registeredAt: now,
          createdBy: user.email,
          uid: `TMP-${crypto.randomUUID()}`,
        })
        .returning({ id: beneficiaries.id });

      const uid = `NO-${now.getFullYear()}-${String(b.id).padStart(5, "0")}`;
      await tx.update(beneficiaries).set({ uid }).where(eq(beneficiaries.id, b.id));
      await tx.insert(timelineEvents).values({
        beneficiaryId: b.id,
        type: "registered",
        title: "Registered with Nirmaan",
        detail: `Nirmaan ID ${uid} issued (spreadsheet import)`,
        occurredAt: now,
        actor: user.name,
      });

      if (d.programId) {
        const prog = programMap.get(d.programId);
        if (prog) {
          await tx.insert(enrollments).values({
            beneficiaryId: b.id,
            programId: prog.id,
            status: "enrolled",
            enrolledAt: now,
            cohort: cohortFor(prog.code, now),
          });
          await tx.insert(timelineEvents).values({
            beneficiaryId: b.id,
            programId: prog.id,
            type: "enrolled",
            title: `Enrolled in ${prog.name}`,
            occurredAt: now,
            actor: user.name,
          });
        }
      }

      imported++;
      createdIds.push(b.id);
    }
  });

  if (imported > 0) refresh();
  return { imported, skippedDuplicates, failed, createdIds };
}

/* ───────────── Enrollment & progress ───────────── */

export async function enrollBeneficiary(form: FormData) {
  const user = await requirePermission("enrollment:write");
  const beneficiaryId = Number(form.get("beneficiaryId"));
  const programId = Number(form.get("programId"));
  if (!beneficiaryId || !programId) return;
  if (!canActOnProgram(user, programId)) throw new ForbiddenError("You can only enroll into the program you manage.");
  const [p] = await db.select().from(programs).where(eq(programs.id, programId));
  if (!p) return;
  const now = new Date();
  const inserted = await db
    .insert(enrollments)
    .values({ beneficiaryId, programId, status: "enrolled", enrolledAt: now, cohort: s(form.get("cohort")) ?? cohortFor(p.code, now) })
    .onConflictDoNothing()
    .returning({ id: enrollments.id });
  if (inserted.length) {
    const via = s(form.get("via"));
    await db.insert(timelineEvents).values({
      beneficiaryId, programId, type: "enrolled", title: `Enrolled in ${p.name}`,
      detail: via ? `Next-stage transition from ${via}` : null, occurredAt: now, actor: user.name,
    });
  }
  refresh();
}

export async function updateEnrollment(form: FormData) {
  const user = await requirePermission("enrollment:write");
  const id = Number(form.get("enrollmentId"));
  const status = String(form.get("status"));
  if (!["enrolled", "in_progress", "completed", "dropped"].includes(status)) return;
  let progress = Math.max(0, Math.min(100, Number(form.get("progress") ?? 0)));
  if (status === "completed") progress = 100;
  const outcome = s(form.get("outcome")) ?? null;

  const [before] = await db
    .select({ e: enrollments, p: programs })
    .from(enrollments)
    .innerJoin(programs, eq(programs.id, enrollments.programId))
    .where(eq(enrollments.id, id));
  if (!before) return;
  if (!canActOnProgram(user, before.p.id)) throw new ForbiddenError("You can only update enrollments in the program you manage.");
  const now = new Date();
  await db
    .update(enrollments)
    .set({
      status,
      progress,
      outcome,
      completedAt: status === "completed" ? (before.e.completedAt ?? now) : null,
    })
    .where(eq(enrollments.id, id));

  const name = before.p.name;
  let event: { type: string; title: string } | null = null;
  if (status !== before.e.status) {
    event =
      status === "completed" ? { type: "completed", title: `Completed ${name}` }
      : status === "dropped" ? { type: "dropped", title: `Exited ${name} early` }
      : status === "in_progress" ? { type: "progress", title: `Started ${name} (${progress}%)` }
      : { type: "progress", title: `Re-enrolled in ${name}` };
  } else if (progress !== before.e.progress) {
    event = { type: "progress", title: `${name} progress updated to ${progress}%` };
  } else if (outcome !== before.e.outcome) {
    event = { type: "note", title: `${name} outcome updated` };
  }
  if (event) {
    await db.insert(timelineEvents).values({
      beneficiaryId: before.e.beneficiaryId, programId: before.p.id, ...event, detail: outcome, occurredAt: now, actor: user.name,
    });
  }
  refresh();
}

export async function addNote(form: FormData) {
  const user = await requirePermission("note:write");
  const beneficiaryId = Number(form.get("beneficiaryId"));
  const note = s(form.get("note"));
  if (!beneficiaryId || !note) return;
  await db.insert(timelineEvents).values({ beneficiaryId, type: "note", title: "Field note", detail: note, occurredAt: new Date(), actor: user.name });
  refresh();
}

/* ───────────── Programs & pathways ───────────── */

const ProgramSchema = z.object({
  code: z.string().regex(/^[A-Z0-9]{2,8}$/, "2–8 uppercase letters/digits"),
  name: z.string().min(3, "Name is required"),
  category: z.string().min(2, "Category is required"),
  description: z.string().default(""),
  stage: z.number().int().min(1).max(10),
  minAge: z.number().int().min(0).max(100).optional(),
  maxAge: z.number().int().min(0).max(100).optional(),
  durationWeeks: z.number().int().positive().optional(),
  capacity: z.number().int().positive().optional(),
});

export type ProgramState = { errors?: Record<string, string> };

export async function createProgram(_prev: ProgramState, form: FormData): Promise<ProgramState> {
  await requirePermission("program:create");
  const parsed = ProgramSchema.safeParse({
    code: s(form.get("code"))?.toUpperCase(),
    name: s(form.get("name")),
    category: s(form.get("category")),
    description: s(form.get("description")) ?? "",
    stage: n(form.get("stage")) ?? 1,
    minAge: n(form.get("minAge")),
    maxAge: n(form.get("maxAge")),
    durationWeeks: n(form.get("durationWeeks")),
    capacity: n(form.get("capacity")),
  });
  if (!parsed.success) {
    const errors: Record<string, string> = {};
    for (const issue of parsed.error.issues) errors[String(issue.path[0])] = issue.message;
    return { errors };
  }
  const exists = await db.select({ id: programs.id }).from(programs).where(eq(programs.code, parsed.data.code));
  if (exists.length) return { errors: { code: "A program with this code already exists" } };
  const [p] = await db.insert(programs).values(parsed.data).returning({ id: programs.id });
  refresh();
  redirect(`/programs/${p.id}`);
}

export async function setProgramStatus(form: FormData) {
  const user = await requirePermission("program:manage");
  const id = Number(form.get("programId"));
  if (!canActOnProgram(user, id, "program:manage")) throw new ForbiddenError();
  const status = form.get("status") === "archived" ? "archived" : "active";
  await db.update(programs).set({ status }).where(eq(programs.id, id));
  refresh();
}

export async function addPathway(form: FormData) {
  const user = await requirePermission("program:manage");
  const fromProgramId = Number(form.get("fromProgramId"));
  const toProgramId = Number(form.get("toProgramId"));
  if (!fromProgramId || !toProgramId || fromProgramId === toProgramId) return;
  if (!canActOnProgram(user, fromProgramId, "program:manage")) throw new ForbiddenError();
  await db
    .insert(pathways)
    .values({ fromProgramId, toProgramId, minAge: n(form.get("minAge")) ?? null, gender: s(form.get("gender")) ?? null, note: s(form.get("note")) ?? null })
    .onConflictDoNothing();
  refresh();
}

export async function removePathway(form: FormData) {
  const user = await requirePermission("program:manage");
  const id = Number(form.get("pathwayId"));
  const [pw] = await db.select().from(pathways).where(eq(pathways.id, id));
  if (!pw) return;
  if (!canActOnProgram(user, pw.fromProgramId, "program:manage") && !canActOnProgram(user, pw.toProgramId, "program:manage")) throw new ForbiddenError();
  await db.delete(pathways).where(eq(pathways.id, id));
  refresh();
}

/** Enroll every currently-eligible beneficiary for one pathway target in one go. */
export async function bulkEnroll(form: FormData) {
  const user = await requirePermission("enrollment:write");
  const programId = Number(form.get("programId"));
  const ids = form.getAll("beneficiaryIds").map(Number).filter(Boolean);
  if (!programId || !ids.length) return;
  if (!canActOnProgram(user, programId)) throw new ForbiddenError("You can only enroll into the program you manage.");
  const [p] = await db.select().from(programs).where(eq(programs.id, programId));
  if (!p) return;
  const now = new Date();
  for (const beneficiaryId of ids) {
    const r = await db
      .insert(enrollments)
      .values({ beneficiaryId, programId, status: "enrolled", enrolledAt: now, cohort: cohortFor(p.code, now) })
      .onConflictDoNothing()
      .returning({ id: enrollments.id });
    if (r.length)
      await db.insert(timelineEvents).values({
        beneficiaryId, programId, type: "enrolled", title: `Enrolled in ${p.name}`, detail: "Next-stage transition (bulk)", occurredAt: now, actor: user.name,
      });
  }
  refresh();
}

/* ───────────── Users & roles (admin) ───────────── */

export async function updateUserRole(form: FormData) {
  const admin = await requirePermission("users:manage");
  const id = String(form.get("userId"));
  const role = String(form.get("role"));
  if (!(ROLES as readonly string[]).includes(role)) return;
  const programId = role === "program_manager" ? (n(form.get("programId")) ?? null) : null;
  if (id === admin.id && role !== "admin") throw new ForbiddenError("You cannot remove your own administrator role.");
  await db.update(userTable).set({ role, programId, updatedAt: new Date() }).where(eq(userTable.id, id));
  refresh();
}

/* ───────────── Match review: dismiss / merge duplicate records ───────────── */

export async function dismissMatch(form: FormData) {
  const user = await requirePermission("records:merge");
  const a = Number(form.get("aId"));
  const b = Number(form.get("bId"));
  if (!a || !b) return;
  await db.execute(sql`INSERT INTO match_dismissals (a_id, b_id, dismissed_by) VALUES (${Math.min(a, b)}, ${Math.max(a, b)}, ${user.email}) ON CONFLICT DO NOTHING`);
  refresh();
}

/** Merge `removeId` into `keepId`: move enrollments + history, fill blank fields, delete the duplicate. */
export async function mergeRecords(form: FormData) {
  const user = await requirePermission("records:merge");
  const keepId = Number(form.get("keepId"));
  const removeId = Number(form.get("removeId"));
  if (!keepId || !removeId || keepId === removeId) return;
  await db.transaction(async (tx) => {
    const [keep] = await tx.select().from(beneficiaries).where(eq(beneficiaries.id, keepId));
    const [dup] = await tx.select().from(beneficiaries).where(eq(beneficiaries.id, removeId));
    if (!keep || !dup) return;
    // Enrollments: move over unless the kept record already has that program.
    await tx.execute(sql`
      UPDATE enrollments SET beneficiary_id = ${keepId}
      WHERE beneficiary_id = ${removeId}
        AND program_id NOT IN (SELECT program_id FROM enrollments WHERE beneficiary_id = ${keepId})`);
    await tx.execute(sql`UPDATE timeline_events SET beneficiary_id = ${keepId} WHERE beneficiary_id = ${removeId}`);
    await tx
      .update(beneficiaries)
      .set({
        phone: keep.phone ?? dup.phone,
        email: keep.email ?? dup.email,
        guardianName: keep.guardianName ?? dup.guardianName,
        institution: keep.institution ?? dup.institution,
        registeredAt: keep.registeredAt < dup.registeredAt ? keep.registeredAt : dup.registeredAt,
      })
      .where(eq(beneficiaries.id, keepId));
    await tx.insert(timelineEvents).values({
      beneficiaryId: keepId, type: "note", title: "Duplicate record merged",
      detail: `${dup.uid} (${dup.firstName} ${dup.lastName}) was merged into this record`, occurredAt: new Date(), actor: user.name,
    });
    await tx.delete(beneficiaries).where(eq(beneficiaries.id, removeId));
  });
  refresh();
}
