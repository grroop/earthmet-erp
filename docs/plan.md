# Earthmet Resources ERP — Implementation Plan

## Context

Earthmet Resources is a tire-wire processing unit in India. It buys tire wire (steel-wire byproduct) from batch-type tire pyrolysis plants, then shreds and cleans the wire in a continuous-flow plant centered on a hammer mill. Clean steel scrap is sold to steel-remelting units (induction furnaces / EAF). Byproducts — carbon dust and carbon pellets — are also saleable.

The owner has no software today. The goal is a multi-user cloud-hosted ERP that runs the full operation: procurement, production, dispatch, sales, finance, HR/payroll, maintenance, stores, security/gate, and dashboards. Schema is designed once for everything; build-out is phased so usable value lands early.

Out of scope for v1: full Tally-grade general ledger, live GSTN e-way bill API integration, biometric attendance push API (CSV import is in v1), reverse-charge (RCM) handling (all current pyrolysis vendors are GST-registered regular dealers).

## Locked design decisions

- **Project location.** Local working copy at `C:\Earthmet` (drive-root, no spaces — friendly to Node/Prisma on Windows). Source of truth is a private GitHub repo, initialized on day one via `gh repo create`. The existing `C:\Users\HP\Desktop\Claude\Store Module` is untouched and referenced only for porting the Stores schema.
- **Multi-plant ready.** Every transactional table carries `plant_id` from day one. A `plants` master table is part of Admin. Reports and dashboards filter by plant; "All plants" is a permission, not a default.
- **GST model.** Forward-charge only on raw material — RCM scaffolding is omitted from v1. `rm_vendors` still carries `registration_status` for future flexibility, but journal logic and GST summary assume regular-dealer inward.
- **Invoice series.** Single gap-free sequence per financial year across all FG products. A `series_code` column on `invoices` exists but defaults to one value; splitting later is additive.
- **Approval thresholds.** Hardcoded placeholders for development (PR ₹10k, store PO ₹50k, RM PO ₹5L, expense ₹25k); real values seeded by the owner via Admin UI before go-live — no schema change needed.

## Architecture

**Repo:** pnpm monorepo
- `apps/web` — Vite + React 18 + TypeScript + Tailwind + shadcn/ui + TanStack Query + React Hook Form + Zod + Recharts + vite-plugin-pwa
- `apps/api` — Node 20 + Fastify + Prisma + Zod (via `fastify-type-provider-zod`)
- `apps/worker` — same Node app in BullMQ consumer mode (payroll, PDFs, report rollups)
- `packages/db` — Prisma schema + migrations + seeds
- `packages/shared` — Zod schemas + TS types shared between web and api
- `packages/ui` — shadcn-based component library

**Infra:**
- DB: PostgreSQL 15+ on Supabase or Neon (managed — non-negotiable)
- Auth: Supabase Auth (JWT verified in Fastify middleware via JWKS); roles & permissions in our own tables
- Cache/Queue: Upstash Redis or Fly Redis
- Files: Cloudflare R2 (S3-compatible) with signed URLs — invoices, payslips, photos, gate passes
- PDFs: Puppeteer in worker, templates = React + Tailwind rendered headless
- Hosting: Fly.io for api + worker (+ optional web), Vercel acceptable for web
- Obs: Sentry + Pino structured logs

**Rejected alternatives & why:**
- Next.js full-stack — backend runs cron, BullMQ workers, future serial-port adapters; a separate Node process is needed anyway, so Next adds no real consolidation. Plant-floor PWA story is also cleaner with Vite.
- Custom JWT — 2+ weeks of work to do correctly; Supabase Auth gives the same outcome and is contained behind a single middleware.
- Express — Fastify has better TS, better validation story (Zod type provider), ~2× throughput. No reason to pick Express in 2026.

## Modules

Module count revised from 12 → **13** after Production was split into Production Logging + Control Room (session 1 of module-spec deep-dive). Folder layout mirrors on both sides: `apps/api/src/modules/<m>/` and `apps/web/src/modules/<m>/`.

