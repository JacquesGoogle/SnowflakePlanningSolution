CREATE DATABASE IF NOT EXISTS PLANNING_DEMO;
CREATE SCHEMA IF NOT EXISTS PLANNING_DEMO.PLAN;
USE SCHEMA PLANNING_DEMO.PLAN;
CREATE OR REPLACE TABLE DIM_VERSION (version_id VARCHAR PRIMARY KEY, version_name VARCHAR, start_month DATE, end_month DATE, actuals_cutoff_month DATE, created_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
CREATE OR REPLACE TABLE DIM_SCENARIO (scenario_id VARCHAR PRIMARY KEY, version_id VARCHAR, scenario_name VARCHAR, base_scenario_id VARCHAR, status VARCHAR DEFAULT 'Draft', created_by VARCHAR, created_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
CREATE OR REPLACE TABLE FACT_FRC_PLAN (version_id VARCHAR, scenario_id VARCHAR, brand_id VARCHAR, customer_id VARCHAR, month_date DATE, line_item VARCHAR, value FLOAT, is_actual BOOLEAN DEFAULT FALSE, updated_by VARCHAR, updated_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP());
CREATE OR REPLACE TABLE FRC_AUDIT_LOG (edit_id NUMBER AUTOINCREMENT, version_id VARCHAR, scenario_id VARCHAR, user_name VARCHAR, edited_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(), brand_id VARCHAR, customer_id VARCHAR, month_date DATE, line_item VARCHAR, old_value FLOAT, new_value FLOAT);
INSERT INTO DIM_VERSION (version_id, version_name, start_month, end_month, actuals_cutoff_month) VALUES ('V2026_10','Oct 2026 - Sep 2027','2026-10-01','2027-09-01','2026-09-01');
INSERT INTO DIM_SCENARIO (scenario_id, version_id, scenario_name, created_by) VALUES ('S_BASE','V2026_10','Baseline','system');
-- Baseline inputs from reference/Exercise_1_The_Report_FRC.xlsx (Oct opening Total BO = 146).
CREATE OR REPLACE TABLE FRC_BASELINE_INPUT (month_date DATE, line_item VARCHAR, value FLOAT);
INSERT INTO FRC_BASELINE_INPUT (month_date, line_item, value)
SELECT md::DATE, k, val FROM (VALUES
 ('2026-10-01','pct_blocked_bo',0.02),('2026-11-01','pct_blocked_bo',0.03),('2026-12-01','pct_blocked_bo',0.04),
 ('2026-10-01','pct_bor',0.65),('2026-11-01','pct_bor',0.65),('2026-12-01','pct_bor',0.65),
 ('2026-10-01','total_o',1121),('2026-11-01','total_o',1510),('2026-12-01','total_o',1168),
 ('2026-10-01','pct_blocked_o',0.08),('2026-11-01','pct_blocked_o',0.14),('2026-12-01','pct_blocked_o',0.22),
 ('2026-10-01','pct_delper',0.65),('2026-11-01','pct_delper',0.65),('2026-12-01','pct_delper',0.65),
 ('2026-10-01','price',90),('2026-11-01','price',90),('2026-12-01','price',90),
 ('2026-10-01','pct_returns',0.06),('2026-11-01','pct_returns',0.06),('2026-12-01','pct_returns',0.03),
 ('2026-10-01','markdown',0),('2026-11-01','markdown',0),('2026-12-01','markdown',0),
 ('2026-10-01','pct_bonus',0),('2026-11-01','pct_bonus',0),('2026-12-01','pct_bonus',0),
 ('2026-10-01','total_bo',146)) v(md,k,val);
