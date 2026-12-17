# ADR-0017: streamlit-aggrid spike: works only without JsCode, and misses the 2 s target; keep the custom grid

* **Status:** Proposed, 17 Dec 2026. The Snowsight check (below) is still to do.
* **Refines:** ADR-0010 (grid technology, Y1/Y5)

## Context
ADR-0010 chose a small vanilla-JS grid for Exercise 1 and left AG Grid or Glide open for Exercise 2. Snowflake-Labs' `snowflake-demo-streamlit` ("Bidirectional Custom Components") shows `streamlit-aggrid` running in Streamlit in Snowflake on the container runtime, so we tested whether it could replace or sit alongside the custom grid. The spike is kept in `spikes/streamlit_aggrid/` (code, test and rerun steps), tested by `spikes/streamlit_aggrid/test_ui.py`.

Two facts frame it:
* The Streamlit in Snowflake CSP "blocks front-end calls that are generally considered unsafe, such as eval()" and isn't configurable (Snowflake docs, Security overview). `streamlit-aggrid` turns every `JsCode` callback into a function with `new Function`, which the same CSP rule (`'unsafe-eval'`) covers. AG Grid's string expressions (`cellClassRules: "x > 0"`) use `new Function` too.
* AG Grid takes per-cell `editable` and `cellClass` only as booleans, static values or functions. Without functions, editability and colour are per column.

## What was built
`streamlit-aggrid` 1.2.1.post2 (AG Grid Community 34.3.1, `enable_enterprise_modules=False`), Exercise 1 FRC layout (lines × Oct–Dec + Total), calling the existing `SP_FRC_EDIT`. Two lock variants:
* **A, JsCode:** `editable` and `cellClass` callbacks give true per-cell locks and colours.
* **B, no JsCode:** month columns editable; colours from CSS keyed on AG Grid's `row-index` and `col-id` attributes (row order is fixed); `SP_FRC_EDIT` refuses edits to formula and actual cells and the grid reloads. Nothing is evaluated in the browser.

Packaging: the container runtime has no package index without an artifact repository or EAI, so the two wheels (`streamlit-aggrid`, `python-decouple`) ship in the app folder and `requirements.txt` points at them. Deployed as `PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE` from its own stage, `@SPIKE_STAGE/streamlit_aggrid` (`spikes/streamlit_aggrid/deploy.sh`), separate from `PLANNING_APP`.

## Results (local, headless Chromium, X-Small `COMPUTE_WH`, 17 Dec 2026; ranges cover all runs)
The CSP runs add `script-src 'self' 'unsafe-inline'` (no `'unsafe-eval'`) to the grid iframe, approximating the Snowflake CSP. The exact Snowflake header wasn't available to copy.

| Run | Test 1 figures | Locks (Test 5) | Colours incl. recalculated | Edit to screen |
| --- | --- | --- | --- | --- |
| A | Pass | Pass, in the grid | Pass | 1.80–2.79 s |
| A + CSP | Grid doesn't render: `EvalError … 'unsafe-eval'` at `new Function` in the JsCode parser | – | – | – |
| B | Pass | Pass, refused by Snowflake, value restored | Pass (needs remount, below) | 2.38–2.80 s |
| B + CSP | Pass | Pass, refused by Snowflake, value restored | Pass | 2.55–2.68 s |
| Custom grid (ADR-0010) | Pass | Pass, in the grid | Pass | ~0.1 s preview; ~2.6 s confirmed |

Other findings:
* `custom_css` is injected only when the grid mounts. To repaint the recalculated (blue) cells, variant B changes the grid key per edit, remounting the iframe. That costs about 0.5 s and drops the grid's focus and selection.
* `height=None` (auto height) renders a zero-height iframe in 1.2.1; a fixed height is needed.
* Every edit is a full round trip (grid → Python → `SP_FRC_EDIT` → rerun → grid). There is no instant browser preview, because computing one needs JsCode. So the 2 s screen target depends on the Snowflake call alone, which takes about 1.8 s on X-Small.
* In B, a planner can start typing into a locked cell before Snowflake refuses it. That falls short of the brief's "cannot type into formula, actual or Total cells", though Total stays locked because it is a column.

## Decision (proposed)
* Keep the custom grid (ADR-0010) for Exercise 1. `streamlit-aggrid` meets the requirements only through JsCode, which the Snowflake CSP blocks. The CSP-safe variant locks cells only after a round trip, needs a remount to repaint, and misses the 2 s target.
* For Exercise 2, if a library is needed (virtual scrolling of drill-downs, Y4), bundle AG Grid Community into our own Custom Component v2 instead of using `streamlit-aggrid`. Our own bundle passes real functions to AG Grid, so there is nothing to `eval`, and it keeps the instant browser preview.
* Don't use `streamlit-aggrid` with `allow_unsafe_jscode=True` in Snowflake.

## To confirm before accepting
* Open `PLANNING_AGGRID_SPIKE` in Snowsight and check: (1) the wheels install and the app starts; (2) variant A shows no grid or a CSP error in the browser console; (3) variant B passes Test 1 and Test 5; (4) the edit-to-screen time.

## Consequences
* No new runtime dependency for the main app. The spike app and `SPIKE_STAGE` can be dropped once this ADR is accepted; `spikes/streamlit_aggrid/` stays as the record.
* The spike was first deployed from `@APP_STAGE/aggrid_spike/`. It was moved to `SPIKE_STAGE` because `PLANNING_APP` is created from the root of `@APP_STAGE`, so a redeploy would have picked up the spike and its 5.7 MB wheel.
