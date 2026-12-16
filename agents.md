# AGENTS.md — SDG UK Native Snowflake Planning Demonstrator

## 1. Project Overview & Business Context

* **Project Name:** SDG UK — Native Snowflake Planning Demonstrator
* **Objective:** Design and implement a working demonstrator proving whether Snowflake can natively replicate the core capabilities of dedicated in-memory planning platforms (Anaplan, Pigment, Board)—specifically interactive, Excel-grade data entry with instant cascading recalculations and top-down spreading at scale—without external SaaS planning licenses.
* **Key Stakeholders:**
  * **Steve:** Project sponsor (requested design + working demonstrator).
  * **Francesco:** Author of the PoC brief (`snowflake_planning_exercises.md`, transcribed from `Snowflake_Planning_Exercises.pdf`); domain expert on planning requirements.
  * **Lorenzo:** Planning domain context.
  * **Sam:** Engineering manager; Snowflake environment access (starting on a Snowflake Enterprise Edition trial account).
  * **Yanny:** Full-stack / JS UI specialist (evaluating cell-level editable grid options & Snowpark Container Services).
* **Value Proposition for Customer Demos:**
  * Eliminates data movement and reconciliation between Snowflake actuals and external planning tools.
  * Provides an Excel-like planning UI directly on top of live Snowflake data with cell-level locking, full auditability, instant variance/reconciliation proof, and zero third-party planning seat licenses.

## 2. End-to-End Application Architecture (`Settings → Planning → Accuracy → Reporting`)

Structure the application around a four-stage workflow scoped by **Version (12-Month Rolling Cycle)** and **Scenario**:

