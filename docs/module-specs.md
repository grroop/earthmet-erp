# Earthmet ERP — Module Specifications

Companion to the architecture plan at `C:\Users\HP\.claude\plans\i-am-seeking-to-deep-pine.md`. This file captures the per-module build-time spec: actual data fields, real workflows, role permissions, approval rules, and required reports — answered by the owner one module at a time before code is written.

Each module section follows the same five-bucket structure:

1. **Data owned** — concrete fields beyond the architecture sketch
2. **Workflows** — exact step-by-step flows
3. **Permissions** — who can do what
4. **Approvals** — threshold values and approver chains
5. **Reports & views** — daily/weekly/monthly outputs

---

## Status

Module count revised from 12 → **13** after owner split Production into Production Logging + Control Room (session 1).

| # | Module | Spec status | Session |
|---|---|---|---|
| 1 | admin | pending | — |
| 2 | tasks | pending | — |
| 3 | stores | pending (will include wear-part consumption) | — |
| 4 | procurement | pending | — |
| 5 | **production** (logging only — ticks, shifts, breakdowns) | **complete** | session 1 ✓ |
| 6 | **control-room** (sensor monitoring + future SCADA) | **complete** | session 1 ✓ |
| 7 | fg-dispatch | pending | — |
| 8 | sales | pending | — |
| 9 | finance | pending | — |
| 10 | hr | pending | — |
| 11 | **maintenance** | **complete** | session 2 ✓ |
| 12 | security | pending | — |
| 13 | reports | pending | — |

---

## 5. Production (logging only) — SPEC COMPLETE (session 1)

> **Production is now scoped to operating-record logging only** — shifts, machine runs, ticks, downtime events, FG batches, material consumption, bales. **All sensor/IoT/OEE/alert functionality moved to Module 6 (Control Room).**
>
> **Section 5.A below is the canonical spec.** Sections 5.1 onward are the Q&A reasoning trail kept for context — refer to them only if 5.A is ambiguous.

---

### 5.A Production — final spec

#### 5.A.1 Summary

Earthmet runs **three parallel shredding units (U1, U2, U3) plus a separate carbon-pelletizing circuit (CC)**, on **three 8-hour shifts (A 06:00, B 14:00, C 22:00) every day**. Each shift has a fixed crew per unit by roster. Raw material lives in **5 storage locations** (1 master shed + 3 unit yards + 1 carbon-input area) connected by weighbridge-measured internal transfers. Clean steel output is recorded as **production ticks** at the discharge magnet crane — the helper writes weight on paper, the unit supervisor enters batches into the desktop every ~2 hours. The pelletizer logs its own ticks. Dust is not weighed in v1. All material-handling equipment is electric. Single grade for outputs; no A/B/C distinction in v1.

#### 5.A.2 Data owned (tables and key fields)

**Masters (Admin-edited, read by Production):**
- `units(id, code, name, plant_id, is_active)` — U1, U2, U3, CC
- `machines(id, code, unit_id, type, motor_kw, make_model, serial_no, is_active)` — types: excavator, backhoe, conveyor, shredder, crusher, hammer_mill, magnet_overband, magnet_drum, magnet_belt, magnet_crane, vibro_feeder, dust_collector, baling_press, mixer, pelletizer
- `shifts(id, code [A/B/C], start_time, end_time)`
- `storage_locations(id, code [MASTER/YARD_U1/YARD_U2/YARD_U3/CARBON_IN/FG_STEEL/FG_PELLET], name, type, unit_id, plant_id)`
- `fg_products(id, code [CS/CP], name, hsn, default_gst_rate, uom)` — CS = Clean Steel, CP = Carbon Pellets (no grade dimension in v1)

**Operational (Production-owned):**
- `shift_instances(id, plant_id, date, shift_id, opened_at, closed_at, opened_by, closed_by)` — one per (plant, date, shift)
- `unit_shift_state(id, shift_instance_id, unit_id, status [running|idle|down], supervisor_id, opened_at, closed_at)`
- `unit_shift_crew(id, unit_shift_state_id, employee_id, role)`
- `machine_runs(id, machine_id, unit_shift_state_id, started_at, stopped_at, notes)` — one per machine per shift, multiple if the machine stops/starts
- `production_ticks(id, tick_at, unit_shift_state_id, unit_id, machine_id, weight_kg, fg_product, fg_grade [nullable], weighing_point [pre_bale|post_bale|pellet], entered_by, entered_at, original_weight_kg, last_edited_at, last_edited_by, edit_count, is_void, void_reason, void_by, note)` — index `(tick_at DESC)`, `(unit_shift_state_id, fg_product)`, BRIN on `tick_at`
- `downtime_events(id, unit_id, machine_id [nullable], shift_instance_id, started_at, ended_at, category [breakdown|power_outage|planned_maintenance], reason_text, linked_breakdown_id [FK maintenance], reported_by)`
- `fg_batches(id, shift_instance_id, unit_id, fg_product, qty_kg [sum of ticks], posted_to_fg_at)` — created on shift close
- `bales(id, bale_no, baling_press_machine_id, unit_id, shift_instance_id, weight_kg [nullable], baled_at, status [in_yard|dispatched|scrapped], dispatch_id [nullable], bale_counter_source [manual|press_counter])` — Phase 4 hardware-fed, schema-ready in v1

**Material movement (shared with Procurement and FG):**
- `weighbridge_slips(id, slip_no, plant_id, weighbridge_id, direction [in|out|internal], vehicle_no, gross_kg, tare_kg, net_kg, gross_at, tare_at, operator_id, source [manual|rs232], is_voided, void_reason)` — gap-free per day
- `rm_location_balances(storage_location_id, lot_id [nullable for unit yards], qty_kg)` — composite PK; lot dimension only for MASTER
- `material_transfers(id, transfer_no, transfer_type [vendor_inward|internal|consumption], from_location_id [nullable for vendor_inward], to_location_id, lot_id [nullable], qty_kg, weighbridge_slip_id [nullable], at, performed_by, machine_run_id [nullable for consumption transfers], notes)`

#### 5.A.3 Workflows

**W1. Shift open (every shift, three times a day)**
1. Plant Manager (or shift's chief supervisor) clicks "Open shift" → creates `shift_instances` row for (plant, today's date, shift)
2. For each unit (U1, U2, U3, CC), supervisor declares: `status` (running/idle/down), reason if not running, supervisor_id, crew (list of helpers) → creates `unit_shift_state` + `unit_shift_crew` rows
3. For each running unit, supervisor starts `machine_runs` for the machines actually running (e.g., Shredder 1, Shredder 2, all 3 hammer mills for U1)

**W2. Material transfer into a unit yard (during shift, on demand)**
1. Storekeeper drives material from MASTER → YARD_U<n> using the weighbridge
2. Creates `weighbridge_slips` row (direction=internal, gross/tare/net)
3. Creates `material_transfers` row (from=MASTER, to=YARD_U<n>, qty=slip.net, lot_id=which lot was loaded)
4. `rm_location_balances` updated: MASTER decremented by (lot_id, qty), YARD_U<n> incremented by (NULL lot, qty) — lot identity lost at unit yards

**W3. Tick entry (every ~2 hours per unit)**
1. Helper writes weight from crane display on paper hourly
2. Supervisor opens "Tick entry" UI, filters to their unit + current shift_instance, sees "last committed at HH:MM"
3. Enters a batch of ticks: each row has `tick_at` (backdated), `weight_kg`, `fg_product` (defaults to CS), `note` (optional)
4. Each row creates a `production_ticks` row with `entered_by` = supervisor, `entered_at` = now, `original_weight_kg` = weight_kg
5. Realtime push updates the Owner dashboard widget within seconds

**W4. Edit a tick (typo correction)**
1. Supervisor finds the tick, clicks Edit, changes weight_kg
2. Server updates row: `last_edited_at` = now, `last_edited_by` = user, `edit_count`++. `original_weight_kg` is never overwritten.
3. If tick belongs to another supervisor's unit, denied for supervisor; Plant Manager can edit any

**W5. Void a tick (full removal)**
1. Supervisor (own tick) or Plant Manager (any) clicks Void, enters `void_reason`
2. Server sets `is_void=true`, `void_by`, `void_reason`. Row stays in table; aggregations exclude `is_void=true`

**W6. Downtime event**
1. Supervisor sees a unit stop, opens "Log downtime", picks `category` (breakdown / power_outage / planned_maintenance), `started_at` (defaults to now), `reason_text`
2. On stop ending, supervisor sets `ended_at`. If category=breakdown, the form prompts to create a maintenance `breakdown_log` and links it
3. `unit_shift_state.status` reflects current state (running → down)

