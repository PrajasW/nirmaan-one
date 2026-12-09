# Nirmaan One

**Lifecycle beneficiary tracking system for the Nirmaan Organization.**

Nirmaan runs three interventions: **School Adoption → Skill Development → Impact Hiring**. Until now each program tracked its beneficiaries on its own. Nirmaan One gives every person **one record and one Nirmaan ID** that follows them across every program. It also automatically flags who is ready for the **next stage of support**.

## Modules

| # | Module | What it does |
|---|--------|--------------|
| 1 | **Dashboard** | KPIs, enrollments by program, current lifecycle stage, monthly trend, next-stage opportunities, recent activity |
| 2 | **Beneficiary Registration** | Validated form. Issues a unique Nirmaan ID (`NO-2026-00042`). **Duplicate detection** checks phone number and name + date of birth to prevent fragmented records |
| 3 | **Beneficiary Profile** | Visual lifecycle journey (SAP → SDP → IHP), editable enrollments (status, progress, outcome), full timeline, field notes |
| 4 | **Program Management** | Create and archive programs, set lifecycle stage, age band and capacity. Program roster with status filters. Configure **pathways** (program A leads to program B) |
| 5 | **Eligibility Tracking** | A rules engine finds everyone who completed a feeder program, meets the age and gender rules, and is not yet enrolled. **Bulk-enroll** them in one click. Also lists who becomes eligible soon (birthday-based) |
| 6 | **Reports & Analytics** | Program performance table (completion rate, average days, female share), program-to-program transition rates, placements and salary, completions per year, gender split, CSV exports |

## District map

The **District Map** page (`/map`) shows where Nirmaan works. Telangana districts are shaded by a chosen metric: beneficiaries, active enrollments, placements, people awaiting the next stage, or completion rate. Each district has a marker with its own numbers.

