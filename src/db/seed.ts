import { sql } from "drizzle-orm";
import { db } from "./index";
import { beneficiaries, enrollments, pathways, programs, timelineEvents, user } from "./schema";

/* Deterministic PRNG so every fresh install sees the same demo data. */
function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(20261209);
const pick = <T,>(a: readonly T[]) => a[Math.floor(rand() * a.length)];
const between = (lo: number, hi: number) => lo + Math.floor(rand() * (hi - lo + 1));
const DAY = 86_400_000;

const MALE = ["Aarav", "Rohit", "Sai Kiran", "Vamshi", "Rahul", "Arjun", "Mahesh", "Naveen", "Praveen", "Srikanth", "Karthik", "Vinay", "Harish", "Ravi Teja", "Abhishek", "Imran", "Manoj", "Suresh", "Ajay", "Nikhil", "Pavan", "Yusuf", "Charan", "Tarun"];
const FEMALE = ["Ananya", "Priya", "Divya", "Lakshmi", "Sravani", "Keerthi", "Swathi", "Bhavana", "Meghana", "Sneha", "Pooja", "Harika", "Ayesha", "Fathima", "Ramya", "Sowmya", "Deepika", "Navya", "Sahithi", "Mounika", "Kavya", "Tejaswini", "Anjali", "Shirisha"];
const LAST = ["Reddy", "Rao", "Kumar", "Goud", "Naidu", "Sharma", "Yadav", "Chary", "Patel", "Khan", "Varma", "Shaik", "Mudiraj", "Nayak", "Babu", "Devi", "Singh", "Gupta", "Bhukya", "Banoth"];
const PLACES: [string, string][] = [
  ["Hyderabad", "Telangana"], ["Hyderabad", "Telangana"], ["Rangareddy", "Telangana"], ["Medchal-Malkajgiri", "Telangana"],
  ["Sangareddy", "Telangana"], ["Warangal", "Telangana"], ["Karimnagar", "Telangana"], ["Nalgonda", "Telangana"],
  ["Visakhapatnam", "Andhra Pradesh"], ["Guntur", "Andhra Pradesh"], ["Vijayawada (NTR)", "Andhra Pradesh"], ["Pune", "Maharashtra"],
];
const SCHOOLS = ["ZPHS Kukatpally", "Govt High School Uppal", "ZPHS Shamshabad", "Govt Girls HS Secunderabad", "ZPHS Ghatkesar", "Govt High School Hanamkonda", "ZPHS Patancheru", "MPUPS Medchal"];
const ROLES = ["Customer Support Associate", "Retail Sales Associate", "Data Entry Operator", "Junior Web Developer", "Field Sales Executive", "Front Office Executive", "QA Tester (Trainee)", "Logistics Coordinator", "Accounts Assistant", "IT Helpdesk Associate"];
const SECTORS = ["a BPO", "a retail chain", "an IT services firm", "a logistics company", "a healthcare provider", "a fintech startup", "an e-commerce company", "a hospitality group"];

const PROGRAMS = [
  { code: "SAP", name: "School Adoption Program", category: "School Adoption", stage: 1, minAge: 10, maxAge: 17, durationWeeks: 96, capacity: 600,
    description: "Holistic support in adopted government schools: remedial learning, digital literacy, life skills, career guidance and infrastructure upgrades." },
  { code: "SDP", name: "Skill Development Program", category: "Skill Development", stage: 2, minAge: 18, maxAge: 29, durationWeeks: 14, capacity: 400,
    description: "Industry-aligned skilling in IT/ITeS, retail, BFSI and hospitality with communication and workplace readiness." },
  { code: "IHP", name: "Impact Hiring", category: "Impact Hiring", stage: 3, minAge: 18, maxAge: 35, durationWeeks: 12, capacity: 300,
    description: "Placement drives and employer partnerships with post-placement mentoring for 90 days." },
] as const;

const PATHWAYS: { from: string; to: string; minAge?: number; gender?: string; note: string }[] = [
  { from: "SAP", to: "SDP", minAge: 18, note: "School Adoption alumni become eligible for skilling at 18" },
  { from: "SDP", to: "IHP", minAge: 18, note: "Skilled youth become placement-ready" },
];

const DURATION_DAYS: Record<string, number> = { SAP: 700, SDP: 100, IHP: 85 };

type Step = { code: string; status: "completed" | "in_progress" | "dropped" | "enrolled" };

