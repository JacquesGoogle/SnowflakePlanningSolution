# Snowflake Planning Test: Review and Feasibility Assessment

Assessment of the SDG UK planning capability test (`Snowflake_Planning_Exercises.pdf`, December 2026). Nothing has been built yet.

## What the document asks for

### *Exercise 1: data entry on a commercial report (slides 2–5)*

* **Data:** one forecast table (FRC) by product line × month × report line, with the October opening backorder loaded from actuals.
* **Screen:** Oct, Nov, Dec and Total across about 20 report lines in three blocks: Backorder, Orders by delivery date and Net sales.
* **Inputs:** only the orange cells can be typed in (percentages, order volumes, price, markdown). Formula cells and Total cells are locked.
* **The hard part:** a backorder roll-forward. Next month's Total BO = this month's Total BO + Total O − TOT shipped, so an October edit has to flow through to November and December.
* **Pass criteria:** results match the reference model to within 1 unit; the screen updates in under 2 seconds; formula cells can't be edited; every edit is logged with user, time, old value and new value.
* **Test script:** five edits with expected results. A hand recomputation of Test 1 (Oct % blocked O 8% → 20%) gives Oct ≈57,181 against the stated 57,183, and Nov BO 591, so the published formulas are internally consistent, give or take rounding.
* The slides pre-empt one argument: Dynamic Tables have a 60-second minimum lag, which rules them out for this test.

### *Exercise 2: top-down entry at scale (slides 6–9)*

* **Scale:** 10 countries, 5,000 customers in 3 channels, 500 products in 5 categories and 20 brands, 12 months. About 3 million filled cells, generated with realistic zeros, tiny values and locked cells.
* **Spread methods:** proportional, proportional with locked cells excluded, and zero-base (fill from last year's actuals, or evenly if there are none).
* **Test script:** eleven spreads, from the grand total down to a single customer, including intersections such as Italy × Dairy × Q1, keeping seasonality, 50 locked customers, a new product with no history, and undoing the last spread.
* **Checks:** (1) the slice adds up exactly to the typed number; (2) each cell's share of the slice stays within 0.01 points; (3) nothing outside the slice changes; (4) locked cells hold and zero-base cells follow the chosen basis; (5) every total rolls up correctly; (6) a country spread (about 300k cells) is on screen in under 5 seconds, and a grand-total spread in under 15 seconds.

### *Slide 10*

Questions for the Snowflake team: which data entry screen and licence, how recalculation works, spread performance, whether two planners can spread at once, whether finance can change formulas, the credit cost of 20 planners for a day, how long the build took, and customer references. It also links to a reference model in Sheets, which isn't included in the file.

## Feasibility using native Snowflake only

| Requirement | Assessment | How |
| :--- | :--- | :--- |
| Ex1 formula logic and roll-forward | Possible | It's tiny: about 20 lines × 3 months per product line. Compute it in Python inside the Streamlit app (milliseconds). Keep a SQL version (recursive CTE or stored procedure) as the reference copy of the logic and for validation. |
| Ex1 update in under 2 seconds | Possible, but must be designed for | Recalculate in the app, display immediately, write to Snowflake as a single-row insert. Don't refresh through Dynamic Tables or tasks. Hybrid tables are an option if write latency is a problem. Needs measuring. |
| Ex1 lock formula cells | Possible with workarounds | `st.data_editor` can lock whole columns but not individual cells. Orange cells form entire rows, so lay out input rows in an editor and formula rows read-only, or reject and revert edits to locked cells. A single Excel-like grid with locked cells needs a custom component. |
| Ex1 refuse 120% | Easy | Column min/max validation plus a database check. |
| Ex1 audit log | Easy | Append-only log table with user, timestamp, cell, old and new value. Streamlit in Snowflake runs with owner's rights, so the editing user must be captured through Streamlit's user context (to be confirmed). |
| Ex2 spreads on 3M cells | Possible, and a good fit | One set-based UPDATE/MERGE per spread: ratio = (new total − locked) ÷ (old total − locked). Largest-remainder rounding ties totals exactly. Clustering by country helps. Zero-base joins to last year, or splits evenly. |
| Ex2 speed (5s country, 15s total) | Probably achievable | Depends on warehouse size and clustering; needs benchmarking. Redraw is fast if the app reads a pre-aggregated table. |
| Ex2 undo | Possible | A spread journal plus a before-image of the affected slice, or Time Travel `AT(STATEMENT => ...)`. |
| Ex2 six checks | Easy | A before/after comparison query per check. |
| Two planners spreading at once | Partial; flag this | Edits won't be lost (statements are atomic), but concurrent updates to the same standard table queue rather than run in parallel. Options: append-only adjustment layer, or partitioning by planner scope. |
| Finance changes formulas without an engineer | Weak spot | Formulas are code. A metadata-driven formula table helps, but Anaplan, Pigment and Board are clearly stronger here. |
| Licence | Clear | Streamlit in Snowflake needs no separate licence; you pay only for warehouse or compute credits. |
| Cost of 20 planners for a day | Estimable | Mostly warehouse uptime while apps are open, plus spread queries. Measure during the PoC rather than guess. |
| Customer references | Can't answer | Not verifiable here; one for the Snowflake account team. |

## Where dedicated tools set the bar

From general knowledge, not new research: Anaplan, Pigment and Board run an in-memory engine. A cell edit recalculates dependent cells instantly, breakbacks and spreading are built in, cell-level locking is native, and modellers write formulas without engineering help. Snowflake can match the **correctness** and probably the **scale** of these exercises. The gaps are the **grid experience** (Excel-style cell-level editing and locking), **formula ownership by finance**, and **highly concurrent writes**. Those need custom code, or have to be accepted as limits.

## Suggested approach

1. Build Exercise 1's model in Python with SQL as the reference, and check the five tests against the reference model first.
2. Build the Streamlit screen with locked rows, validation and the audit log, and time how long an edit takes to reach the screen.
3. Generate the 3M-cell dataset, build a single spread stored procedure that handles locks, zero-base and rounding, and add the journal and undo.
4. Run the eleven spreads with the six checks automated, and benchmark on S, M and L warehouses.
5. Write answers to the slide-10 questions from measured results.

## Open points to confirm before building

* **The Sheets reference model.** The link isn't in the PDF; it's needed to check results to within 1 unit.
* **How "Total BO" totals.** The Total column sums the Total BO balances (1,502). That's unusual for a stock figure, but it would be matched because the spec asks for it.