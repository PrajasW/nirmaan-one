/**
 * Idempotent schema bootstrap. Runs once at server start (see instrumentation.ts)
 * against either the embedded PGlite database or a real PostgreSQL server.
 */
export const MIGRATION_SQL = /* sql */ `
CREATE TABLE IF NOT EXISTS "user" (
  id text PRIMARY KEY,
  name text NOT NULL,
  email text NOT NULL UNIQUE,
  email_verified boolean NOT NULL DEFAULT false,
  image text,
  role text NOT NULL DEFAULT 'viewer',
  created_at timestamp NOT NULL DEFAULT now(),
  updated_at timestamp NOT NULL DEFAULT now()
);

-- Role hierarchy upgrade (idempotent)
ALTER TABLE "user" ADD COLUMN IF NOT EXISTS program_id integer;
ALTER TABLE "user" ALTER COLUMN role SET DEFAULT 'viewer';
UPDATE "user" SET role = 'admin' WHERE email = 'admin@nirmaan.org' AND role = 'staff';
UPDATE "user" SET role = 'field_officer' WHERE role = 'staff';

CREATE TABLE IF NOT EXISTS session (
  id text PRIMARY KEY,
  expires_at timestamp NOT NULL,
  token text NOT NULL UNIQUE,
  created_at timestamp NOT NULL DEFAULT now(),
  updated_at timestamp NOT NULL DEFAULT now(),
  ip_address text,
  user_agent text,
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS account (
  id text PRIMARY KEY,
  account_id text NOT NULL,
  provider_id text NOT NULL,
  user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  access_token text,
  refresh_token text,
  id_token text,
  access_token_expires_at timestamp,
  refresh_token_expires_at timestamp,
  scope text,
  password text,
  created_at timestamp NOT NULL DEFAULT now(),
  updated_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS verification (
  id text PRIMARY KEY,
  identifier text NOT NULL,
  value text NOT NULL,
  expires_at timestamp NOT NULL,
  created_at timestamp DEFAULT now(),
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS programs (
  id serial PRIMARY KEY,
  code text NOT NULL UNIQUE,
  name text NOT NULL,
  category text NOT NULL,
  description text NOT NULL DEFAULT '',
  stage integer NOT NULL DEFAULT 1,
  min_age integer,
  max_age integer,
  duration_weeks integer,
  capacity integer,
  status text NOT NULL DEFAULT 'active',
  created_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pathways (
  id serial PRIMARY KEY,
  from_program_id integer NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  to_program_id integer NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  min_age integer,
  gender text,
  note text
);
CREATE UNIQUE INDEX IF NOT EXISTS pathways_from_to ON pathways(from_program_id, to_program_id);

CREATE TABLE IF NOT EXISTS beneficiaries (
  id serial PRIMARY KEY,
  uid text NOT NULL UNIQUE,
  first_name text NOT NULL,
  last_name text NOT NULL,
  gender text NOT NULL,
  date_of_birth date NOT NULL,
  phone text,
  email text,
  guardian_name text,
  education_level text NOT NULL,
  institution text,
  district text NOT NULL,
  state text NOT NULL,
  status text NOT NULL DEFAULT 'active',
  registered_at timestamp NOT NULL DEFAULT now(),
  created_by text
);
CREATE INDEX IF NOT EXISTS beneficiaries_phone ON beneficiaries(phone);
CREATE INDEX IF NOT EXISTS beneficiaries_name ON beneficiaries(lower(first_name), lower(last_name));

CREATE TABLE IF NOT EXISTS enrollments (
  id serial PRIMARY KEY,
  beneficiary_id integer NOT NULL REFERENCES beneficiaries(id) ON DELETE CASCADE,
  program_id integer NOT NULL REFERENCES programs(id) ON DELETE CASCADE,
  status text NOT NULL DEFAULT 'enrolled',
  progress integer NOT NULL DEFAULT 0,
  cohort text,
  outcome text,
  enrolled_at timestamp NOT NULL DEFAULT now(),
  completed_at timestamp
);
CREATE UNIQUE INDEX IF NOT EXISTS enrollments_ben_prog ON enrollments(beneficiary_id, program_id);
CREATE INDEX IF NOT EXISTS enrollments_program ON enrollments(program_id);

CREATE TABLE IF NOT EXISTS timeline_events (
  id serial PRIMARY KEY,
  beneficiary_id integer NOT NULL REFERENCES beneficiaries(id) ON DELETE CASCADE,
  program_id integer REFERENCES programs(id) ON DELETE SET NULL,
  type text NOT NULL,
  title text NOT NULL,
  detail text,
  occurred_at timestamp NOT NULL DEFAULT now(),
  actor text
);
CREATE INDEX IF NOT EXISTS timeline_ben ON timeline_events(beneficiary_id, occurred_at);
CREATE INDEX IF NOT EXISTS timeline_occurred ON timeline_events(occurred_at DESC);
CREATE INDEX IF NOT EXISTS enrollments_ben ON enrollments(beneficiary_id, enrolled_at);
CREATE INDEX IF NOT EXISTS enrollments_status ON enrollments(status);
CREATE INDEX IF NOT EXISTS beneficiaries_registered ON beneficiaries(registered_at DESC);

-- Match review: pairs a reviewer confirmed are different people
CREATE TABLE IF NOT EXISTS match_dismissals (
  a_id integer NOT NULL REFERENCES beneficiaries(id) ON DELETE CASCADE,
  b_id integer NOT NULL REFERENCES beneficiaries(id) ON DELETE CASCADE,
  dismissed_by text,
  dismissed_at timestamp NOT NULL DEFAULT now(),
  PRIMARY KEY (a_id, b_id)
);

CREATE TABLE IF NOT EXISTS app_meta (key text PRIMARY KEY, value text);
`;
