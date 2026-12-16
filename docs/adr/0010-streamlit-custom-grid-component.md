# ADR-0010: Streamlit in Snowflake with a custom grid component (Plan A)

* **Status:** Accepted, 16 Dec 2026. Subject to the Plan A spike passing.
* **Refines:** ADR-0006 (settles the grid technology)

## Context
ADR-0006 left the grid technology open between Plan A (SiS plus a custom grid component), Plan B (React on SPCS) and Plan C (transposed `st.data_editor`). We asked Yanny (open question Y2).

Yanny's advice, 16 Dec 2026 (summarised):
* He has built a React app on SPCS but is not a Streamlit expert.
* A full SPCS React app is more than this stage needs.
* He recommends Streamlit with a custom grid component.
* SPCS React is worth revisiting only if requirements outgrow what Streamlit can handle. On the current requirements he expects Streamlit to be enough.

This matches our own constraints: SPCS is probably unavailable on the trial account (S1), and Plan B adds a container, compute pool and API layer to a 12-day build.

## Decision
* Build the UI as Plan A: Streamlit in Snowflake, with the report grid as a custom Streamlit component wrapping a free JS grid (choice still open, Y1).
* Plan B (SPCS React) is deferred, not rejected. It is reconsidered only if a trigger below is hit.
* Plan C stays the day-1 screen for engine testing and the fallback if the Plan A spike fails.

## Triggers to revisit Plan B
* SiS cannot load or run the custom component (bundling, sandbox or network restrictions).
* Edit-to-screen latency, after tuning, cannot meet the 2 s Exercise 1 target because of Streamlit reruns.
* Reruns lose grid state (scroll, focus, selection) in a way that can't be worked around.
* New requirements Streamlit can't reasonably serve, e.g. live multi-planner updates or right-click locking at scale.

## Consequences
* No Docker image, registry, compute pool or service for the MVP; no dependency on SPCS being on the trial account.
* Yanny's SPCS experience does not transfer directly to the component work; his input on Streamlit internals is limited, so the spike carries the risk.
* Identity comes from `st.user` (ADR-0007).

## Spike results (16 Dec 2026)
* **Custom Components v2 need the container runtime.** The docs list v2 as not supported on the warehouse runtime, so Plan A runs on a compute pool, which means SPCS is needed after all. `CREATE COMPUTE POOL` succeeds on the current account (S1 answered for this account; the SDG account is still to be confirmed).
* **Grid (Y1):** a small vanilla-JS grid (`app/frc_grid.js`, about 240 lines) delivered as an inline v2 component. No grid library to bundle, no licence, no CDN. AG Grid or Glide remain options for Exercise 2 if the screen needs virtualised scrolling.
* **Works locally in Chromium:** per-cell locks, orange/grey/blue colouring, keyboard entry, Test 1 and Test 5 through the UI, with the real user in the audit log.
* **Latency:** the browser recalculates instantly (about 0.1 s to screen). The authoritative Snowflake confirmation takes about 1.8 s in the procedure and about 2.6 s end to end from the sandbox on an X-Small warehouse. The instant preview is what meets the 2 s screen target; the confirmed figure is reported separately. Python stored procedures carry about 1.7 s of fixed overhead, so the engine is SQL-only.
* **Not yet verified:** the deployed container-runtime app (package availability, `st.user`, component loading) has not been opened in Snowsight.