function persona(age: number): Step[] {
  const r = rand();
  // School-age: in the School Adoption Program
  if (age <= 15) return [{ code: "SAP", status: r < 0.06 ? "dropped" : r < 0.2 ? "enrolled" : "in_progress" }];
  // 16–17: finishing school → "becoming eligible soon" for skilling
  if (age <= 17) return [{ code: "SAP", status: r < 0.55 ? "completed" : r < 0.62 ? "dropped" : "in_progress" }];
  // 18–20: SAP alumni, some already skilling
  if (age <= 20) {
    const s: Step[] = [{ code: "SAP", status: "completed" }];
    if (r < 0.4) return s; // → eligible for Skill Development
    const sd = rand();
    s.push({ code: "SDP", status: sd < 0.12 ? "dropped" : sd < 0.55 ? "in_progress" : "completed" });
    if (s[1].status === "completed" && rand() < 0.5) s.push({ code: "IHP", status: rand() < 0.6 ? "in_progress" : "completed" });
    return s;
  }
  // 21+: skilling (some came through SAP) and placement
  const s: Step[] = [];
  if (r < 0.5) s.push({ code: "SAP", status: "completed" });
  const sd = rand();
  if (sd < 0.12) { s.push({ code: "SDP", status: "dropped" }); return s; }
  if (sd < 0.3) { s.push({ code: "SDP", status: "in_progress" }); return s; }
  s.push({ code: "SDP", status: "completed" });
  if (rand() < 0.78) s.push({ code: "IHP", status: rand() < 0.68 ? "completed" : rand() < 0.8 ? "in_progress" : "dropped" });
  // else → eligible for Impact Hiring
  return s;
}

function iso(d: Date) {
  return d.toISOString().slice(0, 10);
}

export async function seedIfEmpty() {
  const [{ n }] = (await db.execute(sql`select count(*)::int as n from programs`)).rows as { n: number }[];
  if (n > 0) return;

  console.log("[nirmaan-one] Seeding demo data…");
  const now = Date.now();

  const progRows = await db.insert(programs).values(PROGRAMS.map((p) => ({ ...p }))).returning();
  const byCode = Object.fromEntries(progRows.map((p) => [p.code, p]));
  await db.insert(pathways).values(
    PATHWAYS.map((p) => ({
      fromProgramId: byCode[p.from].id,
      toProgramId: byCode[p.to].id,
      minAge: p.minAge ?? null,
      gender: p.gender ?? null,
      note: p.note,
    })),
  );

  const TOTAL = 180;
  for (let i = 0; i < TOTAL; i++) {
    const gender = rand() < 0.53 ? "female" : "male";
    const ageBucket = rand();
    const age = ageBucket < 0.3 ? between(11, 15) : ageBucket < 0.48 ? between(16, 17) : ageBucket < 0.68 ? between(18, 20) : between(21, 27);
    const dob = new Date(now - (age * 365.25 + between(10, 350)) * DAY);
    const steps = persona(age);

    // Work backwards from today to lay out non-overlapping program dates.
    type Placed = Step & { start: Date; end: Date | null };
    const placed: Placed[] = [];
    let cursor = now - between(10, 420) * DAY;
    for (let k = steps.length - 1; k >= 0; k--) {
      const st = steps[k];
      const dur = DURATION_DAYS[st.code];
      let start: number, end: number | null;
      if (st.status === "in_progress" || st.status === "enrolled") {
        const elapsed = st.status === "enrolled" ? between(3, 25) : Math.floor(dur * (0.15 + rand() * 0.75));
        start = now - elapsed * DAY;
        end = null;
      } else {
        end = cursor;
        const len = st.status === "dropped" ? Math.floor(dur * (0.2 + rand() * 0.4)) : dur + between(-10, 15);
        start = end - len * DAY;
      }
      placed.unshift({ ...st, start: new Date(start), end: end ? new Date(end) : null });
      cursor = start - between(20, 140) * DAY;
    }

    const firstName = pick(gender === "female" ? FEMALE : MALE);
    const lastName = pick(LAST);
    const [district, state] = pick(PLACES);
    const education =
      age <= 17 ? `Class ${Math.min(10, Math.max(6, age - 5))}` : age <= 19 ? pick(["Class 12", "Intermediate", "ITI"]) : pick(["Intermediate", "Diploma", "B.Com", "B.Sc", "B.A", "B.Tech"]);
    const registeredAt = placed[0].start;

    const [b] = await db
      .insert(beneficiaries)
      .values({
        uid: `TMP-${i}`,
        firstName,
        lastName,
        gender,
        dateOfBirth: iso(dob),
        phone: `9${between(100000000, 999999999)}`,
        email: age >= 18 && rand() < 0.6 ? `${firstName.toLowerCase().replace(/\s/g, "")}.${lastName.toLowerCase()}${between(1, 99)}@example.org` : null,
        guardianName: age < 18 ? `${pick(MALE)} ${lastName}` : null,
        educationLevel: education,
        institution: age <= 17 || placed[0].code === "SAP" ? pick(SCHOOLS) : null,
        district,
        state,
        status: "active",
        registeredAt,
        createdBy: "seed",
      })
      .returning();
    const uid = `NO-${registeredAt.getFullYear()}-${String(b.id).padStart(5, "0")}`;
    await db.update(beneficiaries).set({ uid }).where(sql`id = ${b.id}`);

    const events: (typeof timelineEvents.$inferInsert)[] = [
      { beneficiaryId: b.id, type: "registered", title: "Registered with Nirmaan", detail: `Nirmaan ID ${uid} issued`, occurredAt: registeredAt, actor: "system" },
    ];

    for (const p of placed) {
      const prog = byCode[p.code];
      const progress =
        p.status === "completed" ? 100 : p.status === "enrolled" ? between(0, 8) : p.status === "dropped" ? between(15, 55) : Math.min(95, Math.round(((now - p.start.getTime()) / (DURATION_DAYS[p.code] * DAY)) * 100));
      let outcome: string | null = null;
      if (p.status === "completed" && p.code === "IHP") outcome = `Placed as ${pick(ROLES)} at ${pick(SECTORS)} — ₹${between(13, 26) * 1000}/month`;
      if (p.status === "completed" && p.code === "SDP") outcome = pick(["Certified — IT/ITeS", "Certified — Retail", "Certified — BFSI", "Certified — Hospitality"]);
      if (p.status === "completed" && p.code === "SAP") outcome = "Completed Class 10";
      if (p.status === "dropped") outcome = pick(["Relocated with family", "Took up full-time work", "Health reasons", "Lost contact"]);

      await db.insert(enrollments).values({
        beneficiaryId: b.id,
        programId: prog.id,
        status: p.status,
        progress,
        cohort: `${prog.code}-${p.start.getFullYear()}-${p.start.getMonth() < 6 ? "A" : "B"}`,
        outcome,
        enrolledAt: p.start,
        completedAt: p.status === "completed" ? p.end : null,
      });
      events.push({ beneficiaryId: b.id, programId: prog.id, type: "enrolled", title: `Enrolled in ${prog.name}`, occurredAt: p.start, actor: "seed" });
      if (p.status === "completed" && p.end)
        events.push({ beneficiaryId: b.id, programId: prog.id, type: "completed", title: `Completed ${prog.name}`, detail: outcome, occurredAt: p.end, actor: "seed" });
      if (p.status === "dropped" && p.end)
        events.push({ beneficiaryId: b.id, programId: prog.id, type: "dropped", title: `Exited ${prog.name} early`, detail: outcome, occurredAt: p.end, actor: "seed" });
      if (p.status === "in_progress")
        events.push({ beneficiaryId: b.id, programId: prog.id, type: "progress", title: `Progress updated to ${progress}%`, occurredAt: new Date(now - between(1, 20) * DAY), actor: "seed" });
    }
    await db.insert(timelineEvents).values(events);
  }

  console.log(`[nirmaan-one] Seeded ${TOTAL} beneficiaries across ${PROGRAMS.length} programs.`);
}

