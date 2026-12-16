# Engineering Log Brief: Snowflake Planning Capability PoC

* **Project:** SDG UK — Native Snowflake Planning Demonstrator  
* **Date:** 10th December 2026  
* **Status:** Discovery & Feasibility Review (pre-build)  
* **Environment:** Starting in a Snowflake Enterprise trial account (per Sam) before transitioning to an SDG Snowflake environment  
* **Stakeholders:** Francesco (PoC brief author & planning context), Lorenzo (planning domain context), Sam (manager & environment access), Yanny (full-stack / JS UI feasibility)

---

## Objective

Evaluate whether Snowflake can natively replicate core capabilities of dedicated in-memory planning platforms (Anaplan, Pigment, Board)—specifically interactive, Excel-like data entry with instant cascading calculations and large-scale top-down spreading—to build a working demonstrator.

---

## Scope & Acceptance Criteria

The PoC tests two distinct planning workloads alongside a set of architectural and commercial evaluation criteria:

| Dimension | Exercise 1: Commercial Report Data Entry | Exercise 2: Top-Down Spreading at Scale |
| :---- | :---- | :---- |
| **Data & Scale** | Single forecast table (`FRC`: product line × month × report line), \~20 lines across Backorder, Orders by Delivery Date, and Net Sales for Oct–Dec \+ Total; Oct opening backorder loaded from actuals. | \~3M filled cells across 10 countries, 5,000 customers (3 channels), 500 products (5 categories, 20 brands), and 12 months with realistic seasonality, zeros, tiny values, and locked cells. |
| **Core Challenge** | Month-to-month recursive backorder roll-forward (`Next month Total BO = Prior Total BO + Total O − TOT shipped`) recalculating immediately on every edit—no refresh button, batch jobs, or Dynamic Tables (disqualified by 60s minimum lag). | Planner enters a target at any hierarchy level; Snowflake spreads proportionally (`New = Old × (New total − Locked) ÷ (Old total − Locked)`), holds locked cells fixed, handles zero-base fallbacks (last year's actuals or even split), and supports Undo. |
| **Test Suite** | 5 scripted edits (including cascading Oct changes into Nov/Dec and rejecting invalid inputs like `120%` or edits to formula/Total cells). | 11 scripted spreads (grand total down to single customer, multi-dimensional slices like Italy × Dairy × Q1, 50 locked customers, zero-base new product, Undo). |
| **Pass Criteria & SLAs** | Matches reference model within 1 unit; screen updates in **\<2s**; formula/Total cells strictly uneditable; full audit log (user, timestamp, old/new value). | 6 automated before/after checks: exact total tie-out after rounding; cell shares within 0.01 points; cells outside slice unchanged; locks and zero-base honored; roll-ups tie; **\<5s** for country spread (\~300k cells) and **\<15s** for grand total. |

Beyond functional testing, the PoC must produce evidence-backed answers on UI licensing, recalculation and spread mechanics, concurrent planner behavior, finance self-service formula maintenance, build effort, customer references, and daily Snowflake credit costs for 20 active planners.

---

## Key Architectural Decisions & Engineering Risks

* **UI Grid & Cell-Level Locking:** Native Streamlit in Snowflake (`st.data_editor`) only locks whole columns, not individual cells; splitting input and formula rows breaks the commercial report layout, and reverting edits post-entry violates the pass criterion that formula cells cannot be typed in. Primary options to evaluate with Yanny are a custom JS grid component in Streamlit versus a lightweight React/Vue app (e.g., AG Grid Community or Glide Data Grid) hosted natively in Snowpark Container Services (SPCS) to avoid third-party SaaS licensing.  
* **Ex 1 Execution Engine & Latency:** Running math solely in Python inside the UI risks logic drift from SQL and sidesteps testing Snowflake's calculation performance. Both a pure Snowflake round-trip (recursive CTE / stored procedure \+ append-only `INSERT` or Hybrid Table) and client-side preview with async writeback need benchmarking against the \<2s SLA. Full decimal precision must be stored (rounding at display only) to avoid rounding drift, and true user identity must be captured via Streamlit user context (`st.user`) since owner's-rights apps mask `CURRENT_USER()`.  
* **Ex 2 Spreading, Rounding & Concurrency:** A parameterized set-based `UPDATE`/`MERGE` stored procedure using largest-remainder rounding (`ROW_NUMBER()` over remainders) is needed to tie out exact totals across 3M rows, and its sorting cost must be benchmarked against the 5s/15s SLAs. Clustering by country accelerates country-level spreads but won't isolate cross-country single-product spreads (Test 4), and concurrent writes to standard Snowflake tables will queue rather than execute in parallel.  
* **Undo Architecture:** Snowflake Time Travel (`AT(STATEMENT => ...)`) is ruled out for Undo because reverting a table state wipes out intervening edits from other concurrent planners. Undo must be implemented via an explicit spread journal storing affected `(pk, old_value, new_value)` deltas per `spread_id`.  
* **Known Platform Trade-offs:** Snowflake can likely match dedicated planning tools on calculation correctness and data scale, but gaps remain around native Excel-grade grid UX, no-code formula ownership by finance, and high-concurrency overlapping writes.

---

## Open Blockers & Execution Plan

1. **Resolve Spec Dependencies:** Obtain the Google Sheets reference model from Francesco (referenced in the brief but missing from the PDF) to verify rounding rules and confirm whether the unusual summation of the `Total BO` stock column (`1,502`) is intentional. Confirm scenario/versioning expectations and realistic multi-planner concurrency patterns with Francesco and Lorenzo.  
2. **Finalize UI Direction:** Meet with Yanny to evaluate JS grid libraries and compare build effort/sandboxing constraints of SPCS full-stack hosting versus Streamlit custom components.  
3. **Phase 1 — Ex 1 Core & Latency Benchmark:** Provision a Snowflake Enterprise trial in a region supporting Hybrid Tables and SPCS. Build the `FRC` schema, audit log, and recursive SQL/Snowpark calculation; automate all 5 test cases and benchmark writeback latency (append-only `INSERT` vs. `MERGE` vs. Hybrid Table).  
4. **Phase 2 — Ex 2 3M-Cell Harness & Concurrency Tests:** Generate the synthetic 3M-row dataset in Snowflake, implement the parameterized spread stored procedure with journaled Undo, automate the 11 spreads and 6 validation checks, and benchmark across XS, S, M, and L warehouses (including concurrent two-session spreads).  
5. **Phase 3 — Commercial & Presales Scorecard:** Pull actual credit consumption from `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY` (accounting for continuous warehouse uptime from interactive user sessions) to model the 20-planner daily cost and compile final PoC findings.