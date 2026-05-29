---
name: earthmet-spec-progress
description: Live progress tracker for Earthmet ERP module-by-module spec deep-dive. Updated each session.
metadata: 
  node_type: memory
  type: project
  originSessionId: 7e142a4b-e43a-44c6-979a-b95002d0107d
---

**Why:** The Earthmet ERP build is paused at the spec-deep-dive phase. Schema and code can't be locked until each module's detailed spec is written. This file says where we are so a future session resumes cleanly.

**How to apply:** When the user comes back saying "let's continue on Earthmet" or "next module," check this file for status before asking. The spec file at `C:\Users\HP\.claude\plans\earthmet-module-specs.md` has full status table at the top — this memory is just a quick pointer.

## Progress as of session 2

**Complete (3 of 13):**
- §5 Production (logging only) — shifts, ticks, downtime, fg_batches, bales
- §6 Control Room — sensor S3 ingest, alerts, auto-downtime, OEE, console UI, SCADA-ready
- §11 Maintenance — breakdown tickets, PM (calendar + sensor), QC checklists, on-call roster, wear-part handoff to Stores

**Pending (10):** admin, tasks, stores, procurement, fg-dispatch, sales, finance, hr, security, reports.

**Suggested next-up:**
1. **admin** — foundational; consolidates the 12 roles accumulated so far (OWNER, PLANT_MANAGER, SUPERVISOR, CONTROL_ROOM_OPERATOR, MAINTENANCE_LEAD, MAINTENANCE_MECHANIC, STOREKEEPER, WEIGHBRIDGE_OPERATOR, PURCHASER, ACCOUNTANT/SALES/HR, SECURITY_OFFICER, EMPLOYEE).
2. **stores** — accumulated most cross-module debt: wear-part lifecycle table (co-owned with Maintenance), parts-issue against breakdown tickets, prototype `store_repair_*` tables to inherit/supersede.

**Cross-module debts to remember when speccing pending modules:**
- Stores needs `wear_part_lifecycles` table (polymorphic FK to pm_events / breakdown_logs), `store_items.is_wear_part`, `store_items.tracked_machine_id`, and the `/api/stores/wear-parts/{fit,remove}` endpoints
- Admin needs to seed all 12 roles + `MAINTENANCE_LEAD` and `MAINTENANCE_MECHANIC` permissions
- Finance reads `breakdown_logs.vendor_invoice_amount` for maintenance cost reporting
- HR's `employees` table gets `is_on_call_eligible` and `on_call_phone` fields (per Maintenance spec)
- Reports module pulls `machine_maintenance_monthly` rollups

**Scaffolding is blocked** until module specs are complete. Tasks #2–#10 remain pending.
