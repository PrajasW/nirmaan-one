import {
  boolean,
  date,
  integer,
  pgTable,
  serial,
  text,
  timestamp,
  uniqueIndex,
} from "drizzle-orm/pg-core";

/* ───────────────────────── Better Auth tables ───────────────────────── */

export const user = pgTable("user", {
  id: text("id").primaryKey(),
  name: text("name").notNull(),
  email: text("email").notNull().unique(),
  emailVerified: boolean("email_verified").notNull().default(false),
  image: text("image"),
  role: text("role").notNull().default("viewer"),
  /** For program managers: the single program they manage (null = all). */
  programId: integer("program_id"),
  createdAt: timestamp("created_at").notNull().defaultNow(),
  updatedAt: timestamp("updated_at").notNull().defaultNow(),
});

export const session = pgTable("session", {
  id: text("id").primaryKey(),
  expiresAt: timestamp("expires_at").notNull(),
  token: text("token").notNull().unique(),
  createdAt: timestamp("created_at").notNull().defaultNow(),
  updatedAt: timestamp("updated_at").notNull().defaultNow(),
  ipAddress: text("ip_address"),
  userAgent: text("user_agent"),
  userId: text("user_id")
    .notNull()
    .references(() => user.id, { onDelete: "cascade" }),
});

export const account = pgTable("account", {
  id: text("id").primaryKey(),
  accountId: text("account_id").notNull(),
  providerId: text("provider_id").notNull(),
  userId: text("user_id")
    .notNull()
    .references(() => user.id, { onDelete: "cascade" }),
  accessToken: text("access_token"),
  refreshToken: text("refresh_token"),
  idToken: text("id_token"),
  accessTokenExpiresAt: timestamp("access_token_expires_at"),
  refreshTokenExpiresAt: timestamp("refresh_token_expires_at"),
  scope: text("scope"),
  password: text("password"),
  createdAt: timestamp("created_at").notNull().defaultNow(),
  updatedAt: timestamp("updated_at").notNull().defaultNow(),
});

export const verification = pgTable("verification", {
  id: text("id").primaryKey(),
  identifier: text("identifier").notNull(),
  value: text("value").notNull(),
  expiresAt: timestamp("expires_at").notNull(),
  createdAt: timestamp("created_at").defaultNow(),
  updatedAt: timestamp("updated_at").defaultNow(),
});

/* ───────────────────────── Nirmaan One domain ───────────────────────── */

/** An intervention run by Nirmaan (School Adoption, Skilling, Impact Hiring…). */
export const programs = pgTable("programs", {
  id: serial("id").primaryKey(),
  code: text("code").notNull().unique(),
  name: text("name").notNull(),
  category: text("category").notNull(),
  description: text("description").notNull().default(""),
  /** Position on the beneficiary lifecycle (1 = earliest). */
  stage: integer("stage").notNull().default(1),
  minAge: integer("min_age"),
  maxAge: integer("max_age"),
  durationWeeks: integer("duration_weeks"),
  capacity: integer("capacity"),
  status: text("status").notNull().default("active"),
  createdAt: timestamp("created_at").notNull().defaultNow(),
});

/** A "next stage of support" rule: completing `from` can qualify you for `to`. */
export const pathways = pgTable(
  "pathways",
  {
    id: serial("id").primaryKey(),
    fromProgramId: integer("from_program_id")
      .notNull()
      .references(() => programs.id, { onDelete: "cascade" }),
    toProgramId: integer("to_program_id")
      .notNull()
      .references(() => programs.id, { onDelete: "cascade" }),
    minAge: integer("min_age"),
    /** Optional gender restriction, e.g. "female" for women-focused programs. */
    gender: text("gender"),
    note: text("note"),
  },
  (t) => [uniqueIndex("pathways_from_to").on(t.fromProgramId, t.toProgramId)],
);

/** One person, one record, one Nirmaan ID — across every program. */
export const beneficiaries = pgTable("beneficiaries", {
  id: serial("id").primaryKey(),
  uid: text("uid").notNull().unique(),
  firstName: text("first_name").notNull(),
  lastName: text("last_name").notNull(),
  gender: text("gender").notNull(),
  dateOfBirth: date("date_of_birth", { mode: "string" }).notNull(),
  phone: text("phone"),
  email: text("email"),
  guardianName: text("guardian_name"),
  educationLevel: text("education_level").notNull(),
  institution: text("institution"),
  district: text("district").notNull(),
  state: text("state").notNull(),
  status: text("status").notNull().default("active"),
  registeredAt: timestamp("registered_at").notNull().defaultNow(),
  createdBy: text("created_by"),
});

export const enrollments = pgTable(
  "enrollments",
  {
    id: serial("id").primaryKey(),
    beneficiaryId: integer("beneficiary_id")
      .notNull()
      .references(() => beneficiaries.id, { onDelete: "cascade" }),
    programId: integer("program_id")
      .notNull()
      .references(() => programs.id, { onDelete: "cascade" }),
    /** enrolled | in_progress | completed | dropped */
    status: text("status").notNull().default("enrolled"),
    progress: integer("progress").notNull().default(0),
    cohort: text("cohort"),
    outcome: text("outcome"),
    enrolledAt: timestamp("enrolled_at").notNull().defaultNow(),
    completedAt: timestamp("completed_at"),
  },
  (t) => [uniqueIndex("enrollments_ben_prog").on(t.beneficiaryId, t.programId)],
);

/** Lifecycle timeline — every meaningful thing that happens to a beneficiary. */
export const timelineEvents = pgTable("timeline_events", {
  id: serial("id").primaryKey(),
  beneficiaryId: integer("beneficiary_id")
    .notNull()
    .references(() => beneficiaries.id, { onDelete: "cascade" }),
  programId: integer("program_id").references(() => programs.id, {
    onDelete: "set null",
  }),
  /** registered | enrolled | progress | completed | dropped | note */
  type: text("type").notNull(),
  title: text("title").notNull(),
  detail: text("detail"),
  occurredAt: timestamp("occurred_at").notNull().defaultNow(),
  actor: text("actor"),
});

export type Program = typeof programs.$inferSelect;
export type Beneficiary = typeof beneficiaries.$inferSelect;
export type Enrollment = typeof enrollments.$inferSelect;
export type TimelineEvent = typeof timelineEvents.$inferSelect;
export type Pathway = typeof pathways.$inferSelect;
