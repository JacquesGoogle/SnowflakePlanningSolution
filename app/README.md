# Planning app (Exercise 1 so far)

* `streamlit_app.py`: page; `frc_component.py`: Custom Component v2 wrapper; `frc_grid.js/.css`: the grid; `frc_calc.js`: browser preview of the formulas; `frc_data.py`: Snowflake calls.
* Snowflake objects: `sql/` (run `snow sql -f sql/02_ex1_engine.sql`). Database `PLANNING_DEMO`, schema `PLAN`.
* Run locally: `python3 -m streamlit run app/streamlit_app.py` (uses the default Snowflake connection).
* Deployed as `PLANNING_DEMO.PLAN.PLANNING_APP` on container runtime (compute pool `PLANNING_POOL`, stage `APP_STAGE`).
* Tests: `python3 tests/test_ex1.py` (engine, five scripted tests), `python3 tests/test_ex1_ui.py` (browser, needs the app on :8000).