```
admin/          users, roles, permissions, approval rules, audit log, masters, number series
tasks/          tasks, categories, comments, attachments
stores/         spares/consumables/PPE + wear-part consumption (hammers/screens/belts/etc.)
procurement/    pyrolysis vendor master, PR, PO, weighbridge IN, QC, lot/heap, GRN, payables
production/     shifts, machine runs, crane-magnet ticks, downtime (manual), fg_batches, bales
control-room/   sensor S3 ingest, TimescaleDB readings, threshold alerts, auto-downtime, OEE, future SCADA commands
fg-dispatch/    FG inventory by product, dispatch, weighbridge OUT, gate pass
sales/          customers, SO, GST invoice, e-way export CSV, receipts, ageing
finance/        GL skeleton, journal auto-post, vendor payments, expenses, GST in/out, P&L
hr/             employees, attendance, roster, leaves, payroll runs, payslips, ESS portal, grievances
maintenance/    breakdown logs, PM schedule, parts consumption (reads stores), alert escalation from control-room
security/       gate log, visitor log, weighbridge slip verify
reports/        KPI dashboards, materialized views, GST summary, ageing, recovery
shared/         approval-engine, weighbridge-adapter, gst-calc, e-way-export, number-allocator
```

## Database schema — key tables

All tables carry `id uuid PK`, `created_at`, `updated_at`, `created_by`, `updated_by`. **Every transactional table also carries `plant_id` FK** (master/config tables do not). Money is `numeric(14,2)`, weight is `numeric(12,3)` kg, percent is `numeric(5,2)`. Soft delete only where retention/audit demands it.

**Admin:** `plants` (id, code, name, gstin, state_code, address, is_active), `users`, `roles`, `user_roles`, `user_plant_access` (which plants a user can see), `permissions`, `role_permissions`, `approval_rules`, `approval_requests`, `approval_decisions`, `audit_log`, `org_settings`, `number_series` (keyed by `module + plant_id` for plant-scoped numbering; invoice series stays global by FY).

**Tasks:** `task_categories`, `tasks`, `task_comments`, `task_attachments`.

**Stores:** port the existing `store_*` tables from `C:\Users\HP\Desktop\Claude\Store Module\supabase\schema.sql` (17 tables), tightening `VARCHAR` money fields to `numeric` and moving role checks out into the approval engine.

**Procurement (raw material):**
- `rm_vendors` — pyrolysis plants; GSTIN, PAN, state code, TDS rate, payment terms
- `rm_purchase_requests`, `rm_purchase_orders`
- `rm_inwards` — one per truck arrival; vehicle, driver, gate in/out, weighbridge gross/tare/net, slip
- `rm_quality_checks` — moisture %, contamination %, wire diameter, rubber residue, grade A/B/C
- `rm_lots` — heaps in yard; qty received / consumed / balance, unit cost, landed cost
- `rm_grn` — triggers payable creation + GST input journal
- `rm_payables`

**Production — the heart:** *(superseded by detailed spec in `earthmet-module-specs.md` §5.A)*

Earthmet runs **3 parallel shredding units (U1, U2, U3) + a carbon pelletizing circuit (CC)**. Key tables:
- `units`, `machines` (with `unit_id`, motor_kw, type taxonomy of 15 machine types), `shifts`, `shift_instances`, `unit_shift_state`, `unit_shift_crew`, `machine_runs`
- `storage_locations` (MASTER + 3 unit yards + carbon-input + FG yards), `rm_location_balances` (lot-aware at MASTER only), `material_transfers`, `weighbridge_slips` (shared across IN / internal / OUT)
- `production_ticks` — one row per discharge-magnet weighing; **edit-in-place with silent audit** (`original_weight_kg`, `last_edited_at`, `last_edited_by`, `edit_count`); `weighing_point` ∈ pre_bale (U1+U2) | post_bale (U3) | pellet (CC); no grade dimension in v1
- `downtime_events` (categories: breakdown | power_outage | planned_maintenance — no_feed not in v1)
- `fg_batches` (posted to FG inventory at shift close; **no approval gate**)
- `bales` (schema-ready for future press-counter sensors; populated manually in v1)
- `production_recovery_daily` matview

Workflow notes:
- Three 8-hour shifts: A 06:00 / B 14:00 / C 22:00
- All material-handling equipment is electric (no fuel logs)
- Tick recording is paper→desktop, supervisor batches every ~2 hours; honest "as of HH:MM" timestamps on dashboards
- Dust unaccounted in v1 (only pellet output tracked at carbon circuit)
- Lot identity preserved at MASTER shed only; lost when material enters a unit yard
- See `earthmet-module-specs.md` §5.A for full permissions matrix, all 8 workflows (W1–W8), and 4 report specs