**W7. Shift close (every shift)**
1. Supervisor clicks "Close shift" for their unit_shift_state
2. Server aggregates all unvoided ticks since shift_instance.opened_at, grouped by `fg_product`, into `fg_batches` rows
3. Each `fg_batches` row creates a `fg_movements` (qty IN) and updates `fg_inventory`
4. `material_transfers` of type `consumption` created against the unit yard, deducting fed qty (operator entered approximate qty consumed at close)
5. `unit_shift_state.closed_at` = now; once all units in the shift_instance are closed, `shift_instances.closed_at` = now
6. No approval gate. Plant Manager reviews next morning.

**W8. Morning review (Plant Manager, daily)**
1. PM opens "Yesterday's shifts" screen → grid of 9 cards (3 units × 3 shifts) with per-card totals: clean steel kg, downtime min, machine_runs count, recovery % (where computable)
2. PM clicks any card to drill into ticks/downtime; can void/edit anything
3. Recovery anomalies are eyeballed, not auto-flagged

#### 5.A.4 Permissions

| Action | Owner | Plant Manager | Supervisor (own unit) | Supervisor (other unit) | Storekeeper / WB Op | Accountant/HR | Security |
|---|---|---|---|---|---|---|---|
| Read all production data | ✓ | ✓ | ✓ | ✓ | ✓ (read-only) | ✓ (read-only) | × |
| Open / close shift_instance | × | ✓ | ✓ (own unit only) | × | × | × | × |
| Enter tick | × | ✓ | ✓ | × | × | × | × |
| Edit tick (own) | × | ✓ | ✓ | × | × | × | × |
| Edit tick (any) | × | ✓ | × | × | × | × | × |
| Void tick (own) | × | ✓ | ✓ | × | × | × | × |
| Void tick (any) | × | ✓ | × | × | × | × | × |
| Log downtime | × | ✓ | ✓ (own unit) | × | × | × | × |
| Start/stop machine_run | × | ✓ | ✓ (own unit) | × | × | × | × |
| Material transfer (internal) | × | ✓ | × | × | ✓ | × | × |
| Edit masters (units, machines, shifts) | ✓ | ✓ | × | × | × | × | × |
| Edit FG product master | ✓ | ✓ | × | × | × | × | × |
| Configure dashboards/reports | ✓ | ✓ | × | × | × | × | × |

#### 5.A.5 Approvals

**No approvals fire in the Production module in v1.** All actions are role-gated (see §5.A.4). The `approval_engine` is not invoked. This is a deliberate choice — production is high-frequency and approvals would introduce friction. Errors are corrected via edit/void with audit trail.

#### 5.A.6 Reports / views

1. **Owner live dashboard widget** — top-of-screen card: today's CS kg per unit + plant total, today's recovery % per unit + plant total, current operating status per unit. Carbon pellet output separate. Refreshes every 2 hours. Data source: `production_ticks` aggregated by `unit_shift_state` for `date = today`.
2. **Daily shift summary email** — 06:30 cron job (BullMQ in `apps/worker`) after C-shift closes. Per-unit per-shift output, downtime breakdown, total material consumed (from `material_transfers` of type `consumption`), recovery %. HTML email + PDF attachment. Recipients: Owner + Plant Manager (configurable in Admin).
3. **Weekly recovery trend** — on-demand screen. Line chart per unit + plant total, last 8 weeks. Filterable by unit + date range. Data source: `production_recovery_daily` matview aggregated to weeks.
4. **Monthly MIS** — on-demand PDF + Excel export. Per-vendor material consumed (only where lot identity preserved at MASTER), plant-aggregate where not. Clean steel produced per unit. Pellets produced. Downtime hours by category by unit. Auto-archived on 5th of following month to R2.

#### 5.A.7 Architecture-plan diffs (to apply to main plan file)

The following changes supersede entries in `i-am-seeking-to-deep-pine.md`:

- New tables added: `units`, `storage_locations`, `rm_location_balances`, `material_transfers`, `weighbridge_slips`, `unit_shift_state`, `unit_shift_crew`, `bales`. Reserved `shift_anomaly_flags` removed.
- `production_ticks` schema additions: `weighing_point`, `original_weight_kg`, `last_edited_at`, `last_edited_by`, `edit_count`. Existing `fg_grade` kept nullable but unused in v1.
- `machines.type` taxonomy expanded (see §5.A.2). New column `machines.design_rate_tph` (used by Control Room for OEE), `machines.idle_amperage_threshold` (used by Control Room for auto-downtime detection).
- Original tick rule "Never UPDATE a tick's weight — void + insert correction" is **superseded** by edit-in-place with silent audit fields.
- No approval engine usage in Production module (originally implied by general "approvals everywhere" framing).
- No power consumption logging in v1. No fuel logging (all-electric fleet).
- Lot identity ends at master shed; per-lot recovery only when material goes direct truck→unit yard.
- `downtime_events.source` column added: `manual | sensor_auto`. Category `no_feed` exists in enum but is only set by Control Room's auto-downtime worker (not selectable in Production logging UI).
- **IoT / sensor functionality is now Module 6 (Control Room) — see §6.**

---

---

## 6. Control Room — SPEC COMPLETE (session 1)

> Spun out of Production at owner's request: different cadence (continuous), different users (control-room operator), different data shape (time-series). Production logs operating records; Control Room monitors the live system and (eventually) controls it.

### 6.A Control Room — final spec

#### 6.A.1 Summary

A live monitoring console for plant operations, fed by the **existing vendor sensor system** that captures per-machine motor amperage, bearing temperatures, vibration, pressures, and utilization. The vendor pushes batched **JSON files to AWS S3 every minute**, partitioned as `s3://bucket/<YYYY>/<MM>/<DD>/<machine-id>/<HH-MM>.json`.

The ERP **pulls** from S3 (no push from vendor side). A dedicated worker `apps/worker/src/control-room/` polls every 15 minutes, ingests new files, stores raw + 1-min-aggregated readings in **TimescaleDB hypertables** inside the same Postgres cluster, evaluates per-machine thresholds for alerts, auto-creates `downtime_events` in the Production module when a mill idles, and computes shift-level **OEE** (Availability × Performance × Quality, with Quality hardcoded = 1.0 in v1).

The Control Room **UI is a dedicated console** — one large screen layout intended for the actual physical control room. Operator-grade: big charts, color-coded status tiles, active alerts panel, and one-click drill into any machine. **Eventually** the same console will issue control commands (start/stop machines, adjust setpoints) back to the vendor system, but in v1 those buttons exist in disabled state — schema is ready, vendor integration for command-out is Phase 4+.

Alerts surface as in-app notifications on the control room console and the maintenance dashboard (no SMS/WhatsApp in v1; no auto-ticket — maintenance manually converts alerts to `breakdown_logs` if action is needed).

#### 6.A.2 Data owned

**Master (Admin-edited, populated by spreadsheet import):**
```
sensors
  id, machine_id (FK), code (e.g. HM-U1-BTEMP-DE), name, sensor_type (amperage|bearing_temp|vibration|pressure|other),
  unit_of_measure (A | °C | mm/s | bar | %), vendor_s3_tag (the field name in the JSON), is_active

sensor_thresholds
  id, sensor_id (FK), warn_min, warn_max, critical_min, critical_max,
  expected_min, expected_max (informational only), updated_by, updated_at
  -- editable by Plant Manager; audit log captures every change
```

**Time-series (TimescaleDB hypertables — same Postgres cluster, TimescaleDB extension):**
```
sensor_readings_raw           -- one row per reading
  time timestamptz NOT NULL,
  sensor_id uuid NOT NULL,
  value double precision NOT NULL,
  ingest_batch_id uuid        -- which S3 file produced this
  PRIMARY KEY (sensor_id, time)
  hypertable on (time), chunk = 1 day
  compression after 7 days; retention 90 days

sensor_readings_1min          -- continuous aggregate (Timescale-managed)
  bucket timestamptz NOT NULL, sensor_id uuid NOT NULL,
  avg_value, min_value, max_value, sample_count
  retention 2 years
```

**Operational:**
```
sensor_ingest_log
  id, s3_key, file_modified_at, ingested_at, status (processed|failed|skipped),
  rows_inserted, error_message
  -- prevents re-processing same file; failure observability

sensor_alerts
  id, sensor_id, machine_id, severity (warn|critical), started_at, ended_at (null while active),
  triggering_value, threshold_breached (which of warn/critical/expected),
  acknowledged_by, acknowledged_at, notes,
  converted_to_breakdown_log_id (nullable; set if maintenance escalates)

machine_oee_snapshots         -- one per machine per shift, computed at shift close
  id, machine_id, shift_instance_id,
  runtime_min, idle_min, downtime_min,
  availability_pct (runtime/(runtime+downtime)),
  actual_tph, design_tph,
  performance_pct (actual_tph/design_tph, capped at 100),
  quality_pct (= 100 in v1),
  oee_pct (A×P×Q),
  computed_at
```