1. **Stage 1: Settings (Cycle, Scenario & Data Initialisation)**
   * **Version Selector (12-Month Rolling):** Each Version represents a monthly planning cycle anchored to its first open forecast month (e.g., `V2026_10` covers `Oct 2026 – Sep 2027`; `V2026_11` rolls forward to `Nov 2026 – Oct 2027`). Months before the anchor are closed and lock as historical Actuals (grey); the anchor month and later remain editable Forecast cells (orange). The opening Backorder of the anchor month is loaded from actuals (grey).
   * **Exercise 1 alignment:** The brief's report (Oct, Nov, Dec with Oct opening BO `146` from actuals) is version `V2026_10`. All three months are open forecast months, even though the brief is dated December 2026.
   * **Scenario Dropdown (Scoped per Version):** Each Version holds multiple independent Scenarios (e.g., `Baseline`, `Upside +10%`, `Supply Chain Delay`). Includes one-click **Clone Scenario** (`SP_CREATE_SCENARIO`) and **Zero-Base Initialise** (from Last Year's Actuals).
   * **Parameters & Locks:** Configure default driver assumptions (`% BOR`, `% DELPER`, `% Returns`, seasonality modifiers) and slice/customer locks.
2. **Stage 2: Planning (Interactive Forecasting)**
   * **Module A — Commercial Report Data Entry (Exercise 1):** Bottom-up driver planning (`Backorder → Orders by Delivery Date → Net Sales`) with immediate month-to-month backorder roll-forward.
   * **Module B — Top-Down Entry at Scale (Exercise 2):** Hierarchical spreading (`Country → Channel → Customer → Category → Brand → Product × 12 Months`) across ~3M leaf cells with proportional breakback, locked-cell preservation, zero-base fallbacks, live tie-out verification badge, and journaled Undo.
3. **Stage 3: Accuracy (Forecast vs. Actuals Review)**
   * Compares a prior Version's forecast against actuals loaded into the current Version (e.g., `V2026_10 · Baseline` forecast Oct ending BO `504` (= Nov opening BO) vs. the Oct actual loaded into `V2026_11`; an illustrative actual of `526` gives a `+22` variance).
   * Decomposes root causes (volume vs. `% blocked O`) and traces how closing backorder variance automatically resets the next open month's opening Backorder.
4. **Stage 4: Reporting (Executive Comparison & Sign-Off)**
   * Side-by-side Scenario comparison within a Version across Net Sales, Shipped Volume, and Ending Backorder, plus Scenario approval/locking (`Draft` → `Approved/Locked`).

## 3. Core Database Schema (`VERSION × SCENARIO` Model)

All fact tables must support multi-version and multi-scenario isolation:

* `DIM_VERSION (version_id, version_name, start_month, end_month, actuals_cutoff_month, created_at)`
* `DIM_SCENARIO (scenario_id, version_id, scenario_name, base_scenario_id, status, created_by, created_at)`
* `FACT_FRC_PLAN (version_id, scenario_id, brand_id, customer_id, month_date, line_item, value, is_actual, updated_by, updated_at)`
* `FRC_AUDIT_LOG (edit_id, version_id, scenario_id, user_name, edited_at, brand_id, customer_id, month_date, line_item, old_value, new_value)`
* `FACT_SPREAD_PLAN (cell_id, version_id, scenario_id, country_id, channel_id, customer_id, category_id, brand_id, product_id, month_date, sales_val, ly_actuals, is_locked)` — *Cluster by `(version_id, scenario_id, country_id, month_date)`*. `cell_id` is a stable surrogate key, unique per `(version_id, scenario_id, customer_id, product_id, month_date)`.
* `SPREAD_JOURNAL (spread_id, version_id, scenario_id, spread_timestamp, user_name, filter_predicate, target_total, status)` + `SPREAD_JOURNAL_DETAIL (spread_id, cell_id, old_val, new_val)`

## 4. Technical Specifications & Acceptance Criteria

### Exercise 1: Commercial Report Data Entry (FRC)
* **Scope (decided):** Exercise 1 runs at the lowest level of detail, matching the brief's example table: **one brand × one customer, with no product dimension**. There is one slice per version and scenario, so there is no cross-slice total. The purpose is to prove the recursive roll-forward and the `< 2s` edit-to-screen latency, not scale.
* **Grain:** `version_id × scenario_id × brand_id × customer_id × month × report_line` (Oct, Nov, Dec + Total; 19 report lines, ~57 monthly cells).
* **Cell Locking & Styling Rules:**
  * 🟧 **Orange (Editable Input):** Monthly cells for `% blocked BO`, `% BOR`, `Total O by delivery date`, `% blocked O`, `% DELPER`, `Price (net of discounts)`, `% Returns`, `Markdown`, `% End year bonus`.
  * ⬜ **Grey (Locked Actual):** Opening `Total BO` for the first forecast month (e.g., Oct `146`), loaded from actuals.
  * 🔒 **Unshaded / Bold (Locked Formula & Total):** All calculated rows and the entire `Total` column (even on Input rows) are strictly non-editable.
* **Driver Glossary:**
  * `% BOR` — **Backorder Recovery** rate: the share of free (unblocked) backorder recovered, i.e. shipped, in the month.
  * `% DELPER` — **Delivery Performance**: how efficiently free orders requested in the month are delivered, i.e. the share shipped in the month.
* **Formulas & Recursive Roll-Forward:**
  * `Total BO (month t)` = `Total BO (t-1) + Total O (t-1) - TOT shipped (t-1)` *(for $t > 1$)*
  * `Free BO` = `Total BO * (1 - % blocked BO)`
  * `Free BO shipped` = `Free BO * % BOR`
  * `Free O requested` = `Total O * (1 - % blocked O)`
  * `Free O shipped` = `Free O requested * % DELPER`
  * `TOT shipped` = `Free BO shipped + Free O shipped`
  * `Gross turnover` = `TOT shipped * Price`
  * `Returns` = `Gross turnover * % Returns`
  * `Net turnover` = `Gross turnover - Returns - Markdown`
  * `Net sales` = `Net turnover * (1 - % End year bonus)`
  * **Total Column:** Sums volume/currency lines across months; recalculates percentages and price from total volumes/turnovers. Note: `Total BO` Total sums across months (`1,502` in baseline) to match the reference spec.
* **Edit → Recalculation Flow:** An orange-cell edit must update every dependent cell: the rest of that month, every later month (via the Total BO roll-forward) and the Total column.
  1. The UI calls one writeback procedure with the edited input, the planner identity and the old value. The procedure rejects writes to non-orange cells and out-of-range values, so locks are enforced in Snowflake, not only in the grid.
  2. In the same transaction, the procedure writes the input, appends to `FRC_AUDIT_LOG`, and recalculates **all** formula cells for the slice month by month (Oct → Nov → Dec) with a recursive CTE, then `MERGE`s them back. Recalculating the whole slice is cheaper and safer than tracking dependencies at this size.
  3. The procedure returns the recalculated slice so the grid redraws without a second query.
  4. Concurrent edits to the same slice must serialise (transaction or slice-level lock) so a recalculation never reads stale inputs.
* **Precision & Rounding Rule (decided):** Round **each cell** to whole units for display (and for any stored display value). All formulas and the roll-forward run on full unrounded precision (`NUMBER(38,10)` or `FLOAT`); never feed a rounded value into the next formula or month. Verified: rounding every intermediate step breaks the reference (Test 1 Oct net sales `57,190` vs `57,183`, Dec Total BO `885` vs `884`, total net sales `259,935` vs `259,991`), while full precision reproduces every published figure. The Total column is the rounded full-precision total; confirm against Francesco's Sheets model whether he instead sums the rounded cells (can differ by 1–2).
* **Pass Criteria / SLAs:**
  1. Matches reference model within `1` unit across all 5 scripted tests.
  2. Screen updates in **< 2 seconds** after an edit (no refresh button, no batch jobs, **no Dynamic Tables** due to 60s minimum lag).
  3. Formula cells and `Total` cells cannot be typed into; out-of-range inputs (e.g., `120%` in a percentage field) are refused.
  4. Every edit is logged with true user identity (use Streamlit user context `st.user` or app auth token, NOT SQL `CURRENT_USER()` under owner's rights), timestamp, old value, and new value.

### Exercise 2: Top-Down Spreading at Scale
* **Scale:** 10 Countries × 5,000 Customers (3 channels) × 500 Products (5 categories, 20 brands) × 12 Months, sparsified to ~50 products/customer (**~3,000,000 filled leaf cells**) with realistic seasonality, zeros, tiny values, and locked cells.
* **Scope (decided):** Exercise 2 is planned top-down from the highest level. The report is `Net sales, €k` by **country × month** with a Full year column and a Total row (Francesco's example). The planner raises or lowers a country-month or country full-year total, and the change must cascade **down** to every leaf cell and **back up** to every affected subtotal.
* **Francesco's reference example:** Italy full year typed `12,000 → 13,200` (+10%). Every Italy month moves +10% with seasonality kept (Mar `1,000 → 1,100`, Dec `1,350 → 1,485`), the Total row moves by the same amounts (full year `57,360 → 58,560`), and the other countries are unchanged. Inside Italy · March (~30,000 customer × product cells) each leaf moves +10% with its share unchanged (Esselunga · Product A `€12,000 → €13,200`, 1.20%; Conad · Product B `€8,500 → €9,350`, 0.85%; Customer 0587 · Product 312 `€300 → €330`, 0.03%).
* **Cascade Rules:**
  1. **Down:** The spread always writes to leaf cells (`customer × product × month`). A full-year edit is spread across that country's leaves in all 12 months in one pass, which keeps seasonality automatically.
  2. **Up:** Subtotals are never stored as editable values. Every subtotal (country × month, country full year, Total row, channel, customer, category, brand) is `SUM` over the leaf table, through views or a slice-scoped aggregate refreshed by the spread procedure in the same call. This makes roll-up check 5 true by construction.
  3. **Isolation:** Only leaves under the edited slice change. For an Italy · March edit, the subtotals that move are Italy · March (and its channel/customer/category/brand breakdowns), Italy full year, Total · March and the grand total; every other country and every other Italy month is unchanged.
  4. **Units:** Leaf cells are in €; the report is in €k. Round leaves to whole € (per-cell rounding, largest remainder) so they tie exactly to the typed target; the report divides the leaf sums by 1,000 and rounds for display.
* **Spread Math:**
  * **Proportional with Locks:** $\text{New Cell} = \text{Old Cell} \times \frac{\text{New Total} - \text{Locked Sum}}{\text{Old Total} - \text{Locked Sum}}$
  * **Zero-Base Fallback:** When $\text{Old Total} - \text{Locked Sum} = 0$, distribute $\text{New Total} - \text{Locked Sum}$ proportionally using `ly_actuals`; if `ly_actuals` sum is also `0`, split evenly ($\frac{1}{N}$).
  * **Exact Tie-Out Rounding:** Use largest-remainder rounding (`ROW_NUMBER() OVER (ORDER BY remainder DESC)`) so rounded leaf cells sum *identically* to the typed target without drifting shares past `0.01` percentage points.
* **Pass Criteria / SLAs:**
  1. Leaf cells under the target slice sum **exactly** to the typed number after rounding.
  2. Each unlocked cell keeps its share of the slice's **unlocked** total within `0.01` percentage points. Locked cells hold their value, so shares of the full slice shift whenever locks exist. Zero-base cells are exempt and are checked by criterion 4. *(This reading of the brief is an assumption: confirm with Francesco.)*
  3. Cells outside the target slice are completely unchanged.
  4. Locked cells remain unchanged; zero-base cells follow `ly_actuals` or even split.
  5. Every hierarchy roll-up (customer, country, category, grand total) equals the sum of its leaf cells.
  6. Performance: Country spread (~300k cells) on screen in **< 5 seconds**; Grand Total spread (~3M cells) in **< 15 seconds**.

## 5. Phased MVP Execution Plan (12-Day Demonstrator Build)

Agents should scope initial implementation strictly to the MVP milestones below before building post-MVP enhancements:

1. **Phase 1 — Alignment & UI Spike (Days 1–2):**
   * Resolve the open questions in `docs/open_questions.md` (reference model, Total column rounding, `1,502` Total BO sum, editable Exercise 2 levels, targets below the locked sum, €k targets, overlapping spreads). Record resulting decisions as ADRs in `docs/adr/`.
   * UI stack decided (ADR-0010): SiS with a custom grid component. Spike it on the trial account; SPCS React is deferred unless the spike fails or requirements outgrow Streamlit.
   * Provision the Snowflake Enterprise trial. Hybrid tables are not supported in trial accounts (ADR-0009), and SPCS may not be either (its tutorials exclude trials): confirm with Sam when the SDG account is available.
2. **Phase 2 — Exercise 1 Engine & Audit (Days 3–5):**
   * Create `DIM_VERSION`, `DIM_SCENARIO`, `FACT_FRC_PLAN`, and `FRC_AUDIT_LOG`.
   * Implement recursive SQL/Snowpark backorder roll-forward and `SP_CREATE_SCENARIO`.
   * Benchmark writeback latency on standard tables (append-only `INSERT` vs. `MERGE`) and user identity capture (`st.user` / SSO). Try Hybrid Tables on the SDG account only if `< 2s` is missed or edits queue (ADR-0009).
   * **Exit Gate:** All 5 scripted Ex 1 tests pass automatically; pure Snowflake round-trip `< 2s`.
3. **Phase 3 — Exercise 2 3M-Cell Engine (Days 6–9):**
   * Generate ~3M synthetic leaf cells in `FACT_SPREAD_PLAN`.
   * Implement `SP_SPREAD` (slice filtering, locked-cell exclusion, zero-base fallback, largest-remainder rounding) and `SP_UNDO_SPREAD` backed by `SPREAD_JOURNAL`.
   * Benchmark across `XS`, `S`, `M`, and `L` warehouses.
   * **Exit Gate:** All 11 spreads and 6 automated tie-out/integrity checks pass; country `< 5s`, grand total `< 15s`.
4. **Phase 4 — 4-Stage UI & Slide 10 Scorecard (Days 10–12):**
   * Wire the `Settings → Planning → Accuracy → Reporting` UI (pre-seeded with the `V2026_10` (Oct) and `V2026_11` (Nov) rolling cycles and `Baseline` / `What-If` scenarios) to Snowflake.
   * Run two-session concurrency tests and query `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` to model 20-planner daily credit costs for Slide 10.
   * **Exit Gate:** End-to-end customer demo ready with live Model Integrity tie-out banner and Slide 10 scorecard.

## 6. Post-MVP Roadmap (Additional Enterprise Features)

Do **not** build these during the 12-day MVP unless explicitly instructed; keep schema interfaces compatible for future expansion:

1. **Automated Rolling Cycle & Governance Engine (`Settings`):**
   * `SP_ROLL_VERSION` wizard to ingest ERP actuals, advance the 12-month horizon, freeze closed months, and roll closing backorder forward.
   * Approval state machine (`Draft → In Review → Approved → Archived`) and Snowflake Row-Access Policies (RBAC) restricting regional planners to assigned slices.
2. **Finance Self-Service Formula & Driver Studio:**
   * Metadata-driven formula registry (`DIM_REPORT_SCHEMA`) and no-code rule editor UI allowing finance modellers to adjust formulas, line items, and validation bounds without engineering changes, plus reusable driver/seasonality templates.
3. **Enterprise Multi-User Concurrency & Granular Locking:**
   * Append-only delta ledger (`FACT_SPREAD_DELTAS`) read via real-time views to eliminate table-level lock queuing on concurrent spreads.
   * Interactive UI right-click cell/row/column locking and optimistic concurrency conflict prompts.
4. **Deep Forecast Accuracy & Root-Cause Attribution (`Accuracy`):**
   * Multi-cycle Lag-1/2/3 KPIs (`MAPE`, `WAPE`, `Bias`) and driver-level variance decomposition (separating Demand, Operational Blockage, Fulfilment, and Price/Mix variances) with carry-over impact simulation.
5. **Executive Reporting, Commentary & BI Publishing (`Reporting`):**
   * Version-over-Version waterfall bridges, cell-level audit commentary/notes, and governed Secure Views (`VW_APPROVED_FORECAST`) for downstream BI tools (Sigma, Power BI, Tableau).
6. **Workload Routing, Excel Interoperability & FinOps Telemetry:**
   * Dynamic compute routing (`XS` warehouse / Hybrid Tables for Ex 1 edits; `M`/`L` warehouse for Ex 2 3M-cell spreads), `.xlsx` round-trip import/export preserving cell locks, and an admin FinOps dashboard tracking daily credit burn per planner.

## 7. Engineering Guardrails & Rules for Coding Agents

1. **Do NOT use Snowflake Time Travel (`AT(STATEMENT => ...)`) for Undo:** Reverting a table to a prior statement timestamp destroys concurrent edits made by other planners. Always implement Undo via `SPREAD_JOURNAL` / `SPREAD_JOURNAL_DETAIL` scoped to a specific `spread_id`.
2. **Do NOT use Dynamic Tables or Scheduled Tasks for recalculation:** Minimum 60-second lag violates the `< 2s` SLA. Use parameterized SQL Stored Procedures / Recursive CTEs, standard tables with append-only write logs (Hybrid Tables only per ADR-0009; not available on trial accounts), and fast read views/aggregations.
3. **Avoid Row-Splitting Workarounds in the UI:** Do not split orange input rows and grey/locked formula rows into separate tables. Build a unified Excel-like grid (React/Vue + AG Grid Community or Glide Data Grid in Snowpark Container Services, or a custom bidirectional Streamlit JS component) that enforces true cell-level locking and inline validation.
4. **Capture Real User Identity:** Because Streamlit in Snowflake (SiS) executes with owner's rights by default, always capture the planner's identity from the UI session (`st.user` / SSO header) and pass it explicitly into writeback procedures.
5. **Single-Source Formula Integrity:** If client-side preview math is used in the UI for sub-second visual feedback, keep the Snowflake SQL/Snowpark procedure as the authoritative calculation engine and verify parity via automated tests.
6. **Capture Slide 10 Evidence:** Log query execution times, warehouse sizes (`XS`, `S`, `M`, `L`), two-session concurrency behavior, and `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` credit usage to support the 20-planner daily cost model.