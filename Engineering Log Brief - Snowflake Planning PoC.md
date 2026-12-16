# Engineering Log Brief: Snowflake Planning Capability PoC

* **Project:** SDG UK — Native Snowflake Planning Demonstrator
* **Date:** 10th December 2026
* **Status:** Discovery & Feasibility Review (pre-build)
* **Environment:** Starting in a Snowflake Enterprise trial account (per Sam) before transitioning to an SDG Snowflake environment
* **Stakeholders:** Steve (sponsor), Francesco (PoC brief author & planning requirements), Lorenzo (planning domain context), Sam (manager & environment access), Yanny (full-stack / JS UI feasibility)
* **Related:** `snowflake_planning_exercises.md` (the brief), `product_spec.md`, `agents.md`, `docs/adr/` (decisions), `docs/open_questions.md`

---

## Objective
Evaluate whether Snowflake can natively replicate core capabilities of dedicated in-memory planning platforms (Anaplan, Pigment, Board)—specifically interactive, Excel-like data entry with instant cascading calculations and large-scale top-down spreading—to build a working demonstrator.

---

## Scope & Acceptance Criteria
The PoC tests two distinct planning workloads alongside a set of architectural and commercial evaluation criteria:

| Dimension | Exercise 1: Commercial Report Data Entry | Exercise 2: Top-Down Spreading at Scale |
| :--- | :--- | :--- |
| **Data & Scale** | One forecast slice (`FRC`) at the lowest level of detail: **one brand × one customer, no product dimension** (ADR-0001). 19 report lines across Backorder, Orders by Delivery Date, and Net Sales for Oct–Dec + Total; Oct opening backorder loaded from actuals. | ~3M filled cells across 10 countries, 5,000 customers (3 channels), 500 products (5 categories, 20 brands), and 12 months with realistic seasonality, zeros, tiny values, and locked cells. |
| **Core Challenge** | Month-to-month recursive backorder roll-forward (`Next month Total BO = Prior Total BO + Total O − TOT shipped`) recalculating immediately on every edit—no refresh button, batch jobs, or Dynamic Tables (disqualified by 60s minimum lag; ADR-0005). | Planner edits a report of net sales by **country × month** (with Full year and Total), raising or lowering a country-month or country full-year total (ADR-0003). Snowflake spreads proportionally down to the leaves (`New = Old × (New total − Locked) ÷ (Old total − Locked)`), holds locked cells fixed, handles zero-base fallbacks (last year's actuals or even split), rolls every subtotal back up, and supports Undo. The brief says "any level", and several of the 11 tests edit at category, product, customer or channel level; which of those are editable in the demo grid is an open question. |
| **Test Suite** | 5 scripted edits (including cascading Oct changes into Nov/Dec and rejecting invalid inputs like `120%` or edits to formula/Total cells). | 11 scripted spreads (grand total down to single customer, multi-dimensional slices like Italy × Dairy × Q1, 50 locked customers, zero-base new product, Undo). |
| **Pass Criteria & SLAs** | Matches reference model within 1 unit; screen updates in **<2s**; formula/Total cells strictly uneditable; full audit log (user, timestamp, old/new value). | 6 automated before/after checks: exact total tie-out after rounding; each unlocked cell's share of the unlocked total within 0.01 points (assumed reading); cells outside slice unchanged; locks and zero-base honored; roll-ups tie; **<5s** for country spread (~300k cells) and **<15s** for grand total. |

Beyond functional testing, the PoC must produce evidence-backed answers on UI licensing, recalculation and spread mechanics, concurrent planner behavior, finance self-service formula maintenance, build effort, customer references, and daily Snowflake credit costs for 20 active planners.

---

## Key Architectural Decisions & Engineering Risks

Decided items are recorded as ADRs in `docs/adr/`.

* **UI Grid & Cell-Level Locking (ADR-0006, technology open):** Native Streamlit in Snowflake (`st.data_editor`) only locks whole columns, not individual cells; splitting input and formula rows breaks the commercial report layout, and reverting edits post-entry violates the pass criterion that formula cells cannot be typed in. Primary options to evaluate with Yanny are a custom JS grid component in Streamlit versus a lightweight React/Vue app (e.g., AG Grid Community or Glide Data Grid) hosted natively in Snowpark Container Services (SPCS) to avoid third-party SaaS licensing.
* **Ex 1 Execution Engine & Latency (ADR-0005):** Running math solely in Python inside the UI risks logic drift from SQL and sidesteps testing Snowflake's calculation performance. A Snowflake stored procedure / recursive CTE is the single source of truth; both a pure Snowflake round-trip on standard tables (append-only `INSERT` or `MERGE`) and client-side preview with async writeback need benchmarking against the <2s SLA. Calculations run at full precision and each cell is rounded for display only (ADR-0002). True user identity must be captured via Streamlit user context (`st.user`) since owner's-rights apps mask `CURRENT_USER()` (ADR-0007).
* **Hybrid Tables (ADR-0009):** Not supported in trial accounts. Exercise 1 is built on standard tables; hybrid tables are tried for `FACT_FRC_PLAN` / `FRC_AUDIT_LOG` only if the benchmarks miss <2s or show edits queueing, once on the SDG account. Exercise 2 stays on standard clustered tables.
* **Ex 2 Spreading, Rounding & Concurrency (ADR-0003, ADR-0008):** A parameterized set-based `UPDATE`/`MERGE` stored procedure using largest-remainder rounding (`ROW_NUMBER()` over remainders) is needed to tie out exact totals across 3M rows, and its sorting cost must be benchmarked against the 5s/15s SLAs. Subtotals are always derived from the leaves, never stored as editable values. Clustering by country accelerates country-level spreads but won't isolate cross-country single-product spreads (Test 4). Concurrent `UPDATE`/`MERGE` spreads on the same table are expected to serialise rather than run in parallel; this is to be measured in the two-session test.
* **Undo Architecture (ADR-0004):** Snowflake Time Travel (`AT(STATEMENT => ...)`) is ruled out for Undo because reverting a table state wipes out intervening edits from other concurrent planners. Undo is implemented via an explicit spread journal storing affected `(cell_id, old_value, new_value)` deltas per `spread_id`.
* **Known Platform Trade-offs:** Snowflake can likely match dedicated planning tools on calculation correctness and data scale, but gaps remain around native Excel-grade grid UX, no-code formula ownership by finance, and high-concurrency overlapping writes.

---

## Open Blockers & Execution Plan

The full list of open questions is in `docs/open_questions.md`. The plan follows the 12-day build in `agents.md` §5.

1. **Phase 1 — Alignment & UI Spike (Days 1–2):**
   * Obtain the Google Sheets reference model from Francesco (referenced in the brief but missing from the PDF). Rounding is decided (ADR-0002); use the model to confirm whether the Total column sums rounded cells or rounds the full-precision total, and whether the `Total BO` Total (`1,502`) is intentionally a sum of month-end balances.
   * Confirm with Francesco: editable levels in Exercise 2 beyond country × month and country full year, behaviour when a target is below the locked sum, the "mix kept" reading with locks, €k-to-€ target conversion, and overlapping-spread behaviour. Confirm scenario/versioning expectations and multi-planner concurrency patterns with Francesco and Lorenzo.
   * Meet with Yanny to evaluate JS grid libraries and compare build effort/sandboxing constraints of SPCS full-stack hosting versus Streamlit custom components.
   * Provision the Snowflake Enterprise trial. Hybrid tables are not supported on trials (ADR-0009), and the SPCS docs list trial accounts as unsupported for their tutorials, so confirm with Sam when the SDG account is available; SPCS hosting depends on it.
2. **Phase 2 — Ex 1 Engine & Audit (Days 3–5):** Build the `FRC` schema, audit log, and recursive SQL/Snowpark calculation; automate all 5 test cases and benchmark writeback latency on standard tables (append-only `INSERT` vs. `MERGE`); add a Hybrid Table run on the SDG account only if needed (ADR-0009). Exit gate: all 5 tests pass; round-trip <2s.
3. **Phase 3 — Ex 2 3M-Cell Harness (Days 6–9):** Generate the synthetic 3M-row dataset in Snowflake, implement the parameterized spread stored procedure with journaled Undo, automate the 11 spreads and 6 validation checks, and benchmark across XS, S, M, and L warehouses. Exit gate: all spreads and checks pass; country <5s, grand total <15s.
4. **Phase 4 — UI, Concurrency & Scorecard (Days 10–12):** Wire the UI, run two-session concurrency tests, and pull actual credit consumption from `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` (accounting for continuous warehouse uptime from interactive user sessions) to model the 20-planner daily cost and compile final PoC findings.