/** One demo login per role. Created if missing, so existing databases get them too. */
const DEMO_USERS = [
  { name: "Priya Sharma", email: "admin@nirmaan.org", role: "admin", program: null },
  { name: "Karthik Rao", email: "manager@nirmaan.org", role: "program_manager", program: "SDP" },
  { name: "Ananya Reddy", email: "field@nirmaan.org", role: "field_officer", program: null },
  { name: "Aarav Kumar", email: "viewer@nirmaan.org", role: "viewer", program: null },
] as const;
export const DEMO_PASSWORD = "Nirmaan@123";

export async function seedDemoUsers() {
  const { auth } = await import("@/lib/auth");
  const existing = new Set((await db.select({ email: user.email }).from(user)).map((u) => u.email));
  for (const u of DEMO_USERS) {
    if (!existing.has(u.email)) {
      try {
        await auth.api.signUpEmail({ body: { name: u.name, email: u.email, password: DEMO_PASSWORD } });
      } catch (e) {
        console.warn(`[nirmaan-one] demo user ${u.email} not created:`, (e as Error).message);
        continue;
      }
      const [prog] = u.program ? await db.select({ id: programs.id }).from(programs).where(sql`code = ${u.program}`) : [];
      await db.update(user).set({ role: u.role, programId: prog?.id ?? null }).where(sql`email = ${u.email}`);
    }
  }
  await db.update(user).set({ name: "Priya Sharma" }).where(sql`email = 'admin@nirmaan.org' AND name = 'Nirmaan Admin'`);
  await db.update(user).set({ name: "Karthik Rao" }).where(sql`email = 'manager@nirmaan.org' AND name = 'Skilling Program Manager'`);
  await db.update(user).set({ name: "Ananya Reddy" }).where(sql`email = 'field@nirmaan.org' AND name = 'Field Officer'`);
  await db.update(user).set({ name: "Aarav Kumar" }).where(sql`email = 'viewer@nirmaan.org' AND name = 'Leadership Viewer'`);
}