**Future SCADA control (schema-ready, no execution path in v1):**
```
control_commands
  id, machine_id (FK), command_type (start|stop|setpoint|reset|other),
  parameters jsonb, issued_by (user), issued_at,
  status (pending|sent|acknowledged|executed|failed|cancelled),
  vendor_response jsonb, executed_at,
  -- column reserved for vendor integration; UI buttons render but POST is rejected in v1
```

#### 6.A.3 Workflows

**W-CR.1. Sensor ingest (worker cron, every 15 min)**
1. Worker `apps/worker/src/control-room/s3-poller.ts` runs on cron `*/15 * * * *`
2. Finds last `sensor_ingest_log.file_modified_at` per machine; lists S3 objects with prefix `<YYYY>/<MM>/<DD>/<machine-id>/` modified after that
3. For each new object: download JSON, parse `{sensor_tag → [{ts, value}, ...]}`, resolve each `sensor_tag` to a `sensor_id` (from `sensors.vendor_s3_tag`), bulk-insert into `sensor_readings_raw` with `ingest_batch_id`
4. Inserts `sensor_ingest_log` row (status=processed, rows_inserted=N). On failure: status=failed, error_message captured, retry next cycle
5. TimescaleDB continuous-aggregate policy auto-refreshes `sensor_readings_1min`
6. Compression policy compresses raw chunks older than 7 days
7. Retention policy drops raw chunks older than 90 days; drops 1-min chunks older than 2 years

**W-CR.2. Threshold evaluation (same worker run)**
1. After ingest, for each `sensor_id` with new readings, fetch latest `sensor_thresholds`
2. For each reading outside warn band: if no active `sensor_alerts` (ended_at IS NULL) for this sensor + severity, insert new alert. If active alert exists with lower severity and new reading is critical, escalate: close existing warn alert (set ended_at), open new critical alert
3. For each sensor with active alert and latest readings inside expected band for sustained ≥3 readings (3 min): close alert (set ended_at = last back-to-normal time)
4. New/escalated alerts emit realtime notification to control room console + maintenance dashboard

