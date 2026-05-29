---
name: earthmet-locked-decisions
description: Locked architectural/scope decisions for Earthmet ERP — do not revisit without explicit user prompt
metadata: 
  node_type: memory
  type: project
  originSessionId: 7e142a4b-e43a-44c6-979a-b95002d0107d
---

Decisions locked during planning for the Earthmet ERP build (`[[project_overview]]`). These were the user's deliberate calls — do not re-propose alternatives unless explicitly asked.

**Why:** This is a 20-week build. Re-litigating these choices mid-implementation wastes the user's time and burns trust.

**How to apply:** Treat as immutable starting assumptions. If something downstream forces a revisit, flag it and ask — don't silently change.

- **Location:** working copy at `C:\Earthmet` (drive-root, no spaces — Windows/Node/Prisma path safety). GitHub private repo = source of truth, created via `gh repo create`.
- **Stack:** pnpm monorepo. `apps/web` (Vite + React 18 + TS + Tailwind + shadcn/ui + TanStack Query + RHF + Zod + Recharts + vite-plugin-pwa). `apps/api` (Node 20 + Fastify + Prisma + Zod via fastify-type-provider-zod). `apps/worker` (BullMQ consumer). `packages/db` (Prisma schema/migrations/seeds), `packages/shared` (Zod + TS types), `packages/ui` (shadcn components).
- **Rejected:** Next.js full-stack (separate Node process needed anyway for cron/BullMQ/serial), custom JWT (Supabase Auth covers it), Express (Fastify is strictly better in 2026).
- **Infra:** Postgres on Supabase or Neon (managed, non-negotiable). Supabase Auth, JWT verified in Fastify middleware via JWKS. Upstash/Fly Redis for BullMQ. Cloudflare R2 for files. Puppeteer in worker for PDFs. Hosting: Fly.io for api/worker, Vercel or Fly for web.
- **Multi-plant ready:** every transactional table carries `plant_id` from day one. `plants` master table exists. Only one plant in use today but expansion-safe.
- **GST:** forward-charge only in v1. All current pyrolysis vendors are GST-registered regular dealers. `rm_vendors.registration_status` column exists for future, but RCM journal logic is omitted.
- **Invoice series:** single gap-free per FY. `invoices.series_code` column exists, defaults `'STD'`. Splitting later is additive.
- **Approval thresholds:** placeholder rupee values during dev (PR ₹10k, store PO ₹50k, RM PO ₹5L, expense ₹25k). Owner seeds real values via Admin UI before go-live. No schema change to update.
- **Approval engine:** one `approval_rules` table covers threshold + role + manager-routed across all modules. Service at `apps/api/src/modules/shared/approval-engine/`.
- **Production atomic record:** `production_ticks`, one row per crane-magnet weighing (~every 10 min). Never UPDATE the `weight_kg`; void + insert correction. Server-side dedupe on `(machine_run_id, tick_at, weight_kg)` within 30s tolerance to handle offline-replay duplicates.
- **Out of v1:** full Tally-grade GL, live GSTN e-way bill API, biometric attendance push API (CSV import is in), RCM scaffolding.
