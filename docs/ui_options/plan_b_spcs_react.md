# Plan B: React app on Snowpark Container Services (SPCS)

* **Status:** Deferred (ADR-0010). Revisit only if a Plan A trigger is hit or requirements outgrow Streamlit.
* **Owner:** Yanny, with Sam for the environment
* **Related:** `plan_a_streamlit_custom_component.md`, `plan_c_data_editor_transposed.md`

## Summary
A full web app running in a container inside Snowflake. It has a React front end with a grid library (AG Grid Community, Glide Data Grid or similar) and a small API service that calls Snowflake procedures and queries. It's served from an SPCS service endpoint.

## How it works
1. The planner opens the SPCS endpoint. Snowflake handles sign-in, and the app reads the planner's identity from the request (to confirm, Y3).
2. React renders the grid. Locked cells refuse typing.
3. An edit goes to the API, which calls the writeback procedure with the edit and the identity (ADR-0005, ADR-0007).
4. The API returns the recalculated slice, and React updates only the changed cells, with no page rerun.

## Meets the brief?
| Requirement | Plan B |
| --- | --- |
| Original report layout | Yes |
| Per-cell locks; locked cells can't be typed into | Yes |
| Orange, blue and grey colour coding | Yes |
| Excel-style keyboard entry | Yes |
| Out-of-range values refused | Yes, in the grid and in the procedure |
| Ex 1: edit to screen in under 2 s | Likely best of the three options: direct API call, no rerun, partial redraw. Must be measured |
| Ex 2: drill-down over about 3M cells | Full control over loading slices on demand, caching and progress display during spreads |

## Pros
* Most control over the UI, the request path and latency.
* A normal web stack: easy to give it an Excel-like feel, plus concurrency prompts and undo controls.
* Strongest demo of "Excel-grade planning natively in Snowflake".

## Cons and risks
* **Environment:** SPCS may not be usable on our trial account. Its tutorials list trial accounts as unsupported, and this needs confirming with Sam (S1). If so, Plan B waits for the SDG account.
* More setup: Docker image, image repository, compute pool, service specification, and possibly network rules.
* More code: an API layer plus a front end, all in a 12-day build.
* The compute pool runs while the app is up, so it adds to the 20-planner cost model.

## Spike (days 1–2)
1. Confirm with Sam whether SPCS works on the trial account or when the SDG account is available.
2. Deploy a hello-world React app with the grid on SPCS.
3. Show the Exercise 1 layout with locks and colour coding.
4. Measure one edit's round trip through a stub procedure.
5. Confirm how the planner identity is read from the request.

## Decision triggers
* **Choose if:** SPCS is available in time and the build fits the 12 days.
* **Drop or defer if:** SPCS isn't available until late in the build, or the setup and API work crowd out the engines.