**Control Room (Module 6) is the sensor/IoT/OEE counterpart** — see `earthmet-module-specs.md` §6.A:
- Vendor sensor system writes JSON files to S3 every minute (per-machine partition); ERP **pulls** every 15 min
- TimescaleDB hypertables hold raw readings (90-day retention) + 1-min continuous aggregates (2-year retention)
- Per-machine thresholds (Plant Manager-managed) generate in-app alerts on control room console + maintenance dashboard
- Auto-detects `no_feed` downtime when mill amperage idles 15 min sustained; writes into Production module's `downtime_events` with `source='sensor_auto'`
- OEE (A × P × Q=1.0) computed per machine per shift; visible on control room console + Owner dashboard
- Dedicated wall-screen UI: status tiles + 4 large charts + active alerts + OEE strip + "as of HH:MM" badge
- Future SCADA control: `control_commands` table schema-ready, UI buttons rendered disabled; vendor integration is Phase 4+
- New role `CONTROL_ROOM_OPERATOR` between Supervisor and Plant Manager in authority
- New worker dir `apps/worker/src/control-room/` with swappable vendor-JSON adapter
- Requires TimescaleDB extension on Postgres (Supabase + Neon both support it)

**FG & Dispatch:** `fg_products` (HSN, default GST), `fg_inventory` (product+grade+location), `fg_movements`, `dispatches`, `dispatch_lines`, `gate_passes`.

**Sales:** `customers`, `sales_orders`, `sales_order_lines`, `invoices` (legally sequential `invoice_no` per FY, allocated transactionally from `number_series` under DB advisory lock; `series_code` column defaults to `'STD'` for the single series chosen for v1), `invoice_lines`, `customer_receipts`, `invoice_payments` (many-to-many).

**Finance:** `gl_accounts`, `journal_entries`, `journal_lines`, `vendor_payments`, `expenses`, `gst_returns`, `bank_accounts`. P&L is a query, not a table.

**HR:** `employees`, `leave_balances`, `leave_requests`, `shift_rosters`, `attendance`, `payroll_runs`, `payroll_items`, `grievances`.

**Maintenance:** *(fully specced in `earthmet-module-specs.md` §11.A)*. Owns `breakdown_logs` + transitions + parts + QC, `pm_schedules` + `pm_schedule_triggers` (calendar + sensor triggers), `pm_due_queue`, `pm_events` + parts, `qc_checklist_templates`, `maintenance_on_call_roster`, `machine_maintenance_monthly` rollup. Two new roles: `MAINTENANCE_LEAD`, `MAINTENANCE_MECHANIC`. No approval flows; trust + audit. Storekeeper-issued parts model. Mechanic-lead QC checklist required before close. Wear-part lifecycles live in Stores; Maintenance writes via Stores API. Receives `sensor_alerts` conversions from Control Room; writes `downtime_events` into Production. Three notifications (new ticket / alert conversion / PM due).

**Security:** `gate_log`, `visitors`.

## Approval engine — one table for everything

```
approval_rules(
  module, trigger_event, condition_kind, condition_params jsonb,
  approver_kind, approver_value, sequence, require_all, sla_hours, is_active
)
approval_requests(id, module, entity_type, entity_id, requester_id, amount_or_signal,
  current_sequence, status, created_at, completed_at)
approval_decisions(id, request_id, sequence, rule_id, approver_user_id, decision, note, decided_at)
```

`condition_kind` ∈ `always | amount_gte | amount_lt | amount_between | role_is | custom_expr`. `approver_kind` ∈ `role | user | employee_manager`. Multi-step chains via `sequence`. Service in `apps/api/src/modules/shared/approval-engine/`.

## Critical cross-module flows

**Raw material inward:** gate_log(in) → rm_inwards (gross/tare/net) → rm_quality_checks → rm_lots + rm_grn → rm_payables + journal (Dr RM Inv, Cr Vendor, Cr Input GST) → gate_log(out).

**Production tick → FG:** shift_instance open → machine_run open against `feed_lot_id` → POST ticks every ~10 min (validated 10–2000 kg, realtime emit) → at shift close, ticks aggregated into `fg_batches` → each batch creates `fg_movements` row → `fg_inventory` updated atomically → `rm_lots.qty_consumed_kg` updated → `production_recovery_daily` upserted. Bridge via `fg_batches` because ticks are in-process; commit to FG only at shift boundary.

**Dispatch → invoice → receivable:** SO → loading → dispatches + dispatch_lines → weighbridge OUT → gate_pass PDF → invoice (state-code drives CGST+SGST vs IGST; HSN from fg_products; `invoice_no` allocated under DB advisory lock for gap-free per-FY series) → PDF to R2 → journal (Dr Customer, Cr Sales, Cr Output GST) → e-way CSV export → later: customer_receipts → invoice_payments allocation → ageing refresh.

