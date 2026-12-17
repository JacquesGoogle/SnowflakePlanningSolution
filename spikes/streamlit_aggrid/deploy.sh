#!/bin/sh
# Deploys the AG Grid spike as its own app, PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE, from its own stage so a
# PLANNING_APP redeploy from @APP_STAGE never picks it up. Uses the default connection: sh spikes/streamlit_aggrid/deploy.sh
set -e
D=$(cd "$(dirname "$0")" && pwd)
STAGE=@PLANNING_DEMO.PLAN.SPIKE_STAGE/streamlit_aggrid

snow sql -q "CREATE STAGE IF NOT EXISTS PLANNING_DEMO.PLAN.SPIKE_STAGE DIRECTORY = (ENABLE = TRUE) ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')"

pip download -q --no-deps -d "$D/wheels" streamlit-aggrid==1.2.1.post2 python-decouple==3.8
snow stage copy "$D/streamlit_app.py" "$STAGE/" --overwrite
snow stage copy "$D/requirements.txt" "$STAGE/" --overwrite
snow stage copy "$D/../../app/frc_data.py" "$STAGE/" --overwrite
snow stage copy "$D/wheels/" "$STAGE/wheels/" --overwrite
snow sql -q "CREATE OR REPLACE STREAMLIT PLANNING_DEMO.PLAN.PLANNING_AGGRID_SPIKE
  FROM '$STAGE'
  MAIN_FILE = 'streamlit_app.py'
  QUERY_WAREHOUSE = COMPUTE_WH
  COMPUTE_POOL = PLANNING_POOL
  RUNTIME_NAME = 'SYSTEM\$ST_CONTAINER_RUNTIME_PY3_11'
  TITLE = 'AG Grid spike (Exercise 1)'"
