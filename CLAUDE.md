# Earthmet Resources ERP — project context for Claude Code

> This file is auto-loaded by Claude Code when working in this directory. It gives any session — on any machine — the context to pick up cleanly.

## What this is

**Earthmet Resources** is a tire-wire processing unit in India. They buy tire wire (steel-wire byproduct) from batch-type tire pyrolysis plants, then shred and clean it in a continuous-flow plant centered on a hammer mill. Clean steel scrap is sold to steel-remelting units. Byproducts: carbon dust and carbon pellets.

This repo is the home of the **comprehensive cloud-hosted ERP** being built fresh to run the entire operation (procurement, production, dispatch, sales, finance, HR/payroll, maintenance, stores, security/gate, dashboards). No prior software.

## Current status (as of 2026-05-29)

**Not yet scaffolded.** We're in the **module-by-module spec deep-dive phase** that must complete before any code is written.

**Spec progress: 3 of 13 modules complete.**
- ✅ §5 Production (logging only)
- ✅ §6 Control Room (sensor S3 ingest, OEE, future SCADA)
- ✅ §11 Maintenance
- ⏳ Pending: admin, tasks, stores, procurement, fg-dispatch, sales, finance, hr, security, reports

## Where to read

| File | What it is |
|---|---|
| `docs/plan.md` | Architecture plan (stack, repo layout, infra, phasing, cross-module flows). Read first to understand the system. |
| `docs/module-specs.md` | Per-module detailed specs — the build-time source of truth. Status table at the top tells you what's done. |
| `docs/decisions.md` | Locked architectural/scope decisions. **Do not revisit without explicit user prompt.** |
| `docs/progress.md` | Live spec-progress tracker + cross-module debts to remember. Check this on resume. |

## Locked decisions (the short list — full list in docs/decisions.md)

- **Stack:** pnpm monorepo. `apps/web` (Vite + React 18 + TS + Tailwind + shadcn/ui + TanStack Query + RHF + Zod). `apps/api` (Node 20 + Fastify + Prisma + Zod). `apps/worker` (BullMQ consumer + Control Room S3 poller). `packages/db` (Prisma schema), `packages/shared` (Zod + TS types), `packages/ui`.
- **Rejected:** Next.js, custom JWT, Express. Use the stack above.
- **DB:** PostgreSQL on Supabase or Neon + **TimescaleDB extension** (required for Control Room sensor hypertables).
- **Auth:** Supabase Auth (JWT verified in Fastify via JWKS); roles + permissions in our own tables.
- **Multi-plant ready** (`plant_id` on every transactional table) even though only one plant today.
- **GST forward-charge only** in v1 (no RCM). Single invoice series per FY.
- **Approval engine** is one rules table covering threshold + role + manager-routed across modules.
- **Production atomic record** is `production_ticks` — **edit-in-place with silent audit fields** (overrides earlier "never UPDATE" decision).
- **All material-handling equipment is electric** — no fuel logs.

## Operational reality the design encodes

- Three parallel processing units (U1, U2, U3) + a separate carbon pelletizing circuit (CC)
- Three 8-hour shifts: A 06:00 / B 14:00 / C 22:00
- Five storage locations (master shed + 3 unit yards + carbon input), connected by weighbridge-measured internal transfers
- Lot identity preserved only at the master shed; lost on entry to unit yards
- Tick recording is paper → desktop, supervisor enters batches every ~2 hours; dashboards show "as of HH:MM"
- Single grade for outputs in v1 (no A/B/C distinction)
- Sensor data lands as JSON in S3 every minute, partitioned `s3://bucket/<YYYY>/<MM>/<DD>/<machine-id>/<HH-MM>.json`; ERP polls every 15 min
- Storekeeper-issued spare parts model (separation of duties from mechanics)

## Roles introduced so far (12)

To be consolidated in the Admin module spec:
`OWNER`, `PLANT_MANAGER`, `SUPERVISOR` (per-unit), `CONTROL_ROOM_OPERATOR`, `MAINTENANCE_LEAD`, `MAINTENANCE_MECHANIC`, `STOREKEEPER`, `WEIGHBRIDGE_OPERATOR`, `PURCHASER`, `ACCOUNTANT/SALES/HR`, `SECURITY_OFFICER`, `EMPLOYEE`.

## How to resume the spec work

Say *"continue Earthmet spec"* or *"next module"*. The session should:
1. Read `docs/progress.md` for the latest status
2. Read `docs/module-specs.md` for what's specced
3. Ask which module to do next (recommend `admin` or `stores`)
4. Run the same five-bucket Q&A pattern (data / workflows / permissions / approvals / reports)

## How to resume the build (once specs are done)

The Phase 1 tasks (from the original session's task tracker) are:
1. Verify prerequisites: Node ≥20 ✓ (24.14.0), git ✓ (2.53.0), **pnpm ✗** (install via `npm i -g pnpm`), **gh ✗** (install via `winget install --id GitHub.cli` or scoop/choco).
2. Scaffold `apps/{web,api,worker}` and `packages/{db,shared,ui}`.
3. Root tooling (TypeScript base, ESLint flat config, Prettier, EditorConfig).
4. Prisma schema covering all 13 modules (designed upfront per locked decisions).
5. Health route on API, dev shell on web, BullMQ skeleton on worker.

## Cross-machine portability note

This `CLAUDE.md` lives in the repo, so cloning the repo to any machine and running Claude Code from this directory gives the new session full context automatically. You do not need to copy `.claude/` user-level files between machines — everything important is here.

The conversation history from earlier sessions does not transfer between machines; that's expected and fine because the plan, specs, and this file capture every decision.