/** Link a realistic demo beneficiary to viewer@nirmaan.org so Student/Viewer logins see their own journey. */
export async function seedDemoViewerBeneficiary() {
  const existing = (await db.execute(sql`SELECT id FROM beneficiaries WHERE lower(email) = 'viewer@nirmaan.org' LIMIT 1`)).rows;
  if (existing.length > 0) return;
  const sap = (await db.select().from(programs).where(sql`code = 'SAP'`)).at(0);
  if (!sap) return;
  const now = Date.now();
  const enrolledAt = new Date(now - 720 * DAY);
  const completedAt = new Date(now - 20 * DAY);
  const dob = "2006-05-14";
  const [b] = await db
    .insert(beneficiaries)
    .values({
      uid: `TMP-VIEWER-${now}`,
      firstName: "Aarav",
      lastName: "Kumar",
      gender: "male",
      dateOfBirth: dob,
      phone: "9876501234",
      email: "viewer@nirmaan.org",
      guardianName: "Srinivas Kumar",
      educationLevel: "Class 12 / Inter",
      institution: "ZPHS Kukatpally",
      district: "Medchal-Malkajgiri",
      state: "Telangana",
      status: "active",
      registeredAt: enrolledAt,
      createdBy: "seed",
    })
    .returning();
  const uid = `NO-${enrolledAt.getFullYear()}-${String(b.id).padStart(5, "0")}`;
  await db.update(beneficiaries).set({ uid }).where(sql`id = ${b.id}`);
  await db.insert(enrollments).values({
    beneficiaryId: b.id,
    programId: sap.id,
    status: "completed",
    progress: 100,
    cohort: `SAP-${enrolledAt.getFullYear()}-A`,
    outcome: "Completed Class 10 & career readiness",
    enrolledAt,
    completedAt,
  });
  await db.insert(timelineEvents).values([
    { beneficiaryId: b.id, type: "registered", title: "Registered with Nirmaan", detail: `Nirmaan ID ${uid} issued`, occurredAt: enrolledAt, actor: "seed" },
    { beneficiaryId: b.id, programId: sap.id, type: "enrolled", title: `Enrolled in ${sap.name}`, occurredAt: enrolledAt, actor: "seed" },
    { beneficiaryId: b.id, programId: sap.id, type: "completed", title: `Completed ${sap.name}`, detail: "Completed Class 10 & career readiness", occurredAt: completedAt, actor: "seed" },
  ]);
}

/** A few realistic duplicate registrations so Match Review has something to show (demo only, runs once). */
export async function seedDemoDuplicates() {
  const done = (await db.execute(sql`SELECT 1 FROM app_meta WHERE key = 'demo_duplicates'`)).rows.length > 0;
  if (done) return;
  await db.execute(sql`INSERT INTO app_meta (key, value) VALUES ('demo_duplicates', 'done') ON CONFLICT DO NOTHING`);
  const originals = await db.select().from(beneficiaries).where(sql`id IN (12, 47, 88)`).orderBy(beneficiaries.id);
  if (originals.length < 3) return;
  const now = Date.now();
  const variants = [
    // same mobile, name typed differently
    { ...originals[0], firstName: originals[0].firstName.replace(/\s/g, ""), district: originals[0].district },
    // exact same name + DOB, different phone (re-registered at another centre)
    { ...originals[1], phone: `9${between(100000000, 999999999)}` },
    // spelling variant, same DOB/district/surname
    { ...originals[2], firstName: originals[2].firstName.length > 4 ? originals[2].firstName.slice(0, -1) : originals[2].firstName + "a", phone: null },
  ];
  for (const [i, v] of variants.entries()) {
    const at = new Date(now - (i + 1) * 3 * DAY);
    const [b] = await db
      .insert(beneficiaries)
      .values({
        uid: `TMP-DUP-${i}`, firstName: v.firstName, lastName: v.lastName, gender: v.gender, dateOfBirth: v.dateOfBirth,
        phone: v.phone, email: null, guardianName: v.guardianName, educationLevel: v.educationLevel, institution: v.institution,
        district: v.district, state: v.state, status: "active", registeredAt: at, createdBy: "seed",
      })
      .returning();
    const uid = `NO-${at.getFullYear()}-${String(b.id).padStart(5, "0")}`;
    await db.update(beneficiaries).set({ uid }).where(sql`id = ${b.id}`);
    await db.insert(timelineEvents).values({ beneficiaryId: b.id, type: "registered", title: "Registered with Nirmaan", detail: `Nirmaan ID ${uid} issued`, occurredAt: at, actor: "system" });
  }
}
