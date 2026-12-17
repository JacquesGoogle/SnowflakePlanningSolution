# ADR-0018: Module B screen: instant browser preview, Snowflake confirms, aggregates only

* **Status:** Accepted, 17 Dec 2026
* **Refines:** ADR-0010 (Streamlit custom grid), ADR-0012 (editable levels), ADR-0016 option 1
* **Implements:** `app/module_b.py`, `app/spread_grid.js/.css`, `app/spread_component.py`, `app/spread_data.py`, `tests/test_ex2_ui.py`

## Context
Check 6 asks for a country spread "on screen in under 5 seconds". A spread over 300,000 leaves is a Snowflake transaction (lock, compute, journal, write, tie-out, commit) that takes about 4–5 s on X-Small, and single runs can exceed 5 s (ADR-0016 §2). The planner also needs undo, a visible tie-out, and a way to look inside a country-month without pulling 3M cells into a browser (Y4).

## Decisions, with alternatives

**1. Preview then confirm, as in Module A.** When the planner commits a country-month or country full-year value, the browser at once scales that country's row (a full-year edit scales all 12 months by `new ÷ old`, which is exactly what the proportional spread does at country level), its Full year cell and the Total row. It then calls `SP_SPREAD` with `target = €k × 1,000` and redraws from the report the procedure returns. The bar shows both times: the screen update (milliseconds) and the time to confirmation.
* *Alternative:* wait for Snowflake and show a spinner. Honest but slower to the eye; the 5 s target would then rest entirely on the warehouse.
* *Alternative:* optimistic update without redrawing from Snowflake. Rejected: agents.md §7.5 makes the procedure authoritative, and the €k preview can't know the locked cells or the zero-base basis.
* *Trade-off:* the preview is a prediction. It's exact for an unlocked proportional spread at the grain shown (€k), but if a slice has locked cells or a zero base, or another planner has spread since the last redraw, the confirmed numbers can differ, and they replace the preview. Both times are reported so the instant figure is never presented as the confirmed one.

**2. Editable cells: country × month and country full year only (ADR-0012).** The Total row is derived and refuses input, in the browser and implicitly in the engine (there is no "total" slice). Other levels stay engine-only until Francesco answers F4.

**3. Undo is a LIFO stack of this planner's spreads in this browser session.** The button undoes the most recent one through `SP_UNDO_SPREAD`. The browser previews it by restoring the report it held before that spread. If another planner has since spread over the same cells, the engine refuses (ADR-0013) and the message names the later spread.
* *Alternative:* undo any spread from a journal list. More powerful, but it needs a journal browser and LIFO conflict messaging in the UI. Deferred.
* *Limitation:* the stack lives in the Streamlit session, so it's lost on page reload. The journal still holds every spread, and `SP_UNDO_SPREAD` can undo it by id.

**4. Breakdowns on demand, from the views.** A fragment with country, period and dimension (channel, category, brand, top 25 customers) runs one aggregate query over `VW_SPREAD_BY_*` when the planner clicks Load. At most a few dozen rows reach the browser. The breakdown is marked stale after a later spread rather than re-queried on every rerun, so it never delays the grid's confirmation.
* *Alternative:* load all breakdowns with the page. That costs four extra queries on every rerun, including the one that confirms a spread.
* *Alternative:* a drill-down tree inside the grid. Nicer, but a larger component. Deferred.

**5. Navigation:** `st.navigation` with a Planning section holding Module A and Module B, as function pages, so the stage stays flat. Module A is unchanged and keeps the default route `/`.

## Consequences
* The screen updates within a few ms of the keystroke. Confirmation takes the Snowflake time plus a Streamlit rerun (measured in `tests/test_ex2_ui.py`, see ADR-0016).
* The engine remains the only thing that writes. The browser never computes leaves.
