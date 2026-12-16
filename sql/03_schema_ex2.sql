USE SCHEMA PLANNING_DEMO.PLAN;

-- Exercise 2 schema (agents.md section 3). Leaves are whole € (ADR-0008); subtotals are never stored (ADR-0003).
-- Ex 2 runs in its own Jan-Dec version so the report matches Francesco's columns (ADR-0011).
DELETE FROM DIM_SCENARIO WHERE scenario_id = 'S_FY_BASE';
DELETE FROM DIM_VERSION WHERE version_id = 'V2027_FY';
INSERT INTO DIM_VERSION (version_id, version_name, start_month, end_month, actuals_cutoff_month)
  VALUES ('V2027_FY', 'FY 2027 Jan - Dec', '2027-01-01', '2027-12-01', '2026-12-01');
INSERT INTO DIM_SCENARIO (scenario_id, version_id, scenario_name, created_by)
  VALUES ('S_FY_BASE', 'V2027_FY', 'Baseline', 'system');

CREATE OR REPLACE TABLE DIM_COUNTRY (country_id VARCHAR PRIMARY KEY, country_name VARCHAR, sort_order INT,
  ref_full_year_k NUMBER(18,0));  -- Francesco's full-year €k, used only by the generator
INSERT INTO DIM_COUNTRY VALUES
 ('IT','Italy',1,12000),('UK','UK',2,10800),('FR','France',3,9600),('DE','Germany',4,8400),('ES','Spain',5,6000),
 ('NL','Netherlands',6,3600),('BE','Belgium',7,2400),('PL','Poland',8,1920),('SE','Sweden',9,1440),('CH','Switzerland',10,1200);

CREATE OR REPLACE TABLE DIM_CHANNEL (channel_id VARCHAR PRIMARY KEY, channel_name VARCHAR, sort_order INT);
INSERT INTO DIM_CHANNEL VALUES ('KA','Key accounts',1),('MT','Modern trade',2),('TT','Traditional trade',3);

CREATE OR REPLACE TABLE DIM_CATEGORY (category_id VARCHAR PRIMARY KEY, category_name VARCHAR, sort_order INT);
INSERT INTO DIM_CATEGORY VALUES ('DAIRY','Dairy',1),('BAKERY','Bakery',2),('BEVERAGES','Beverages',3),
 ('SNACKS','Snacks',4),('FROZEN','Frozen',5);

CREATE OR REPLACE TABLE DIM_BRAND (brand_id VARCHAR PRIMARY KEY, brand_name VARCHAR, category_id VARCHAR);
CREATE OR REPLACE TABLE DIM_CUSTOMER (customer_id VARCHAR PRIMARY KEY, customer_name VARCHAR, country_id VARCHAR,
  channel_id VARCHAR, lock_group VARCHAR);  -- lock_group 'T9': the 50 Italy customers Test 9 locks
CREATE OR REPLACE TABLE DIM_PRODUCT (product_id VARCHAR PRIMARY KEY, product_name VARCHAR, brand_id VARCHAR,
  category_id VARCHAR);
CREATE OR REPLACE TABLE DIM_MONTH (month_date DATE PRIMARY KEY, month_label VARCHAR, month_num INT, quarter INT,
  ref_season_k NUMBER(18,0));  -- Italy's €k per month in the brief; every country has the same seasonality
INSERT INTO DIM_MONTH
SELECT DATEADD(month, m-1, '2027-01-01'::DATE), TO_CHAR(DATEADD(month, m-1, '2027-01-01'::DATE), 'Mon'), m, CEIL(m/3), s
FROM (VALUES (1,850),(2,850),(3,1000),(4,950),(5,1000),(6,1050),(7,1000),(8,800),(9,1000),(10,1050),(11,1100),(12,1350)) v(m,s);

CREATE OR REPLACE TABLE FACT_SPREAD_PLAN (
  cell_id NUMBER(18,0) NOT NULL, version_id VARCHAR NOT NULL, scenario_id VARCHAR NOT NULL,
  country_id VARCHAR, channel_id VARCHAR, customer_id VARCHAR, category_id VARCHAR, brand_id VARCHAR, product_id VARCHAR,
  month_date DATE, sales_val NUMBER(18,0), ly_actuals NUMBER(18,0), is_locked BOOLEAN DEFAULT FALSE
) CLUSTER BY (version_id, scenario_id, country_id, month_date);

CREATE OR REPLACE TABLE SPREAD_JOURNAL (
  spread_id NUMBER(18,0) PRIMARY KEY, version_id VARCHAR, scenario_id VARCHAR,
  spread_timestamp TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(), user_name VARCHAR, filter_predicate VARCHAR,
  target_total NUMBER(18,0), status VARCHAR,
  method VARCHAR, method_used VARCHAR, old_total NUMBER(18,0), locked_total NUMBER(18,0), cells_in_slice NUMBER,
  cells_changed NUMBER, undone_by VARCHAR, undone_at TIMESTAMP_LTZ);
CREATE OR REPLACE TABLE SPREAD_JOURNAL_DETAIL (spread_id NUMBER(18,0), cell_id NUMBER(18,0), old_val NUMBER(18,0),
  new_val NUMBER(18,0));
CREATE OR REPLACE SEQUENCE SPREAD_SEQ;

-- One row per version x scenario. Every spread and undo updates its row first, so overlapping spreads
-- serialise: the second waits and then reads committed data (ADR-0013).
CREATE OR REPLACE TABLE SPREAD_LOCK (version_id VARCHAR, scenario_id VARCHAR, last_spread_id NUMBER(18,0),
  locked_by VARCHAR, locked_at TIMESTAMP_LTZ);
INSERT INTO SPREAD_LOCK (version_id, scenario_id) VALUES ('V2027_FY','S_FY_BASE');
