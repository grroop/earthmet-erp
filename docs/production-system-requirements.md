# Earthmet Resources — Production System Requirements

> A business-readable summary of how production operates at Earthmet and what the production-side of the ERP must do to support it. Written from the owner's perspective during the spec deep-dive in May 2026. Covers two interrelated modules: **Production (logging)** and **Control Room (sensor monitoring + future control)**. For full technical specs see `module-specs.md` §5 and §6; for cross-module architecture see `plan.md`.

---

## 1. What Earthmet does

Earthmet Resources buys **tire wire** — the steel-wire byproduct that comes out of batch-type tire pyrolysis plants across India. We shred and clean that wire in a continuous-flow plant centered on hammer mills, then sell the cleaned steel scrap as bales or loose material to **steel-remelting units** (induction furnaces and EAFs).

The shredding process also produces **carbon dust** as a residue, which we further process through a **carbon pelletizing circuit** to make carbon pellets — a secondary saleable product.

The plant runs continuously across three 8-hour shifts. Operations are largely on paper and Excel today; this ERP replaces both with a single connected system.

---

## 2. Plant layout — three units plus a carbon circuit

We operate **three parallel processing units** (Unit 1, Unit 2, Unit 3). All three can run simultaneously, and usually do. Each has its own crew per shift. There is also a **separate carbon-pelletizing circuit (CC)** that consumes the dust collected from all three units.

### Unit 1 — twin shredders, parallel hammer mills

- Tearing area: 1× JCB backhoe + 1× Tata Hitachi 210 excavator pull tire wire bales/lumps apart
- A third JCB backhoe loads torn material onto belt conveyor BC1
- BC1 → Shredder 1 → BC2 → Shredder 2 → BC3
- BC3 feeds three parallel vertical hammer mills (each 110 kW motor) via an overband magnet separator on a hydraulic system that meters feed based on each mill's amperage
- Material the mills don't pick up flows through an overflow system: vibro feeder → magnet drum. The magnet drum separates magnetic from non-magnetic; the magnetic fraction is recirculated back to Shredder 1
- Mill output drops onto BC4
- A magnet crane with weighing scale lifts the output from BC4 and feeds three baling presses, where it becomes bales
- Dust collectors: DC1 (for Shredders 1+2), DC2 (for the mills)

### Unit 2 — single shredder, single crusher

- Tearing area: 2× excavators (Tata Hitachi 110 + 220)
- A JCB backhoe feeds BC1
- BC1 → Shredder SR220 → BC2 → Crusher (400 kW motor) → BC3
- A magnet crane with weighing scale lifts material from BC3 and feeds four baling presses
- Dust collectors: DC2 (shredder), DC1 (crusher)

### Unit 3 — single shredder, higher-power crusher

- Tearing area: 2× excavators (Tata Hitachi 110 + 110)
- A Tata Hitachi 80 feeds BC1
- BC1 → Shredder SR220 → BC2 → Crusher (650 kW motor) → BC3
- A magnet belt separator takes BC3's discharge and feeds two large baling presses
- **Bales are directly lifted by the magnet crane with weighing scale** — the bale itself is what gets weighed, not loose steel
- Single combined dust collector for shredder + crusher

### Carbon circuit (separate facility)

- Receives the combined dust collected from all three units' dust collectors
- Magnetic screening removes any residual magnetic material from the dust
- Dust then goes through a mixer and a pelletizer to produce carbon pellets

All material-handling equipment in the plant (excavators, JCBs, cranes) is **electric**. No diesel anywhere.

---

## 3. Shift operations

We run three 8-hour shifts every day:

- **Shift A:** 06:00 – 14:00
- **Shift B:** 14:00 – 22:00
- **Shift C:** 22:00 – 06:00 (crosses midnight; for date attribution, a shift belongs to the date it started)

Each shift has a **fixed crew per unit by roster**: one supervisor per unit plus helpers. The roster is the default; actual attendance is the source of truth for payroll. A supervisor is assigned to one unit and can only enter or edit data for that unit — Unit 1's supervisor cannot touch Unit 2's records.

A unit can be in one of three states for any given shift: **running, idle, or down**. Idle/down units still get a row in the system with the reason recorded — we don't pretend they didn't exist.