- **Boundaries:** the 10 Telangana districts as drawn in 2016 (`src/data/telangana_districts.json`), simplified from [gggodhwani/telangana_boundaries](https://github.com/gggodhwani/telangana_boundaries) under the MIT licence (`src/data/telangana_districts.LICENSE`).
- **Newer districts:** Nirmaan uses the current district names, so Medchal-Malkajgiri is shaded inside the 2016 Rangareddy outline and Sangareddy inside Medak. Their counts are added together, and rates are combined from the underlying totals rather than averaged. Each district keeps its own marker with its exact numbers.
- **Spelling variants:** free-text district names typed at registration are matched to the master list using known variants (`src/lib/districts.ts`). Districts outside Telangana are listed beside the map instead of on it.
- **Interaction:** hover for details, click a district to focus it, or open the table view.
- **Privacy:** for Viewers, counts below 5 are shown as "<5".
- **Offline:** no map tiles or external services are used, so it works offline.

## Roles and access

| Role | Can do |
|---|---|
| **Administrator** | Everything, including creating programs and managing users and roles (**Users & Roles** page) |
| **Program Manager** | Manage programs, pathways and enrollments. Can be **scoped to one program** (e.g. SDP only) |
| **Field Officer** | Register beneficiaries, enroll them, update progress, add field notes |
| **Viewer** | Read-only dashboards and reports. Phone, email, date of birth and guardian are hidden |

Rules are enforced on the server in every action and API route (`src/lib/rbac.ts`), not just hidden in the UI.

- New sign-ups start as **Viewers**.
- The first account created is an Administrator, and so is any email listed in `ADMIN_EMAILS`.
- Demo logins all use the password `Nirmaan@123`:

| Email | Role |
|---|---|
| `admin@nirmaan.org` | Administrator |
| `manager@nirmaan.org` | Program Manager, scoped to SDP |
| `field@nirmaan.org` | Field Officer |
| `viewer@nirmaan.org` | Viewer |

## AI assistant (Nirmaan AI)

Click **Ask AI** in the top bar or press **Ctrl+J**. Ask in plain language, for example "Who is eligible for Impact Hiring?" or "Show me Priya's journey". The assistant answers from live data and links to the matching profile pages.

- It runs on **Google Gemini** (`gemini-3.5-flash-lite` by default, Google's fastest current model, at the lowest thinking level) through the official `@google/genai` SDK. Responses stream into the panel.
- It uses six **read-only** function-calling tools: search beneficiaries, profile, programs, eligibility, dashboard and reports (`src/lib/ai/tools.ts`). They apply the signed-in user's role, so Viewers never receive contact details.
- **Setup:** put `GEMINI_API_KEY=...` in `.env.local` and restart. To use a different model, set `GEMINI_MODEL`.
- The key is only read on the server. It is never sent to the browser, and it is removed from error logs.

## Speed

- **Query cache:** dashboard, report, eligibility and list queries are kept in memory and cleared on every write (`src/lib/cache.ts`).
- **Session cache:** sessions are read from a signed cookie cache instead of the database on each request.
- **Instant feedback:** pages show a loading skeleton immediately, and buttons show a spinner while saving.
- **Ctrl+K quick find:** instant beneficiary search with keyboard navigation.
- **Precomputed data:** shared views (dashboard, referrals, reports, match review) are calculated at startup and recalculated immediately after every change.
- **Slow-query warnings:** any query slower than `SLOW_QUERY_MS` (default 150 ms) is logged to the console.

### Dev mode vs. production mode

`npm run dev` compiles each page the **first time you open it**. A first visit can take several seconds, which is normal for dev mode. For daily use and demos, run the production build. It compiles everything once up front:

```bash
npm run prod        # = next build && next start  →  http://localhost:3000
```

Measured on the demo data in production mode: about 0.1 s for the first dashboard load and 10–50 ms for other pages. In dev mode the first visits took 2–24 s.

## Tech stack

Next.js 15 (App Router, Server Actions) · React 19 · TypeScript · Tailwind CSS 4 · PostgreSQL via Drizzle ORM · Better Auth (email and password) · Recharts · Docker · GitHub Actions.

## Run locally

You need Node 20 or later. No database install is required.

```bash
npm install
cp .env.example .env.local   # then set BETTER_AUTH_SECRET
npm run dev
```

Open http://localhost:3000 and sign in with **admin@nirmaan.org / Nirmaan@123**.

When `DATABASE_URL` is empty, the app runs an **embedded PostgreSQL (PGlite)** stored in `./.data/pg`. On first start it creates the tables and seeds 180 demo beneficiaries with realistic multi-program journeys. Delete `.data/` to reset. Set `SEED_DEMO_DATA=false` to start empty.

## Run with Docker and real PostgreSQL

```bash
docker compose up --build
```

## Deploy to Azure

1. Create **Azure Database for PostgreSQL – Flexible Server**. Set `DATABASE_URL` to its connection string and set `DATABASE_SSL=true`.
2. Build and push the image to **Azure Container Registry** (`docker build -t <acr>.azurecr.io/nirmaan-one .`).
3. Run it on an **Azure VM** with Docker, or on Web App for Containers. Set `BETTER_AUTH_URL` to the public URL and `BETTER_AUTH_SECRET` to a long random value.
4. Optional: use **Blob Storage** for document uploads (an extension point).

The schema is created automatically and idempotently at startup (`src/db/migrate.ts`).

## Project structure

```
src/
  app/(app)/          authenticated pages: dashboard, beneficiaries, programs, eligibility, reports
  app/actions.ts      server actions (register, enroll, update progress, pathways…)
  app/api/            Better Auth handler and CSV export
  db/                 Drizzle schema, migration SQL, seed data, DB client (PGlite or pg)
  lib/data.ts         all queries, including the eligibility engine and report aggregates
  components/         UI kit, charts, sidebar
```

## How eligibility works

A **pathway** says "completing program F can qualify someone for program T". Each pathway can carry a minimum age and a gender rule. A beneficiary is eligible for T when all of the following hold:

- they completed F
- they were never enrolled in T
- they meet the pathway's age and gender rules and T's maximum age
- they have not already moved past T's lifecycle stage

Pathways can be edited per program in the UI.

## Troubleshooting

- **"Could not open the embedded database" / "PGlite failed to initialize properly"**
  1. Make sure only one `npm run dev` or `npm start` is running for this project. The embedded database can be opened by one process at a time.
  2. If none is running, run `npm run db:reset`. It recreates the database with demo data.
- **"Invalid origin" on sign-in.** In production, set `BETTER_AUTH_URL` to the public URL, or add extra domains to `TRUSTED_ORIGINS`.
- **OneDrive or Dropbox folders.** Sync clients can lock database files while syncing. If you see repeated database errors, point `PGLITE_DIR` to a folder outside the synced directory (e.g. `PGLITE_DIR=C:/nirmaan-data`).
