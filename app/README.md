# Planning app (Exercise 1; Exercise 2 engine)

* `streamlit_app.py`: page; `frc_component.py`: Custom Component v2 wrapper; `frc_grid.js/.css`: the grid; `frc_calc.js`: browser preview of the formulas; `frc_data.py`: Snowflake calls.
* Snowflake objects: `sql/` (run `snow sql -f sql/02_ex1_engine.sql`). Database `PLANNING_DEMO`, schema `PLAN`.
* Run locally: `python3 -m streamlit run app/streamlit_app.py` (uses the default Snowflake connection).
* Deployed as `PLANNING_DEMO.PLAN.PLANNING_APP` on container runtime (compute pool `PLANNING_POOL`, stage `APP_STAGE`).
* Tests: `python3 tests/test_ex1.py` (engine, five scripted tests), `python3 tests/test_ex1_ui.py` (browser, needs the app on :8000).
* Exercise 2 engine: `snow sql -f sql/03_schema_ex2.sql`, then `sql/04_ex2_data.sql` (3M cells, about 15 s), then `sql/05_ex2_engine.sql`. Version `V2027_FY`, scenario `S_FY_BASE` (ADR-0011).
* Exercise 2 tests: `python3 tests/test_ex2.py [--warehouse WH]` (11 spreads, 6 checks, about 2.5 min). Benchmarks: `python3 tests/bench_ex2.py sizes XSMALL SMALL MEDIUM`, `... concurrency` (both use `PLAN_BENCH_WH`, a standard Gen2 warehouse; ADR-0016).
* The Module B (Exercise 2) page isn't built yet.
* Spike (branch `spike/streamlit-aggrid`, ADR-0017): `spike_aggrid/` is the Exercise 1 grid on `streamlit-aggrid`, deployed as `PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE` by `sh app/spike_aggrid/deploy.sh`. UI test: `python3 tests/test_spike_aggrid_ui.py` (needs the spike on :8000).