---

## 4. How material moves through the plant

Material lives in **five distinct storage locations**:

1. **Master shed** — main raw-material buffer; this is where most incoming material goes
2. **Unit 1 yard** — adjacent to Unit 1's tearing area
3. **Unit 2 yard** — adjacent to Unit 2
4. **Unit 3 yard** — adjacent to Unit 3
5. **Carbon-circuit input area** — where dust accumulates (not weighed in v1)

### Truck arrival

When a vendor truck arrives, the storekeeper decides — based on current inventory in each yard — whether to discharge it at the master shed or directly at one of the unit yards. Both routes are valid. The system must let the gate person record the destination.

### Internal transfers

When a unit yard runs low, we transfer material from the master shed to that unit yard. **Every internal transfer goes over the weighbridge.** The same weighbridge handles three jobs: vendor inwards, internal master-to-unit transfers, and finished-goods dispatch. We have one weighbridge for the whole plant.

### Lot tracking

We keep **lot identity (which vendor's truck) at the master shed only**. Once material enters a unit yard, it's just a kilogram balance — no per-lot tracking. This means we can compute per-vendor recovery only for material that goes truck-direct to a unit yard; for the master-shed route, recovery is plant-wide aggregate.

---

## 5. Production recording — the "tick" mechanic

At each unit's discharge point (the magnet crane with weighing scale), the **helper reads the weight from the scale's display and writes it on paper**. The **supervisor enters that paper log into the desktop ERP every ~2 hours** in batches — not in real time.

This means:

- The tick-entry form must let the supervisor **backdate the timestamp** to when the helper actually weighed it, not "now"
- The form supports **batch entry** — a stack of paper entries in one go
- Dashboards display data with an explicit "**as of HH:MM**" badge so nobody is confused about freshness
- The supervisor commits at least every 2 hours, so the dashboard lag is at most ~2 hours

Direct tablet entry by the helper at the crane (skipping paper) is a future upgrade — not v1.

Where the weighing happens varies by unit:

| Unit | What gets weighed | Where |
|---|---|---|
| 1 | Loose pre-baled steel | At BC4 discharge, before the baling presses |
| 2 | Loose pre-baled steel | At BC3 discharge, before the baling presses |
| 3 | The finished bale itself | The magnet crane lifts bales onto trucks; the lift is the weighing |
| CC | Carbon pellets | At pelletizer output |

This asymmetry matters: for Units 1 and 2, what we record is the steel weight *before* baling. We accept a small reconciliation gap between recorded weight and final bale weight in v1.

### Editing and voiding

If a supervisor enters a typo (4825 instead of 482.5), they can **edit the tick in place**. The system silently keeps the original weight, edit time, and edit count on the row for audit, but there's no separate version history. If a tick should never have existed at all, the supervisor (own tick) or Plant Manager (any tick) can **void** it with a reason — the row stays, but aggregates exclude it.

---

## 6. Outputs we produce

| Product | Where it comes from | Tracked as |
|---|---|---|
| **Clean steel scrap** | All three shredding units | Weight in kg at the magnet crane; bales formed afterward |
| **Carbon dust** | Dust collectors on all units | **Not weighed in v1** — collected unweighed, fed to the carbon circuit |
| **Carbon pellets** | Carbon-circuit pelletizer | Weight in kg at pellet output |

In v1, **all outputs are a single grade** — no A, B, C distinction for steel; no grade distinction for pellets. If buyer requirements force grading later, the system has space for it.

### Bales

Bales are the actual finished-goods unit for steel. In v1:

- Units 1 and 2 produce bales but we record only the pre-bale loose-steel weight
- Unit 3 records the bale weight directly
- We want the **future ability to install bale counters** on each baling press (a sensor that emits +1 per bale completed, no weight). The system reserves the schema for these counter events; manual reconciliation between counts and ticks is acceptable in v1

---

## 7. The sensor system — what we already have

We already operate a **vendor sensor system** on the plant that captures, per machine:

- **Motor amperage** (utilization indicator)
- **Bearing temperatures** (DE and NDE)
- **Vibration** (horizontal and vertical)
- **Pressures** at various switches
- Other utilization/operational stats

The vendor's system writes **JSON files to AWS S3 every minute**, partitioned by date and machine:

```
s3://bucket/<YYYY>/<MM>/<DD>/<machine-id>/<HH-MM>.json
```

Each file holds the readings for one machine for one minute. The ERP **pulls** from S3 — there's no push.

### How the ERP uses sensor data

The ERP runs a worker every **15 minutes** that:

1. Pulls any new S3 files since the last poll
2. Stores **raw readings for 90 days** and **1-minute aggregates for 2 years** (in a Postgres extension built for time-series called TimescaleDB)
3. Evaluates each reading against **per-sensor thresholds** that the Plant Manager configures in the Admin UI. When a reading goes outside the warn or critical band, an alert is raised
4. Detects auto-downtime: if a hammer mill's amperage stays idle for **15 minutes straight**, the system automatically creates a "no-feed" downtime event for that machine — no supervisor input needed. (This is the *only* category of downtime the system creates automatically; everything else is supervisor-entered.)
5. After each shift closes, computes **OEE** (Overall Equipment Effectiveness = Availability × Performance × Quality) per machine. We use Quality = 100% in v1 because we don't track output rejects yet. Plant Manager must seed each machine's design rate (tonnes per hour) for performance to be computable

### Alerts

When a sensor breaches a threshold, the alert shows up:

- On the **Control Room console** (a wall-mounted display in the actual control room)
- On the **maintenance dashboard**

There are no SMS or WhatsApp notifications in v1, and the system does not auto-create maintenance tickets — the maintenance team manually decides whether an alert warrants a formal ticket.

### Before sensor integration runs

The owner needs to:

1. Provide one **sample S3 JSON file** so the integration adapter can be calibrated to the actual vendor format
2. Provide a **spreadsheet of every sensor**: machine code, sensor name, sensor type, unit of measure, vendor's S3 tag, warn and critical limits
3. Provision AWS IAM read-only credentials for the S3 bucket
4. Plant Manager enters each machine's design rate (tonnes per hour) and idle amperage threshold once

---

## 8. Two modules, not one: Production Logging vs. Control Room

The production-side of the ERP is **split into two modules** with different update cadences and different users:

| Concern | Production Logging | Control Room |
|---|---|---|
| **What it owns** | Shifts, machine runs, ticks, downtime, FG batches, bales | Sensor readings, alerts, OEE, future SCADA |
| **Update cadence** | Supervisor batches every 2 hours; shift-close events | Continuous (15-min ingest cycle) |
| **Primary users** | Supervisors, Plant Manager | Control Room Operator, Plant Manager, Maintenance team |
| **UI shape** | Tables, forms, list views | Wall-display console: status tiles + live charts + alerts panel |

The two modules are tightly connected — Control Room writes auto-downtime events into Production's records, and the OEE calculation reads Production's tick aggregates. But day-to-day, they are used by different people for different jobs.

### The Control Room console

A dedicated screen intended for the actual physical control room:

- **Top strip:** 9 status tiles (3 units × 3 critical metrics: amperage, max bearing temp, max vibration) — color-coded green/yellow/red
- **Center:** 4 large charts, either cycling through machines or pinned to a selected machine — amperage, bearing temps, vibration, pressures. Threshold bands overlaid in yellow (warn) and red (critical)
- **Right panel:** active alerts — severity, machine, time-since-triggered, triggering value. One-click to acknowledge or escalate to a maintenance ticket
- **Bottom strip:** current shift's OEE per active machine
- **"As of HH:MM" badge** always visible

### Future SCADA control

The vendor system today is observability-only — it watches but doesn't act. We want the Control Room module to **eventually be able to issue control commands** (start/stop a machine, adjust a setpoint, reset an interlock) back to the vendor system. In v1, the UI buttons exist but are disabled; the schema is ready to accept commands. Actual command execution is a Phase 4+ effort, dependent on the vendor's system gaining a command-in API.

---

## 9. Maintenance integration

Maintenance is its own module (see `module-specs.md` §11) but is tightly tied to Production and Control Room. The key linkages:

- **Sensor alerts** from Control Room can be converted to formal **breakdown tickets** by the Control Room Operator or maintenance team
- **Downtime events** of category "breakdown" in Production link back to the breakdown ticket
- **Spare parts** consumed during a repair are issued by the storekeeper against the ticket number (not by the mechanic directly)
- The maintenance team is in-house during the day shift only; nights and weekends are covered by an **on-call roster** with phone contacts displayed on the ticket
- Each repair closes with the **maintenance lead completing a QC checklist** (configurable per machine type) before the ticket goes to "closed"
- Wear-part fitting (hammer tips, screens, magnet brushes, conveyor belts) is recorded as part of either a PM event or a breakdown — the lifecycle table lives in the Stores module

---

## 10. What we don't track in v1 (deliberate choices)

| Not tracked | Why |
|---|---|
| **Power consumption per machine/shift** | Utility bill is monthly; sub-meters would require new hardware. Cost flows through monthly expenses |
| **Fuel** | All material-handling equipment is electric |
| **Labour hours per repair** | No mechanic clock-in/out; cost-per-repair = parts + vendor invoice only. Reports flag this gap |
| **Output quality rejects** | We don't sample steel cleanliness today; OEE uses Quality = 100% as a placeholder |
| **Dust weighing** | Carbon-circuit input is unweighed; we know pellet output but not the dust→pellet conversion ratio |
| **Unit 1 rework loop weight** | The magnetic recirculation from the overflow magnet drum back to Shredder 1 is treated as operational noise, not separately measured |
| **Tonnage-triggered PM** | PM triggers are calendar + sensor only — no tonnage-based reminders |
| **No-feed downtime as a manual category** | Only sensor-auto-detected. Supervisors choose between breakdown / power-outage / planned-maintenance for manual entries |
| **External maintenance vendor master** | Vendor name + invoice are free-text on the breakdown ticket. No vendor list, no rate cards, no service orders |

These can each be added later without re-architecture.

---

## 11. Reports and dashboards we want

### For the Owner (daily)
- A live dashboard widget showing: today's steel output per unit + plant total, today's recovery %, current operating status per unit. Refreshes every 2 hours. Carbon pellets shown separately
- A daily shift summary emailed at 06:30 (after C-shift closes) covering all three shifts: per-unit output, downtime breakdown, recovery %
- A weekly recovery-trend chart over the last 8 weeks
- A monthly MIS report (PDF + Excel): per-vendor material consumed (where lot identity preserved), clean steel produced per unit, pellets produced, downtime hours by category, archived on the 5th of the following month

### For the Plant Manager (daily)
- The same Owner widgets plus a "yesterday's shifts" review screen — a 9-card grid (3 units × 3 shifts) with one-click drill into ticks, downtime, anomalies. The PM eyeballs anomalies manually; the system does not auto-flag

### For the Maintenance team
- Work queue: open tickets sorted by severity, plus pending and overdue PM jobs
- Per-machine history: breakdown timeline, MTBF, MTTR, wear-part lifecycle
- PM compliance dashboard with traffic-light status per machine
- Active alerts panel (shared with Control Room)
- Cost per machine per month (parts + vendor, with a note that labour cost is not included in v1)

### For the Control Room Operator
- The console described in §8 above

---

## 12. People and roles

The production-side touches twelve roles in total (other modules add more):

| Role | Their job in production |
|---|---|
| **Owner / Director** | Sees everything; edits nothing day-to-day. Sets design rates and thresholds (via Plant Manager usually) |
| **Plant Manager** | Edits operational masters (units, machines, shifts, sensor thresholds, PM schedules, QC checklists). Reviews shifts each morning. Voids/edits anything. Approves vendor invoices |
| **Unit Supervisor** | Opens and closes their assigned unit's shift. Enters and edits ticks for their unit only. Logs downtime for their unit. Declares crew at shift open. Cannot touch other units |
| **Control Room Operator** | Monitors the live console. Acknowledges/closes sensor alerts. Converts alerts to breakdown tickets. Cannot edit masters |
| **Maintenance Lead** | Owns the QC checklist sign-off on repair closure. Transitions tickets through statuses. Records PM completions |
| **Maintenance Mechanic** | Works on assigned tickets. Cannot close a ticket without the lead's QC pass |
| **Storekeeper** | Issues parts against ticket numbers (cleanly separated from the mechanic). Records material transfers (master ↔ unit yards) using the weighbridge |
| **Weighbridge Operator** | Captures every weighbridge slip — vendor IN, internal transfers, dispatch OUT |
| **Purchaser** | Procures store materials and consumables (not the main raw-material procurement) |
| **Accountant / Sales / HR (back office)** | Read-only on production data; uses it for cost reports and payroll attribution |
| **Security Officer** | Records gate vehicle in/out. Read-only on machine runs and dispatches |
| **Employee (ESS)** | No production access; uses the employee self-service portal only |

---

## 13. Approvals we want (or rather, don't want) on production

**No approvals fire in the Production module or Control Room.** Operating decisions need to happen at operational speed. The controls in place instead are:

- **Role-based gating** — supervisors can't touch other units; mechanics can't close tickets without QC; etc.
- **Comprehensive audit log** — every change records who did what, when, with what previous value
- **Edit-in-place with silent audit fields** on production ticks — original weight, edit time, edit count, and who edited are always retained

If a problem emerges later (e.g., a supervisor systematically inflating their unit's output), the audit log catches it; the workflow doesn't try to prevent it preemptively.

The cross-cutting approval engine exists in other modules — Procurement, Stores, Sales (above credit limits), Finance (vendor payments above threshold) — but Production and Control Room don't invoke it in v1.

---

## 14. Architecture decisions worth knowing

These are settled and shouldn't be re-litigated unless circumstances change:

- **Multi-plant ready from day one**: every transactional record carries a `plant_id`, even though we currently operate one plant. Future expansion is a configuration step, not a migration
- **Single weighbridge serves all three flows**: vendor IN, internal transfers, FG dispatch OUT. Slip numbers are gap-free per day
- **Lot identity ends at the master shed**: once material moves to a unit yard, it's a kilogram total. We accept the trade-off because tracking per-lot through unit-yard mixing would require a level of operator discipline we don't want to demand
- **Sensor raw data lives in TimescaleDB** (a Postgres extension), 90-day retention, with continuous 1-minute aggregates retained 2 years. Both the managed databases we're considering (Supabase, Neon) support this extension
- **Edit-in-place for ticks, not version chains**: the supervisor's workflow is high-frequency and prone to typos. A separate "tick edits" table would slow data entry without enough benefit. Three audit fields on the tick row itself give us the audit trail
- **Auto-downtime is the only system-initiated production data**: everything else is human-entered or human-corrected. The system doesn't invent ticks, shifts, or breakdown tickets on its own

---

## 15. Limitations and open items

Things deferred or unresolved:

- **Sensor inventory and sample S3 file** — required from owner before the Control Room ingest can be calibrated
- **AWS credentials** — read-only IAM for the S3 bucket, to be added to worker environment
- **Design rates and idle amperage thresholds** — to be seeded per machine by Plant Manager during go-live setup
- **Sensor alert thresholds** — to be seeded per sensor by Plant Manager during go-live setup
- **Bale counter hardware** — schema ready; implementation deferred until counters are procured
- **SCADA control** — schema ready; vendor command-in API not yet available
- **Carbon dust weighing** — deferred to a future phase
- **Output grading** — single grade in v1; revisit if buyers start asking
- **TDS 194Q** on vendor payments above ₹50L turnover — needs confirmation per-vendor whether applicable
- **Carbon dust and pellet pricing** — fixed per sales order vs. override-at-dispatch is open

---

## 16. How this document fits with the others

| Document | Audience | What's in it |
|---|---|---|
| `production-system-requirements.md` *(this)* | Owner, business stakeholders | Operational reality, what we want, in plain language |
| `module-specs.md` §5 & §6 | Developer building the modules | Tables, columns, workflows, permissions, exact API endpoints |
| `plan.md` | Anyone needing the bigger picture | Architecture, stack, infra, phasing, cross-module flows |
| `decisions.md` | Anyone tempted to revisit a settled call | The decisions we locked and why |
| `progress.md` | A future Claude session resuming spec work | What's done, what's pending, what cross-module debts exist |
| `CLAUDE.md` | Claude Code on any machine | One-page context for resuming work in this repo |
