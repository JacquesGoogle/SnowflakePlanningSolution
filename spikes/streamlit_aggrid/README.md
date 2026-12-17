# Spike: Exercise 1 grid on streamlit-aggrid

**Question:** Can `streamlit-aggrid` (AG Grid Community), which Snowflake-Labs shows running in Streamlit in Snowflake, replace or sit alongside the custom grid in `app/` (ADR-0010)?

**Outcome (17 Dec 2026):** not adopted. Findings, measurements and the decision are in [ADR-0017](../../docs/adr/0017-streamlit-aggrid-spike.md), which stays Proposed until the deployed app has been checked in Snowsight.
* Variant A (JsCode per-cell locks) passes everything, but the grid doesn't render under an eval-blocking CSP.
* Variant B (no JsCode) passes under that CSP, but locks only via a Snowflake round trip, needs a remount per edit and takes 2.4–2.8 s edit to screen.
* Keep the custom grid. If Exercise 2 needs a library, bundle AG Grid Community into our own Custom Component v2.

## Files
| File | Purpose |
| --- | --- |
| `streamlit_app.py` | The spike app. Sidebar switches lock variant A / B. Uses `app/frc_data.py` and `SP_FRC_EDIT`. |
| `requirements.txt` | Points at the wheels; the container runtime has no package index. |
| `deploy.sh` | Downloads the wheels and deploys `PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE` from `@SPIKE_STAGE/streamlit_aggrid`. |
| `test_ui.py` | Playwright: Exercise 1 Tests 1 and 5 for both variants, with and without an eval-blocking CSP. |

## Rerun
```
pip install streamlit-aggrid==1.2.1.post2
python3 -m streamlit run spikes/streamlit_aggrid/streamlit_app.py --server.port 8000
python3 spikes/streamlit_aggrid/test_ui.py        # resets V2026_10 / S_BASE before and after
sh spikes/streamlit_aggrid/deploy.sh               # Snowflake copy
```

## Clean up
When ADR-0017 is accepted: `DROP STREAMLIT PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE; DROP STAGE PLANNING_DEMO.PLAN.SPIKE_STAGE;` (only if no other spike uses the stage). Keep this folder as the record.
