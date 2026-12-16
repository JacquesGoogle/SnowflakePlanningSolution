# Plan A: Streamlit in Snowflake with a custom grid component

* **Status:** Option under evaluation (ADR-0006, open questions Y1, Y2)
* **Owner:** Yanny
* **Related:** `plan_b_spcs_react.md`, `plan_c_data_editor_transposed.md`

## Summary
The app is a Streamlit in Snowflake (SiS) app written in Python. The report grid is a JavaScript grid library (AG Grid Community, Glide Data Grid or similar) wrapped as a custom Streamlit component. Everything else (Settings, Accuracy, Reporting, buttons, filters) uses standard Streamlit widgets.

## How it works
1. Streamlit renders the page and passes the slice data to the grid component.
2. The planner edits an orange cell. The grid refuses edits to locked cells before they're typed.
3. The component sends the edit back to Python (cell, old value, new value).
4. Python calls the writeback procedure with the edit and the planner identity (ADR-0007). It's one call that validates, writes, audits, recalculates and returns the slice (ADR-0005).
5. Streamlit passes the returned slice back to the component, which redraws.

## Meets the brief?
| Requirement | Plan A |
| --- | --- |
| Original report layout (lines × months, mixed input and formula rows) | Yes |
| Per-cell locks; locked cells can't be typed into | Yes, via the grid library |
| Orange, blue and grey colour coding | Yes, via the grid library |
| Excel-style keyboard entry | Yes, via the grid library |
| Out-of-range values refused | Yes, in the grid and in the procedure |
| Ex 1: edit to screen in under 2 s | Unknown: Streamlit's rerun plus the component round trip must be measured |
| Ex 2: drill-down over about 3M cells | Server-side totals and slices loaded on demand; feasible but untested |

## Pros
* Less infrastructure: no Docker image, registry, compute pool or service.
* Python for the non-grid pages, so it's faster to build Settings, Accuracy and Reporting.
* Uses the Snowflake session Streamlit already provides.
* Expected to work on the trial account, subject to the first unknown below.

## Cons and risks
* **Unverified:** how fully SiS supports custom components today, including bundling the JS and network or sandbox restrictions. This must be checked first.
* Each edit triggers a Streamlit rerun. Latency and grid state (scroll position, focus) across reruns need testing.
* Less control over the request path than Plan B.
* Owner's-rights execution: `CURRENT_USER()` returns the owner, so identity must come from `st.user` (ADR-0007).

## Spike (days 1–2)
1. Deploy a minimal SiS app with the chosen grid as a custom component on the trial account.
2. Show the Exercise 1 layout with locked cells and colour coding.
3. Measure the round trip for one edit through a stub procedure.
4. Confirm `st.user` returns the planner's identity.

## Decision triggers
* **Choose if:** the component works in SiS and the edit round trip leaves enough headroom under 2 s.
* **Drop if:** custom components aren't supported or are too restricted in SiS, or reruns make edits too slow or lose grid state.