**Monthly payroll:** payroll_runs(draft) → BullMQ `payroll.compute` worker iterates active employees, computes worked/paid/OT days, gross, PF (12% basic capped ₹15k), ESI (0.75% emp + 3.25% emp), TDS, deductions → payroll_items inserted → review → lock → `payroll.payslips` worker renders PDFs in parallel → journal posted (Dr Wages + Dr Employer PF/ESI, Cr Net Payable / PF / ESI / TDS) → bank payment day debits Bank.

## Phasing

Schema migrates upfront for all modules; code builds out in order:

- **Phase 1 (Weeks 1–6): Foundation + Stores + Procurement.** Monorepo, full Prisma schema, Admin module, approval engine, Stores ported from prototype (tightened), Procurement end-to-end, lightweight Security gate, Owner KPI shell. Exit: a real truck of tire wire can be received end-to-end.
- **Phase 2 (Weeks 7–12): Production + IoT + FG + Dispatch + Sales.** Units, machines, shifts, 5-location storage + transfers, supervisor batch tick entry (paper→desktop, NOT mobile PWA as originally planned), shift close → fg_batches, recovery daily. **IoT integration (sensor S3 ingest, threshold alerts, auto-downtime, OEE)** — promoted from Phase 4 since sensors are operational reality. FG inventory, dispatch with gate pass, GST-compliant invoices, customer receipts. Exit: ticks flowing, sensor data ingesting every 15 min with alerts and OEE visible, dispatches generate compliant invoices.
- **Phase 3 (Weeks 13–17): HR + Finance Books + Maintenance + Tasks.** Employee master, attendance, monthly payroll with statutory deductions, payslips, ESS portal (payslip view / leave apply / grievance raise), GL skeleton with auto-posting from invoice/receipt/payment/payroll, GST in/out summary, simple P&L, maintenance, task management. Exit: full monthly close runs in-app.
- **Phase 4 (Weeks 18–20): Hardening + Integrations.** Weighbridge RS232 bridge service, biometric CSV ingest, materialized view tuning, RLS as defense-in-depth, backup/restore drill, Sentry alerts, training material. (IoT sensor integration moved to Phase 2; bale-counter sensor integration stays here for future hardware.)

## Open decisions to resolve during build

Resolved up front (see "Locked design decisions" above): multi-plant readiness, RCM handling, invoice series count, approval-threshold strategy.

Still to confirm — flagged in code/UI as TODOs, not blockers for the schema:

1. **Carbon dust/pellet pricing** — fixed per SO or override-at-dispatch? Decide by Phase 2.
2. **Mid-shift feed-lot switches** — allow or force lot continuity per shift? Drives recovery rollup correctness. Decide by Phase 2.
3. **TDS 194Q** — applicable to raw-material purchases when vendor's turnover crosses ₹50L. Need owner to confirm threshold tracking per vendor; affects payable entries.
4. **Approval threshold values** — exact ₹ amounts will be seeded by the owner via Admin UI before go-live.

## Verification plan

End-to-end milestones to test the system actually works, not just compiles:

- **Phase 1 exit:** Create vendor → raise PR → approve via engine → convert to PO → simulate truck arrival via gate_log + rm_inwards → enter QC → confirm rm_lot created with correct balance → confirm rm_payable created with correct amount and GST → confirm journal lines balance to zero.
- **Phase 2 exit:** Open shift → start machine_run on a lot → POST 20 ticks via mobile UI on actual plant Wi-Fi (including a forced offline period) → close shift → confirm fg_batches created, fg_inventory incremented, recovery_daily row correct, rm_lot consumption updated. Then create SO → dispatch → invoice → verify GST split based on state codes → confirm PDF renders → record receipt → confirm ageing recalculates.
- **Phase 3 exit:** Mark attendance for full month for sample of daily + monthly employees → run payroll → verify gross/PF/ESI/TDS/net for at least one of each wage type by hand → lock run → confirm payslip PDFs render → confirm journal balanced → run GST summary for the period and compare against invoice/grn data manually.

## Critical files for execution

- `packages/db/prisma/schema.prisma` — single source of truth across all modules
- `apps/api/src/modules/production/ticks.routes.ts` — highest-volume write path; idempotency + validation + realtime emit
- `apps/api/src/modules/shared/approval-engine/index.ts` — cross-cutting; every workflow calls it
- `apps/api/src/modules/sales/invoice.service.ts` — GST split + gap-free numbering + PDF + journal posting; most compliance-sensitive code
- `apps/web/src/modules/production/TickEntry.tsx` — mobile-first numeric pad, IndexedDB offline queue
- `C:\Users\HP\Desktop\Claude\Store Module\supabase\schema.sql` — reference for the Stores module port