**W-CR.3. Auto-downtime detection (same worker run; writes into Production module's `downtime_events`)**
1. For each `machines` of type `hammer_mill | shredder | crusher`, compute trailing 15-min average of the `amperage` sensor
2. If avg < `machines.idle_amperage_threshold` for full 15-min window AND no active `downtime_events` for that machine: insert `downtime_events` (in Production module) with `category='no_feed'`, `source='sensor_auto'`, `started_at=window start`, `reported_by=system_user`
3. When amperage returns above threshold for 5 min sustained, auto-close the downtime_event by setting `ended_at`
4. **`no_feed` category exists in `downtime_events.category` enum but is sensor-only.** Production logging UI does not allow manual entry of `no_feed` — only `breakdown | power_outage | planned_maintenance`. This keeps the two modules' responsibilities clean.

**W-CR.4. OEE computation (cron, after each shift close at 14:05 / 22:05 / 06:05)**
1. For each `machines` that has a `design_rate_tph` set:
   - Find all `machine_runs` in the just-closed `shift_instance` (from Production module)
   - Compute `runtime_min` from `machine_runs.started_at/stopped_at` minus any contained `downtime_events`
   - Compute `actual_tph` = (sum of ticks weight where machine_id matches, this shift) / runtime_hours
   - `availability = runtime / (runtime + downtime)`; cap 100%
   - `performance = actual_tph / design_tph`; cap 100%
   - `quality = 1.0` (v1)
   - `oee = A × P × Q`
   - Insert `machine_oee_snapshots` row
2. OEE snapshot shown on Control Room console + Owner dashboard + Plant Manager review screen
3. Machines without `design_rate_tph` are skipped (no OEE shown for that machine in v1; PM can fill in design rate later via Admin UI)

**W-CR.5. Future: control command issue (v1 = UI present, POST rejected)**
1. Control room operator clicks "Stop HM-U1" button
2. Frontend POSTs to `/api/control-room/commands` with `command_type='stop', machine_id=...`
3. **v1 behaviour:** API responds 503 "control commands not yet enabled"; UI shows a tooltip explaining the feature is pending vendor integration
4. **Future behaviour:** API inserts `control_commands` row, forwards to vendor system (gateway/MQTT/REST as vendor supports), polls for ack, updates row status

#### 6.A.4 Permissions

| Action | Owner | Plant Manager | Control Room Operator (new role) | Supervisor | Storekeeper | Accountant/HR | Security |
|---|---|---|---|---|---|---|---|
| View Control Room console | ✓ | ✓ | ✓ | ✓ (read-only) | ✓ (read-only) | × | × |
| Acknowledge/close `sensor_alerts` | × | ✓ | ✓ | × | × | × | × |
| Convert `sensor_alerts` → `breakdown_logs` | × | ✓ | ✓ | × | × | × | × |
| Edit `sensors` master (codes, tags, types) | ✓ | ✓ | × | × | × | × | × |
| Edit `sensor_thresholds` | ✓ | ✓ | × | × | × | × | × |
| Edit `machines.design_rate_tph` / `idle_amperage_threshold` | ✓ | ✓ | × | × | × | × | × |
| View `sensor_ingest_log` (ops health) | ✓ | ✓ | ✓ | × | × | × | × |
| Issue control commands (future) | ✓ | ✓ | ✓ | × | × | × | × |

**New role added:** `CONTROL_ROOM_OPERATOR` — sits between Supervisor and Plant Manager in authority. Owns the live console; can acknowledge alerts and (future) issue commands, but does not manage masters or thresholds.

#### 6.A.5 Approvals

No approvals in Control Room. Threshold changes log to audit_log but don't require approval. (When SCADA control goes live in a future phase, certain command types — e.g., emergency stop reset — may need PM approval; not in v1.)

#### 6.A.6 Reports / views

1. **Control Room console (main screen)** — designed for a wall-mounted display:
   - Top strip: 9 status tiles (3 units × 3 metrics: amperage, bearing temp max, vibration max) with color-coded status (green / yellow / red)
   - Center: 4 large charts cycling through machines or pinned to a selected machine — amperage, bearing temps, vibration, pressures (last 1 hour by default, zoomable to 24h). Threshold bands overlaid (warn=yellow, critical=red)
   - Right panel: active alerts list with severity, machine, time-since-triggered, triggering value; click to acknowledge
   - Bottom strip: current shift's OEE per active machine; updates after each shift close
   - "As of HH:MM" badge prominent — operator never confused about data freshness
   - Refresh aligned with 15-min ingest cycle
2. **Per-machine drill-down** — clicking any machine tile/chart opens a focused page: all sensors for that machine on one screen, recent alerts, current `machine_oee_snapshots` history, link to maintenance tickets
3. **Active alerts panel** (also embedded in Maintenance module home screen) — current open `sensor_alerts` with severity, machine, time-since-triggered, triggering value. Click to acknowledge or escalate to breakdown_log
4. **OEE dashboard** — per-machine, per-unit, plant-total OEE for today / this week / this month. Drill-down breaks OEE into A/P/Q with the underlying numbers. Owner gets the OEE roll-up; PM gets per-machine detail
5. **Sensor ingest health page** — last successful poll time, count of failed ingests, S3 keys that errored. PM / Owner / Control Room Operator only

#### 6.A.7 Bootstrap / setup workflow

Before sensor data flows into the ERP:
1. AWS IAM credentials provisioned and stored as env vars (`AWS_S3_ACCESS_KEY_ID`, `AWS_S3_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET`, `AWS_S3_REGION`) on the worker host
2. TimescaleDB extension enabled in Postgres (`CREATE EXTENSION timescaledb`)
3. Plant Manager imports the sensor inventory spreadsheet (owner provides) — system creates one `sensors` row per spreadsheet row, mapping vendor S3 tag → machine + sensor type + unit
4. PM enters initial thresholds for each sensor (or accepts OEM-recommended defaults if provided in the spreadsheet)
5. PM enters `design_rate_tph` and `idle_amperage_threshold` for each mill / shredder / crusher
6. One sample S3 file inspected by hand to verify JSON schema matches assumed `{sensor_tag → [{ts, value}, ...]}`; adjust adapter if vendor format differs
7. Control Room Operator role created and assigned to control-room staff

#### 6.A.8 Architecture-plan diffs (to apply to main plan file)

- New module: `control-room/` on both api and web sides. Worker dir `apps/worker/src/control-room/`.
- New tables: `sensors`, `sensor_thresholds`, `sensor_readings_raw` (hypertable), `sensor_readings_1min` (continuous aggregate), `sensor_ingest_log`, `sensor_alerts`, `machine_oee_snapshots`, `control_commands` (schema-only in v1).
- New `machines` columns: `design_rate_tph`, `idle_amperage_threshold`.
- New `downtime_events.category` value: `no_feed` (sensor-only). New `downtime_events.source` column: `manual | sensor_auto`. Production logging UI restricted to `manual` source + non-`no_feed` categories.
- **TimescaleDB extension required** in Postgres — Supabase ✓ + Neon ✓ both support it via extension toggle.
- New environment variables: `AWS_S3_ACCESS_KEY_ID`, `AWS_S3_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET`, `AWS_S3_REGION`.
- New role: `CONTROL_ROOM_OPERATOR`.
- **Phasing impact:** Control Room module is part of Phase 2 (alongside Production), not Phase 4. Sensor integration is operational reality, not nice-to-have.

#### 6.A.9 Note on Stores integration (deferred)

Wear-part consumption (hammers, screens, magnet brushes, conveyor belts) is owned by the **Stores module**, not Control Room. Spec for this will be captured when Stores module is detailed. Likely shape: `store_items.is_wear_part`, `store_items.tracked_machine_id`, `wear_part_lifecycles(store_item_id, machine_id, fitted_at, tonnage_at_fit, removed_at, tonnage_at_removal, reason)`. Tonnage-based replacement reminders triggered by `production_ticks` aggregates for the machine. Cross-reference: Stores module spec, future session.

---

### 5.1 Plant layout — captured (session 1)

Earthmet has **three parallel processing units** (Unit 1, Unit 2, Unit 3) plus a **carbon circuit** that consumes the dust from all three. Each unit is independently operable.

**Shared pattern across all units (tearing area):**
- Excavators + JCB backhoes tear bales/lumps of incoming tire wire into smaller pieces
- A feeder backhoe/excavator loads the torn material onto BC1 (Belt Conveyor 1)

**Unit 1 — twin-shredder + parallel hammer mills:**
```
Tearing: 1× JCB backhoe + 1× Tata Hitachi 210 excavator
Feeder:  1× JCB backhoe → BC1
BC1 → Shredder 1 → BC2 → Shredder 2 → BC3
BC3 → (via overband magnet separator on hydraulic feed, controlled by mill ampere reading)
     → 3× vertical hammer mills (parallel, each 110 kW)
Overflow (material not picked by mills) → vibro feeder → magnet drum
   - magnetic frac → recirculated back to Shredder 1 (REWORK LOOP)
   - non-magnetic frac → continues onward
Mill discharge → BC4 → magnet crane (with weigh scale) → 3× baling presses → bales
Dust capture: DC1 (shredders 1+2), DC2 (mills)
```

**Unit 2 — single shredder + single crusher:**
```
Tearing: 2× excavators (Tata Hitachi 110 + 220)
Feeder:  JCB backhoe → BC1
BC1 → Shredder SR220 → BC2 → Crusher (400 kW) → BC3
BC3 → magnet crane (with weigh scale) → 4× baling presses → bales
Dust capture: DC2 (shredder), DC1 (crusher)
```

**Unit 3 — single shredder + single crusher (higher-power):**
```
Tearing: 2× excavators (Tata Hitachi 110 + 110)
Feeder:  Tata Hitachi 80 → BC1
BC1 → Shredder SR220 → BC2 → Crusher (650 kW) → BC3
BC3 → magnet belt separator → 2× big baling presses → bales
Bales lifted by magnet crane with weigh scale (bale weight is the tick)
Dust capture: single combined collector for shredder + crusher
```

**Carbon circuit (separate facility):**
```
Combined dust from all three units' dust collectors
→ magnetic screening (removes residual magnetic material)
→ mixer → pelletizer → carbon pellets
```

### 5.2 Shift structure — captured

Three 8-hour shifts:
- **A** — 06:00 → 14:00
- **B** — 14:00 → 22:00
- **C** — 22:00 → 06:00 (crosses midnight; `date` on shift_instance = the date the shift *started*)

### 5.3 Tick recording mechanic — captured

**Workflow:** Helper at the discharge crane reads the weight off the crane's display → writes on paper → supervisor enters the day's paper log into the desktop ERP later (typically end of shift or hourly). So:
- Tick entry form must allow **backdated `tick_at` timestamps** (not "now")
- Form must support **batch entry** (a stack of paper entries at once, with date/time per row)
- Direct tablet entry by the helper is a Phase 2 upgrade — not v1

**Per-unit ticks:**
- Unit 1: weighing happens at BC4 discharge, before the baling presses
- Unit 2: weighing happens at BC3 discharge, before the baling presses
- Unit 3: weighing happens after baling (the magnet crane lifts whole bales onto trucks — bale weight is the recorded tick)
- Carbon circuit: pellets weighed separately (TBD how)

Note: Units 1 and 2 weigh **loose pre-baled steel**; Unit 3 weighs **finished bales**. This asymmetry matters for FG reconciliation — for Units 1&2 we still need a baling-loss factor or per-bale recount before FG inventory is final.

### 5.4 Multi-output flow — captured

Two distinct production processes, each its own machine_run:
- **Shredding (each of 3 units):** produces clean steel (the magnet output) + dust (the dust-collector output). Steel is logged as ticks; dust is collected continuously from DC1/DC2 and weighed when bagged/transferred.
- **Pelletizing (carbon circuit):** consumes accumulated dust → produces carbon pellets. Its own machine_run, its own ticks.

### 5.5 Schema implications already locked

Architecture revisions vs the original plan:
- New table **`units`** (Admin masters): `id, code (U1/U2/U3/CC), name, plant_id, is_active`. Every `machine`, `machine_run`, `production_tick`, `fg_batch` carries `unit_id` so per-unit reporting is direct.
- `machines.type` taxonomy expanded: `excavator | backhoe | conveyor | shredder | crusher | hammer_mill | magnet_overband | magnet_drum | magnet_belt | magnet_crane | vibro_feeder | dust_collector | baling_press | mixer | pelletizer`. Each carries `unit_id`, `motor_kw`, `make_model`, `serial_no`.
- `production_ticks.weighing_point` enum: `pre_bale | post_bale | pellet` (Unit 1+2 = pre_bale, Unit 3 = post_bale, carbon circuit = pellet).
- `production_ticks.entered_by_supervisor_at` separate from `tick_at` so the lag between weighing and entry is visible.
- `material_rework` mini-table for Unit 1's recirculation loop (magnetic frac from drum back to Shredder 1): `at, qty_kg, unit_id` so it doesn't inflate raw-material consumption.
- `bales` table because bales are the FG unit of count, not just kg: `id, bale_no, unit_id, shift_instance_id, machine_run_id, weight_kg, baled_at, status (in_yard | dispatched), dispatch_id`.

### 5.6 Operation pattern — captured

- **All 3 units run simultaneously, each with its own crew per shift.** Three machine_runs open per shift, three supervisor sign-offs at close. A `shift_instance` row exists per `(plant, date, shift)`; per-unit operating state lives on a child `unit_shift_state` row (`shift_instance_id, unit_id, status, supervisor_id, crew_count`).
- A unit can still be **idle** (no feed / breakdown / no manpower) — `unit_shift_state.status` ∈ `running | idle | down`. Idle/down ≠ no row; we still record why.

### 5.7 Yards and storage — captured (this changes the data model significantly)

There are **multiple raw-material storage locations**, not one yard:

- **Master storage shed** — incoming trucks default here. Feeds the three unit yards.
- **Unit 1 yard** — adjacent to Unit 1's tearing/feeding area.
- **Unit 2 yard** — adjacent to Unit 2.
- **Unit 3 yard** — adjacent to Unit 3.
- **Carbon-circuit input area** — dust accumulates here (unweighed in v1).

Schema implication — new tables:

```
storage_locations
  id, code (MASTER | YARD_U1 | YARD_U2 | YARD_U3 | CARBON_IN | FG_STEEL | FG_PELLET),
  name, type (rm | wip | fg | byproduct), unit_id (nullable), plant_id, is_active

rm_location_balances
  storage_location_id, lot_id, qty_kg              -- current balance of a lot at a location
  (composite PK on storage_location_id + lot_id)

material_transfers
  id, transfer_no, transfer_type (vendor_inward | internal | rework_recirc),
  from_location_id (nullable for vendor_inward),
  to_location_id,
  lot_id, qty_kg, at, performed_by, machine_run_id (nullable; set when feed→processing),
  notes
```

- **Vendor inward** → creates a `material_transfers` row with `from_location_id = NULL` (external) and `to_location_id = MASTER` (or directly a unit yard if operator routes it there).
- **Master shed → unit yard** → internal transfer.
- **Unit yard → machine_run** → consumption transfer; updates `rm_lots.qty_consumed_kg` and the unit yard's balance.
- **Unit 1 overflow magnet drum recirculation** → `transfer_type = rework_recirc`, internal to Unit 1; tracked but excluded from "fresh feed" denominator of recovery.

A lot can be **split** across multiple locations. `rm_location_balances` is the source of truth for "how much of LOT-...0042 is sitting at Unit 2 yard right now."

### 5.8 Bale tracking — captured

- **Unit 1 & 2:** ticks record **loose pre-bale steel weight** at the magnet crane (BC4 discharge / BC3 discharge). Bales formed afterward are not individually weighed in v1.
- **Unit 3:** ticks record **bale weight** (the magnet crane lifts whole bales onto trucks; that lift is the tick).
- **Future provision:** bale counters at each baling press will emit a count per bale. Schema must accept per-bale events when sensors come online, but they're optional in v1.

Schema:

```
bales
  id, bale_no (BALE-202605-0001 — globally unique),
  baling_press_machine_id, unit_id, shift_instance_id,
  weight_kg (nullable when unweighed, e.g. Unit 1&2 bales),
  baled_at, status (in_yard | dispatched | scrapped),
  dispatch_id (nullable), bale_counter_source (manual | press_counter)

production_ticks.weighing_point ∈ pre_bale | post_bale | pellet
  -- determines whether the tick weight is loose steel (Unit 1+2) or bale weight (Unit 3)
```

- Unit 1+2 ticks: one tick per crane-lift, no `bale_id` link.
- Unit 3 ticks: one tick per bale lift; if a `bale_id` is known (from a press counter), link it.
- A bale-counter device emits a new `bales` row with `weight_kg = NULL` and `bale_counter_source = press_counter`; the supervisor can match it to a tick later for reconciliation.

### 5.9 Dust / carbon circuit — captured

- **Dust is not weighed in v1.** Carbon-circuit input is treated as a void.
- Only **pellet output** is logged (own machine_run for the pelletizer; ticks at pellet output).
- Pellet recovery % cannot be computed in v1. Acknowledged limitation.
- Schema reserves `weighing_point = 'pellet'` and a `carbon_circuit` unit (code `CC`) for the pelletizer's machine_runs.
- Future: a "dust transfer" `material_transfers` row from each DC collection event → CARBON_IN. Schema is ready; UI/discipline is not.

### 5.10 Truck routing & internal movement — captured

- **Vendor truck destinations:** discharge can be at the **master shed** OR **directly at a unit yard**, decided by storekeeper/operator based on current inventory levels. Gate-entry UI must let the operator pick destination (MASTER / YARD_U1 / YARD_U2 / YARD_U3).
- **Internal transfers go over the weighbridge.** The same weighbridge serves three purposes: vendor IN, internal transfer (master ↔ unit yards), and FG dispatch OUT. Schema implication: `weighbridge_slips` table is a shared resource referenced by `rm_inwards`, `material_transfers`, and `dispatches`. Slip allocation is gap-free per day via `number_series`.
- **Lot identity ends at the master shed.** `rm_location_balances` tracks **by lot** only for `MASTER` (and direct-to-yard inwards retain lot until consumed). For YARD_U1/U2/U3, balance is a single kg figure with no lot dimension. Per-lot recovery analysis is therefore only possible for vendor→unit-direct material; master→unit material loses lot attribution at the transfer.

Revised schema:

```
weighbridge_slips
  id, slip_no (gap-free per day, e.g. WB-20260525-0042),
  weighbridge_id (we have one), direction (in | out | internal),
  vehicle_no, gross_kg, tare_kg, net_kg, gross_at, tare_at,
  operator_id, source ('manual' | 'rs232' later), is_voided, void_reason

rm_location_balances
  storage_location_id NOT NULL,
  lot_id NULL,                          -- nullable for unit yards (lot identity lost)
  qty_kg numeric(12,3) NOT NULL,
  UNIQUE (storage_location_id, lot_id)  -- (storage_location_id, NULL) row also unique
```

### 5.11 Output grade — captured

- **Single grade only in v1.** "Clean steel" is one product code; no A/B/C distinction. `production_ticks.fg_grade` kept as nullable column for future, but unused in v1.
- Carbon pellets also single grade in v1.
- Vendor-side `rm_quality_checks.grade_assigned` still exists (input quality DOES vary) but doesn't propagate to output.
- Implication: `fg_inventory` is keyed on `(fg_product_id, location_id)` only; no grade dimension.

### 5.12 Downtime — captured

Selectable downtime categories in v1:
- `breakdown` — mechanical/electrical failure (auto-links to a maintenance `breakdown_log`)
- `power_outage` — external grid/transformer/generator issue (typically affects multiple units)
- `planned_maintenance` — PM, changeover, blade swap, shift handover

Not in v1: `no_feed` — yards are managed well enough that feed-starvation isn't material; revisit if it becomes one.

`downtime_events` table: `id, unit_id, machine_id (nullable), shift_instance_id, started_at, ended_at, category, reason_text, linked_breakdown_id, reported_by`.

### 5.13 Power consumption — captured

**Not tracked operationally in v1.** Electricity cost flows through the monthly utility bill, recorded as an `expense` row. No `power_readings` table. kWh/tonne is not computable in v1; revisit in Phase 4 if sub-metering is installed.

### 5.14 Manpower per shift per unit — captured

Fixed crew per unit per shift, declared by roster:
- `unit_shift_state.supervisor_id` — the supervisor for that unit on that shift
- `unit_shift_crew(unit_shift_state_id, employee_id, role)` — helpers assigned (one row per helper)

Roster is the default (HR module owns the master roster). Actual attendance still comes from `attendance` records — payroll uses attendance, not roster, but the roster drives the default and per-unit cost allocation.

### 5.15 Live visibility — captured

**Two-hour cadence.** Supervisor commits the paper log to the desktop every 2 hours during their shift. Dashboards display data with an explicit "as of HH:MM" badge so the lag is visible. Owner sees rolling 2-hour snapshots rather than true real-time.

Implication: the tick-entry UI must surface the "last committed at" timestamp per unit so the next supervisor entry is unambiguous about what time range it covers.

### 5.16 Rework loop — captured

**Not tracked.** Recovery % = clean steel out / lot weight consumed, accepting the small double-count noise from Unit 1's recirculation. No `rework_recirc` transfer type in v1. Schema column reserved for future, not exposed in UI.

### 5.17 Fuel — captured

**All material-handling equipment is electric.** No excavator/JCB/crane runs on diesel. No `fuel_logs` table. Electricity cost lives in monthly utility expense as already captured in §5.13.

### 5.18 Tick error correction — captured (with caveat)

**Edit-in-place.** Supervisor can update `weight_kg`, `tick_at`, and `fg_product` on a tick they entered. **Overrides the earlier architecture-plan decision** that said "never UPDATE a tick."

Mitigation (silent audit, no extra discipline):
```
production_ticks adds:
  original_weight_kg numeric(10,3)  -- captured on first insert, never changed after
  last_edited_at     timestamptz    -- null if never edited
  last_edited_by     uuid FK users  -- null if never edited
  edit_count         int default 0  -- increments on each edit
```

Voiding (full removal) still uses `is_void` + `void_reason` + `void_by` from the original design. Edit is for typos; void is for "this tick should never have existed."

**Architecture-plan addendum required:** the line "Never UPDATE a tick's weight — void + insert correction" in `i-am-seeking-to-deep-pine.md` is superseded by this section. Will update the main plan file at end of session.

### 5.19 Shift-close gating — captured

**No approval at shift close.** Supervisor closes the shift; `fg_batches` post to inventory immediately. Plant Manager reviews next morning via an **anomaly-review queue**:

- Shifts where recovery % falls outside an expected band (per unit) appear in the queue automatically.
- Shifts with downtime > X% of shift duration appear too.
- Plant Manager can void/correct after the fact via the standard edit flow (which now logs an `edit_count`).
- The anomaly thresholds are configurable in Admin (per unit + per metric).

Schema: `shift_anomaly_flags(shift_instance_id, unit_id, metric, observed_value, threshold, severity, reviewed_by, reviewed_at, action_taken)`.

### 5.20 Anomaly review — captured

**No auto-flagging in v1.** Plant Manager walks through every shift each morning manually. The "anomaly review queue" feature is dropped; replaced with a simple **"yesterday's shifts" review screen** showing all 9 (3 units × 3 shifts) shift summaries side by side, with one-click drill into ticks/downtime per shift.

Schema simplification: `shift_anomaly_flags` table is **removed** from §5.19. No anomaly threshold config in Admin. (Can be added later if PM's manual review becomes a bottleneck.)

### 5.21 Bale-counter (future hardware) — captured

When a baling-press counter sensor is eventually installed at each press, it emits:
- **Just a count: +1 per bale completed, with timestamp.** No weight.
- Schema: `bales` rows inserted with `weight_kg = NULL`, `bale_counter_source = 'press_counter'`, `baling_press_machine_id`, `baled_at`.
- Supervisor manually matches the count to ticks for reconciliation. The system can compute "bales counted today vs ticks logged today" as a sanity check.
- Sensor integration is Phase 4 hardening; schema is ready in v1.

### 5.22 Reports — captured

Production module ships with four reports/views from day one:

1. **Owner live dashboard widget** — top-of-screen card showing: today's clean-steel kg per unit + plant total, today's recovery % per unit + plant total, current operating status per unit (running / idle / down with category). Refreshes every 2 hours (aligned with supervisor batch entry). Carbon pellets shown separately.
2. **Daily shift summary email** — auto-sent at 06:30 after C-shift closes. To Owner + Plant Manager. Includes: per-unit per-shift output, downtime breakdown by category, total material consumed, recovery % per unit and plant. Format: HTML email with PDF attachment. Implemented as a BullMQ cron job in `apps/worker`.
3. **Weekly recovery trend** — line chart per unit + plant total, last 8 weeks rolling. On-demand screen, filterable by unit and date range. Implemented via `production_recovery_daily` matview aggregated to weeks.
4. **Monthly MIS** — exportable PDF + Excel. Includes: material consumed (per vendor where lot identity preserved at master shed, plant-aggregate where not), clean steel produced per unit, pellets produced (from carbon circuit), downtime hours by category by unit. Run on demand for any month; auto-archived on the 5th of the following month.

### 5.23 Still to capture (one more question)

- Permissions matrix — who in your organization can do what (re-asking with concrete actions)

---

---

## 11. Maintenance — spec in progress (session 2)

### 11.1 Scope

Maintenance owns the repair-and-keep-running side of the plant: breakdown tickets (unplanned), preventive maintenance (planned), spare-part consumption (writes through to Stores), labour tracking on repairs, and external vendor service orders. Receives alert escalations from Control Room. Writes downtime events into the Production module when a repair causes a stoppage.

### 11.2 Pre-locked cross-module relationships

Captured already during Production + Control Room sessions:

- **From Control Room:** `sensor_alerts.converted_to_breakdown_log_id` — when maintenance team converts an in-app alert into a formal ticket, this FK is set.
- **From Production:** `downtime_events.linked_breakdown_id` — when a downtime event is caused by a breakdown, this links to the maintenance ticket. `downtime_events.category='breakdown'` is the trigger.
- **To Stores:** spare parts consumed during repairs decrement `store_items` stock via `store_transactions`. Wear-part lifecycle (hammers, screens, belts, magnet brushes) co-owned with Stores — Stores owns the part master + tonnage-trigger; Maintenance owns the fitting/removal events.
- **From the old Store Module prototype:** the seven `store_repair_*` tables in `C:\Users\HP\Desktop\Claude\Store Module\supabase\schema.sql` are conceptually Maintenance-domain and will move from `stores/` to `maintenance/` (renamed to drop the `store_` prefix).

### 11.3 Team structure — captured

- **In-house team during day shift only; night/weekend = on-call.**
- Maintenance employees flagged in HR via `employees.department='maintenance'`.
- Per-employee `is_on_call_eligible` boolean.
- `maintenance_on_call_roster(date_range, employee_id, phone, is_primary)` — who's on call each night/weekend; primary vs secondary.
- When a breakdown is logged outside day-shift hours, UI surfaces the current on-call contact (phone) prominently. Ticket can be created with status `pending_callout` and stays there until the on-call person arrives and clicks "On site, taking up work."

### 11.4 PM trigger model — captured

- **Calendar + Sensor triggers in v1.** Usage/tonnage triggers explicitly out of scope (calendar approximates throughput cycles well enough at current plant rhythm).
- `pm_schedules` table supports both trigger kinds via a `trigger_kind` enum:
  - `calendar` — uses `frequency_days`, `last_done_on`, `next_due_on`
  - `sensor` — uses `sensor_id` + `condition` (JSONB: e.g., `{"metric":"rolling_avg","sensor_id":...,"window_days":7,"operator":">","threshold":3.5}`)
- A PM job can have multiple trigger rows in `pm_schedule_triggers(pm_schedule_id, trigger_kind, params)`. Job fires when any trigger condition is met (whichever comes first).
- Sensor-driven evaluation runs in the same Control Room worker cycle (every 15 min). When a sensor trigger fires, a `pm_due` row is created and surfaces in the maintenance work queue.

### 11.5 Breakdown workflow — captured

Most general design: three entry paths, configurable status transitions.

- **`breakdown_logs.source` enum:** `manual_supervisor | alert_conversion | manual_maintenance`
  - `manual_supervisor` — production supervisor reports via UI
  - `alert_conversion` — converted from a `sensor_alerts` (FK back to alert)
  - `manual_maintenance` — maintenance team logs a ticket they discovered themselves
- **`breakdown_logs.status` enum:** `open | acknowledged | in_progress | awaiting_confirmation | closed | cancelled`
- **Transitions allowed per source** (UI guides, server enforces):
  - Supervisor-source: open → acknowledged → in_progress → awaiting_confirmation → closed (full 5-step)
  - Alert-source: open → in_progress → closed (skip acknowledgment; alert is the implicit acknowledgment)
  - Maintenance-self-logged: open → in_progress → closed (no supervisor confirmation needed)
  - Any source can be cancelled from open or acknowledged states
- Each transition logs `actor_user_id`, `at`, `note` to `breakdown_log_transitions`.

### 11.6 External vendors — captured

- **Lightweight only.** No vendor master, no service orders, no AMC tracking in v1.
- `breakdown_logs` carries: `vendor_called` boolean, `vendor_name` (free-text), `vendor_contact` (phone/email free-text), `vendor_invoice_amount` (numeric, nullable), `vendor_invoice_attachment_key` (R2 file ref, nullable), `vendor_note` (text)
- If vendor spend grows over time, a dedicated vendor management sub-module can be added without breaking the data model (free-text name becomes the bootstrap data for a future master).

### 11.7 Spare-parts consumption — captured

**Storekeeper-issued model.**
- Mechanic walks to Stores with the breakdown ticket number; says "issue 2 of HM-HAMMER-A against BR-2026-0123."
- Storekeeper records issue against the ticket: creates `store_transactions` row (issue) + a linking `breakdown_log_parts` row.
- Stock decrements in real time as parts leave Stores.
- Mechanic doesn't directly touch stock numbers — clean separation of duties.

```
breakdown_log_parts
  id, breakdown_log_id (FK), store_item_id (FK), qty,
  issued_by_storekeeper_id (FK users), store_transaction_id (FK), at
```

### 11.8 Labour tracking — captured

**No labour tracking in v1.** Schema: `breakdown_logs.closed_by_mechanic_id` only. No per-mechanic hours. Cost-per-repair calculation = parts + vendor only (no labour figure). Reports flag this as "labour cost not included in v1." Can add labour tracking later via a `breakdown_log_labour` table without touching existing flow.

### 11.9 Repair QC / sign-off — captured

**Mechanic-lead QC checklist required before close** (replaces the supervisor-confirmation step from §11.5's earlier draft).

- `qc_checklist_templates(id, machine_type, items jsonb [array of {label, type:bool|measure, expected_value?}], is_active)` — Admin-edited; one template per machine type
- `breakdown_log_qc(breakdown_log_id PK, lead_mechanic_id, completed_at, results jsonb)` — captures the lead's tick-through of each checklist item
- Status flow update: `awaiting_confirmation` now means "awaiting QC checklist completion" — applies to **all** ticket sources, not just supervisor-source. Updated transitions:
  - All sources: `... → in_progress → awaiting_confirmation (lead completes QC) → closed`
- If a unit's supervisor disputes that the machine is fixed after close, they raise a **new** ticket linked via `breakdown_logs.linked_parent_id` (recurrence tracking). This data feeds MTBF correctly.

### 11.10 KPIs and reports — captured

All four wanted:

- **MTBF per machine** — `AVG(time_between_consecutive_breakdown_logs WHERE machine_id = ?, status='closed', not cancelled)`. Excludes linked-recurrence children (they count toward the parent's failure event for MTBF integrity).
- **MTTR per machine** — `AVG(closed_at - opened_at WHERE machine_id = ?, status='closed')`. Excludes time spent in `pending_callout` from the numerator (optional toggle: include/exclude callout wait).
- **Maintenance cost per machine per month** — sum of `breakdown_log_parts` (`qty × store_items.last_cost`) + `breakdown_logs.vendor_invoice_amount`, grouped by `machine_id` and month. **Reports header explicitly notes labour cost not included in v1.**
- **PM compliance dashboard** — for each machine: PM jobs due in window, PM jobs done, PM jobs overdue. Green (>90% done on time), Yellow (70–90%), Red (<70%). Drill into per-job history.

Implementation note: MTBF/MTTR/cost roll-ups computed nightly into `machine_maintenance_monthly(machine_id, month, mtbf_days, mttr_hours, parts_cost, vendor_cost, total_cost, breakdown_count, pm_done, pm_overdue)` to keep dashboard reads fast.

### 11.11 Notifications — captured

Three notification events in v1:

| Event | Recipients | Channel |
|---|---|---|
| New breakdown ticket opened | On-call/duty mechanic (always); Plant Manager (if opened outside day-shift hours) | In-app + on-call phone prominently displayed on ticket |
| Sensor alert converted to breakdown_log | Entire maintenance team | In-app, original alert context attached |
| PM job becoming due / overdue | Maintenance Lead + Plant Manager | In-app + email digest (3 days before due / on due / 3 days after overdue) |

**Not implemented in v1:** SLA-based escalation (ticket sitting in 'open' too long). Can be added later if response-time becomes a problem.

### 11.12 Approvals — captured

**No approvals fire in Maintenance.** Mechanics, lead, storekeeper all have full operational autonomy. Trust + comprehensive audit log are the controls. The cross-cutting `approval_engine` is not invoked for any maintenance flow in v1.

### 11.13 Permissions — captured (locked from preview)

Two new roles introduced — must be created in Admin module spec:
- `MAINTENANCE_LEAD` — supervises the mechanic team, owns QC checklist sign-off
- `MAINTENANCE_MECHANIC` — does the actual repair work

Full matrix:

| Action | Owner | Plant Manager | Maint Lead | Maint Mechanic | Prod Supervisor | Control Room Op | Storekeeper | Others |
|---|---|---|---|---|---|---|---|---|
| Read all maintenance data | ✓ | ✓ | ✓ | ✓ (own tickets) | ✓ (own raised) | ✓ | × | × (HR/Acct read-only on cost reports) |
| Raise breakdown ticket | × | ✓ | ✓ | ✓ | ✓ (for own unit) | via alert conversion | × | × |
| Acknowledge ticket | × | ✓ | ✓ | ✓ | × | × | × | × |
| Transition ticket through statuses | × | ✓ | ✓ | ✓ (own assigned) | × | × | × | × |
| Cancel ticket | × | ✓ | ✓ | × | × | × | × | × |
| Complete QC checklist | × | ✓ | ✓ | × | × | × | × | × |
| Close ticket | × | ✓ | ✓ (after QC) | × | × | × | × | × |
| Issue parts against ticket | × | × | × | × | × | × | ✓ | × |
| Edit PM schedules | × | ✓ | × | × | × | × | × | × |
| Edit QC checklist templates | × | ✓ | × | × | × | × | × | × |
| View MTBF/MTTR/cost reports | ✓ | ✓ | ✓ | × | × | × | × | × |
| View PM compliance dashboard | ✓ | ✓ | ✓ | ✓ | × | × | × | × |
| Convert sensor_alert → breakdown_log | × | ✓ | ✓ | × | × | ✓ | × | × |
| Confirm machine-back-to-normal (post-close) | × | × | × | × | ✓ (own unit) | × | × | × |
| Dispute resolution (raise linked recurrence ticket) | × | ✓ | ✓ | × | ✓ (own unit) | × | × | × |

### 11.14 Wear-part lifecycle — captured (Maintenance ↔ Stores boundary)

**Key insight from owner:** wear-part replacement can happen during *any* type of maintenance — PM jobs, breakdown repairs, or stand-alone proactive swaps.

Design: **`wear_part_lifecycles` lives in Stores** (canonical lifecycle record), populated by Maintenance via a service call whenever a fitting or removal occurs.

```
-- in stores module
wear_part_lifecycles
  id, store_item_id (FK store_items, where is_wear_part=true), machine_id (FK),
  fitted_at, fitted_by (user),
  fitted_via_event_type ('pm_event' | 'breakdown_log' | 'standalone'),
  fitted_via_event_id (uuid; polymorphic FK to the source event),
  removed_at (nullable), removed_by (nullable),
  removed_via_event_type, removed_via_event_id,
  reason_for_removal ('worn_out' | 'failure' | 'preventive_swap' | 'damage' | 'other' | NULL while in service),
  service_start_tonnage (snapshot of cumulative machine tonnage at fit-time),
  service_end_tonnage (nullable; snapshot at removal),
  notes
```

**Flow:**
- Maintenance event (PM event OR breakdown_log) records part-change action via the Stores API: `POST /api/stores/wear-parts/fit` and `/remove`
- Stores creates/updates the lifecycle row; returns the lifecycle_id back to Maintenance for cross-reference
- For analytics: `service_days = removed_at - fitted_at`; `service_tonnage = service_end_tonnage - service_start_tonnage`
- Reports (lived in Stores): average part life by machine type, replacement frequency, anomaly detection (a part wearing out unusually fast)

This will be detailed further in the Stores module spec; noting here for cross-module clarity.

---

### 11.A Maintenance — final spec

> **Section 11.A below is the canonical spec.** Sections 11.1–11.14 above are the Q&A reasoning trail; refer to them only if 11.A is ambiguous.

#### 11.A.1 Summary

Maintenance owns repair workflows (breakdown tickets), preventive maintenance (calendar + sensor-triggered), spare-parts consumption (storekeeper-issued against ticket numbers), and post-repair QC checklists. Receives alert escalations from Control Room. Writes downtime events into Production when a repair causes a stoppage. Wear-part lifecycle co-owned with Stores (Stores owns the lifecycle table; Maintenance writes events through it).

In-house team only during day shift; on-call roster covers nights/weekends. No labour-hours tracking in v1 (cost-per-repair = parts + vendor only). No approval flows in Maintenance — operational autonomy with full audit. Vendor usage is lightweight (free-text + invoice attachment, no vendor master).

#### 11.A.2 Data owned

```
-- Masters (Admin-edited, populated at setup)
qc_checklist_templates(id, machine_type, items jsonb, is_active)
pm_schedules(id, machine_id, task_name, trigger_kind ENUM('calendar'|'sensor'),
             frequency_days, last_done_on, next_due_on,
             sensor_id (nullable), sensor_condition jsonb (nullable),
             checklist_template_id, is_active)
pm_schedule_triggers(id, pm_schedule_id, trigger_kind, params jsonb)
  -- supports multiple triggers per schedule; job fires when any trigger met

-- Operational
breakdown_logs(id, log_no, machine_id, unit_id, plant_id,
               source ENUM('manual_supervisor'|'alert_conversion'|'manual_maintenance'),
               source_alert_id (nullable FK sensor_alerts),
               raised_by, raised_at,
               status ENUM('pending_callout'|'open'|'acknowledged'|'in_progress'|'awaiting_confirmation'|'closed'|'cancelled'),
               assigned_mechanic_id, assigned_at,
               severity ENUM('low'|'medium'|'high'|'critical'),
               description, root_cause, corrective_action,
               vendor_called bool, vendor_name, vendor_contact,
               vendor_invoice_amount numeric(12,2), vendor_invoice_attachment_key, vendor_note,
               linked_parent_id (nullable FK breakdown_logs — for recurrence),
               linked_downtime_event_id (nullable FK production.downtime_events),
               closed_by_mechanic_id, closed_at,
               cancelled_by, cancelled_at, cancel_reason)

breakdown_log_transitions(id, breakdown_log_id, from_status, to_status, actor_user_id, at, note)
breakdown_log_parts(id, breakdown_log_id, store_item_id, qty,
                    issued_by_storekeeper_id, store_transaction_id, at)
breakdown_log_qc(breakdown_log_id PK, lead_mechanic_id, completed_at, results jsonb, template_id)

pm_due_queue(id, pm_schedule_id, machine_id, due_at, due_reason ENUM('calendar'|'sensor'),
             status ENUM('pending'|'in_progress'|'done'|'skipped'|'overdue'),
             assigned_to, started_at, done_at, skipped_reason)

pm_events(id, pm_due_queue_id (FK), pm_schedule_id, machine_id, done_at, done_by,
          notes, checklist_results jsonb, downtime_event_id (nullable),
          parts_consumed_summary jsonb)
  -- parts consumed go through the same breakdown_log_parts pattern but linked to pm_event_id

pm_event_parts(id, pm_event_id, store_item_id, qty,
               issued_by_storekeeper_id, store_transaction_id, at)

maintenance_on_call_roster(id, employee_id, phone, start_at, end_at, is_primary)

-- Aggregates (refreshed nightly)
machine_maintenance_monthly(machine_id, month, mtbf_days, mttr_hours,
                            parts_cost, vendor_cost, total_cost,
                            breakdown_count, pm_done, pm_overdue, computed_at)
```

#### 11.A.3 Workflows

**W-M.1. Breakdown ticket — supervisor-source**
1. Production supervisor sees machine fault, opens "Raise breakdown" UI from Production console
2. Fills: machine_id (pre-filtered to own unit), severity, description
3. Server creates `breakdown_logs` row (status='open' or 'pending_callout' if outside day-shift); concurrently writes `downtime_events` (Production) with `category='breakdown'`, links via `linked_downtime_event_id`
4. Notification fires to on-call mechanic + PM (if night/weekend)
5. Mechanic clicks "Acknowledge" → status='acknowledged'
6. Mechanic clicks "Start work" → status='in_progress'
7. Mechanic requests parts at Stores; storekeeper issues parts against this ticket (W-M.4)
8. Mechanic completes repair, clicks "Ready for QC"
9. Lead opens QC checklist (template fetched per machine_type), ticks/measures each item
10. On complete checklist with all items passing: status='closed'; downtime_event auto-closed (ended_at = now)
11. Notification to original supervisor: "Your ticket BR-2026-0123 is closed"
12. Supervisor optionally raises a linked recurrence ticket if machine breaks again ('Dispute resolution' permission); new ticket carries `linked_parent_id` for MTBF integrity

**W-M.2. Breakdown ticket — alert-conversion**
1. Control Room Operator on console sees a critical `sensor_alerts`, clicks "Convert to breakdown ticket"
2. Form prefilled from alert (machine_id, severity from alert severity, description = "Sensor alert: <metric> = <value> (threshold: <warn/critical>)")
3. Server creates `breakdown_logs` with `source='alert_conversion'`, `source_alert_id=<alert_id>`; sets `sensor_alerts.converted_to_breakdown_log_id`
4. Skips 'acknowledged' status — alert IS the acknowledgment; goes directly to 'open' → 'in_progress' on mechanic pickup
5. Otherwise follows W-M.1 from step 7

**W-M.3. Breakdown ticket — maintenance-self-logged**
1. Maint mechanic/lead discovers a fault during routine work, opens "Log breakdown"
2. Same form as supervisor flow; `source='manual_maintenance'`, status='in_progress' directly (no ack step)
3. Otherwise follows W-M.1 from step 7

**W-M.4. Spare-parts issue against a ticket**
1. Mechanic walks to Stores with ticket number
2. Storekeeper opens Stores → "Issue parts", enters ticket number BR-2026-0123
3. Storekeeper adds line items: store_item_id, qty (validated against on-hand stock)
4. On submit: one `store_transactions` row per line (type='issue'), and one `breakdown_log_parts` row per line linking the two
5. Stock decremented immediately; cost computed via `store_items.last_cost`
6. Ticket UI shows running parts cost as items are added

**W-M.5. PM job — calendar trigger**
1. Cron job daily at 00:30: for each active `pm_schedules` with `trigger_kind='calendar'`, check if `next_due_on <= today + advance_window`
2. If due, create `pm_due_queue` row (status='pending', due_reason='calendar')
3. 3 days before next_due_on: notify Maint Lead + PM (advisory)
4. On next_due_on: notify again (warning)
5. 3 days after if still pending: notify again (overdue), set queue.status='overdue'
6. Maint Lead opens PM queue, assigns mechanic, clicks "Start" → pm_due_queue.status='in_progress'
7. Mechanic does work; consumed parts via storekeeper (W-M.4 pattern but linked to `pm_event` instead)
8. On complete: lead fills checklist (`pm_events.checklist_results`); creates `pm_events` row; pm_schedules.last_done_on=today, recomputes next_due_on
9. pm_due_queue.status='done'

**W-M.6. PM job — sensor trigger**
1. In the Control Room worker's 15-min cycle (W-CR.2 extension): for each active `pm_schedules` with `trigger_kind='sensor'`, evaluate `sensor_condition` against `sensor_readings_1min`
2. If condition satisfied (e.g., 7-day rolling avg of vibration > threshold) AND no pending pm_due_queue row exists for this schedule: insert `pm_due_queue` with `due_reason='sensor'`, `due_at=now`
3. Notify Maint Lead + PM
4. Otherwise follows W-M.5 from step 6

**W-M.7. Wear-part fitting (during PM or breakdown)**
1. As part of W-M.1, W-M.2, W-M.3, or W-M.5: mechanic indicates a wear-part was fitted/removed
2. Maintenance UI calls Stores API `POST /api/stores/wear-parts/fit` with: store_item_id, machine_id, source event (pm_event_id OR breakdown_log_id), fitted_by, notes
3. Stores creates `wear_part_lifecycles` row, captures `service_start_tonnage` (cumulative tonnage processed by the machine to date from `production_ticks`), returns lifecycle_id
4. On removal (next fit): `POST /api/stores/wear-parts/remove` with lifecycle_id, removed_by, reason
5. Stores updates row, captures `service_end_tonnage`, computes `service_days` and `service_tonnage_during_service`

#### 11.A.4 Permissions

See §11.13 (full matrix). Two new roles: `MAINTENANCE_LEAD`, `MAINTENANCE_MECHANIC`. Lead has QC sign-off authority; mechanic does the work but cannot close tickets.

#### 11.A.5 Approvals

None. Trust + audit.

#### 11.A.6 Reports / views

1. **Maintenance work queue** — home screen for Maint Lead + Mechanics. Lists: open tickets (sorted by severity then opened_at), pending PM jobs (sorted by due_at), overdue PM jobs (red banner).
2. **Per-machine maintenance history** — for any selected machine: breakdown history table with MTBF/MTTR running averages, PM compliance chart (last 12 months), wear-part lifecycle (from Stores) showing all fits/removals.
3. **MTBF/MTTR dashboard** — plant-wide, per-unit, per-machine. Rolling 90-day windows. Owner + PM + Lead.
4. **Maintenance cost dashboard** — monthly per machine: parts cost + vendor cost = total. Header note: "Labour cost not included in v1." Owner + PM + Lead.
5. **PM compliance dashboard** — per machine traffic-light (green >90% on-time, yellow 70–90%, red <70%). Drill-down per PM schedule. Owner + PM + Lead.
6. **Active alerts panel** (also embedded in Control Room) — shared widget showing open sensor_alerts with one-click escalation to breakdown_log.

#### 11.A.7 Architecture-plan diffs (to apply to main plan file)

- Module renamed/scoped: `maintenance/` owns breakdown tickets, PM, post-repair QC. Wear-part lifecycle lives in Stores (cross-module).
- Tables: see §11.A.2 list above (`qc_checklist_templates`, `pm_schedules`, `pm_schedule_triggers`, `breakdown_logs`, `breakdown_log_transitions`, `breakdown_log_parts`, `breakdown_log_qc`, `pm_due_queue`, `pm_events`, `pm_event_parts`, `maintenance_on_call_roster`, `machine_maintenance_monthly`).
- The 7 prototype `store_repair_*` tables in `C:\Users\HP\Desktop\Claude\Store Module\supabase\schema.sql` are **superseded** by this design — port relevant fields, drop the rest.
- New roles for Admin: `MAINTENANCE_LEAD`, `MAINTENANCE_MECHANIC`.
- `employees` gets fields: `is_on_call_eligible` (bool), `on_call_phone` (text — may differ from primary phone).
- `breakdown_logs.linked_downtime_event_id` cross-references Production module's `downtime_events`.
- `sensor_alerts.converted_to_breakdown_log_id` (already declared in §6.A.2) is the back-reference.
- No new env vars. No new infra dependencies (uses existing Postgres, no TimescaleDB requirement for Maintenance tables themselves).
- Cron jobs: PM-due evaluator runs daily at 00:30. Aggregate refresh for `machine_maintenance_monthly` nightly. Sensor-driven PM evaluation piggybacks on Control Room's 15-min worker cycle.

---

---
