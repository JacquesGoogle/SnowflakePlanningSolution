# Planning app (Module A: Exercise 1; Module B: Exercise 2)

* **Pages:** `streamlit_app.py` holds the navigation, with Planning > Module A and Module B.
* **Module A (Exercise 1):**
  * `module_a.py`: the page.
  * `frc_component.py`: Custom Component v2 wrapper.
  * `frc_grid.js/.css`: the grid.
  * `frc_calc.js`: browser preview of the formulas.
  * `frc_data.py`: Snowflake calls and planner identity.
* **Module B (Exercise 2):**
  * `module_b.py`: the page.
  * `spread_component.py`: the wrapper.
  * `spread_grid.js/.css`: country × month grid with instant row, Full year and Total scaling, undo and tie-out badge.
  * `spread_data.py`: `SP_SPREAD`, `SP_UNDO_SPREAD`, report and breakdown queries.
  * Only aggregates reach the browser (ADR-0018).
* **Snowflake objects:** `sql/` (Exercise 1: `snow sql -f sql/02_ex1_engine.sql`). Database `PLANNING_DEMO`, schema `PLAN`.
* **Run locally:** `python3 -m streamlit run app/streamlit_app.py` (uses the default Snowflake connection). Module B is at `/module_b`.
* **Deployed** as `PLANNING_DEMO.PLAN.PLANNING_APP` on the container runtime (compute pool `PLANNING_POOL`).
  * The app runs from a committed version, not from `APP_STAGE` directly.
  * To deploy, copy each app file to `@PLANNING_DEMO.PLAN.APP_STAGE` (the source) and to `'snow://streamlit/PLANNING_DEMO.PLAN.PLANNING_APP/versions/live/'` with `snow stage copy <file> <target> --overwrite`.
  * Then run `ALTER STREAMLIT PLANNING_DEMO.PLAN.PLANNING_APP COMMIT`. If there is no live version, run `ALTER STREAMLIT ... ADD LIVE VERSION FROM LAST` first.
  * `VERSION$2` (17 Dec 2026) has both modules.
* **Exercise 1 tests:**
  * `python3 tests/test_ex1.py`: engine, five scripted tests.
  * `python3 tests/test_ex1_ui.py`: browser test, needs the app on :8000.
* **Exercise 2 setup:**
  * Run `snow sql -f sql/03_schema_ex2.sql`, then `sql/04_ex2_data.sql` (3M cells, about 20 s), then `sql/05_ex2_engine.sql`.
  * Run `03` before `04` every time: `04` appends to the tables `03` recreates.
  * Version `V2027_FY`, scenario `S_FY_BASE` (ADR-0011).
* **Exercise 2 tests:**
  * `python3 tests/test_ex2.py [--warehouse WH]`: 11 spreads, 6 checks, about 2.5 min.
  * `python3 tests/test_ex2_ui.py`: Module B in Chromium (Francesco's Italy 13,200, undo, a month spread, refusals, breakdowns); needs the app on :8000.
* **Exercise 2 benchmarks** (both use `PLAN_BENCH_WH`, a standard Gen2 warehouse; ADR-0016):
  * `python3 tests/bench_ex2.py sizes XSMALL SMALL MEDIUM`.
  * `... concurrency`.
  * `... credits` reconciles metering, which lags up to 3 h.
* **Exercise 2 fixture:** `SP_SPREAD_RESET()` restores the baseline in place. Don't recreate `FACT_SPREAD_PLAN` with `CLONE`: a clone has reclustering off, and its spreads run 1.5–2× slower (ADR-0019).
* Alternatives tried and not adopted (e.g. `streamlit-aggrid`, ADR-0017) are in `../spikes/`, not here.
