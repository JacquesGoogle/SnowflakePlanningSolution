USE SCHEMA PLANNING_DEMO.PLAN;

-- Exercise 2 synthetic data: 10 countries x 500 customers x 50 products x 12 months = 3,000,000 leaf cells.
-- Deterministic (hash-based, no RANDOM), so a rerun produces identical data.
-- Every country x month ties exactly to Francesco's table: country full year x Italy's seasonality / 12,000.
-- Pinned Italy March cells: Esselunga . Product A = 12,000, Conad . Product B = 8,500, Customer 0587 . Product 312 = 300.

INSERT INTO DIM_BRAND
SELECT 'B' || LPAD(b, 2, '0'), 'Brand ' || LPAD(b, 2, '0'),
       DECODE(MOD(b-1, 5), 0,'DAIRY', 1,'BAKERY', 2,'BEVERAGES', 3,'SNACKS', 'FROZEN')
FROM (SELECT SEQ4()+1 AS b FROM TABLE(GENERATOR(ROWCOUNT => 20)));

INSERT INTO DIM_PRODUCT
SELECT 'P' || LPAD(p, 3, '0'),
       CASE p WHEN 1 THEN 'Product A' WHEN 2 THEN 'Product B'
              WHEN 499 THEN 'New product (relaunch)' WHEN 500 THEN 'New product (launch)' ELSE 'Product ' || p END,
       b.brand_id, b.category_id
FROM (SELECT SEQ4()+1 AS p FROM TABLE(GENERATOR(ROWCOUNT => 500))) g
JOIN DIM_BRAND b ON b.brand_id = 'B' || LPAD(MOD(g.p-1, 20)+1, 2, '0');

-- Customers C0001-C0500 UK, C0501-C1000 Italy, then the rest of DIM_COUNTRY by sort order.
-- Per country: 50 Key accounts, 200 Modern trade, 250 Traditional trade.
INSERT INTO DIM_CUSTOMER
SELECT 'C' || LPAD(c, 4, '0'),
       CASE c WHEN 501 THEN 'Esselunga' WHEN 502 THEN 'Conad' ELSE 'Customer ' || LPAD(c, 4, '0') END,
       DECODE(FLOOR((c-1)/500), 0,'UK', 1,'IT', 2,'FR', 3,'DE', 4,'ES', 5,'NL', 6,'BE', 7,'PL', 8,'SE', 'CH'),
       CASE WHEN MOD(c-1, 500) < 50 THEN 'KA' WHEN MOD(c-1, 500) < 250 THEN 'MT' ELSE 'TT' END,
       IFF(c BETWEEN 501 AND 1000 AND MOD(c-1, 10) = 5, 'T9', NULL)  -- 50 Italy customers across all 3 channels
FROM (SELECT SEQ4()+1 AS c FROM TABLE(GENERATOR(ROWCOUNT => 5000)));

INSERT INTO FACT_SPREAD_PLAN
WITH cust AS (
  SELECT TO_NUMBER(SUBSTR(customer_id, 2)) AS c, customer_id, country_id, channel_id,
         CASE channel_id WHEN 'KA' THEN 6 + 6*u WHEN 'MT' THEN 1.5 + 2*u ELSE 0.6 + 0.8*u END AS cw,
         CASE TO_NUMBER(SUBSTR(customer_id, 2)) WHEN 501 THEN 0 WHEN 502 THEN 1 WHEN 587 THEN 311
              ELSE MOD(ABS(HASH(customer_id, 'off')), 500) END AS off,
         MOD(ABS(HASH(customer_id, 'step')), 200) AS k
  FROM (SELECT *, MOD(ABS(HASH(customer_id, 'size')), 1000000)/1e6 AS u FROM DIM_CUSTOMER)
),
-- 50 distinct products per customer: (offset + j*step) mod 500 with step coprime to 500.
pairs AS (
  SELECT cu.*, MOD(cu.off + j.j * (10*FLOOR(cu.k/4) + DECODE(MOD(cu.k,4), 0,1, 1,3, 2,7, 9)), 500) + 1 AS p
  FROM cust cu CROSS JOIN (SELECT SEQ4() AS j FROM TABLE(GENERATOR(ROWCOUNT => 50))) j
),
prod AS (
  SELECT TO_NUMBER(SUBSTR(product_id, 2)) AS p, product_id, brand_id, category_id,
         EXP(0.8*(MOD(ABS(HASH(product_id,'a')),1000000)/1e6 + MOD(ABS(HASH(product_id,'b')),1000000)/1e6
               + MOD(ABS(HASH(product_id,'c')),1000000)/1e6 - 1.5)) AS pw
  FROM DIM_PRODUCT
),
cells AS (
  SELECT pr.c, pr.customer_id, pr.country_id, pr.channel_id, d.product_id, d.brand_id, d.category_id, d.p,
         m.month_date, m.month_num, m.ref_season_k,
         pr.cw * d.pw * (0.8 + 0.4*MOD(ABS(HASH(pr.c, d.p, m.month_num, 'n')),1000000)/1e6) AS w,
         MOD(ABS(HASH(pr.c, d.p, m.month_num, 'k')), 1000) AS hk,
         CASE WHEN d.p IN (499, 500) THEN 'NEW'
              WHEN m.month_num = 3 AND (pr.c, d.p) IN ((501,1),(502,2),(587,312)) THEN 'PIN'
              WHEN hk < 30 THEN 'ZERO' WHEN hk < 50 THEN 'TINY' ELSE 'NORM' END AS kind,
         CASE WHEN kind = 'PIN' THEN DECODE(pr.c, 501,12000, 502,8500, 300)
              WHEN kind = 'TINY' THEN 1 + MOD(hk, 9) END AS fixed_val
  FROM pairs pr JOIN prod d ON d.p = pr.p CROSS JOIN DIM_MONTH m
),
scaled AS (
  SELECT c.*, co.ref_full_year_k * c.ref_season_k / 12 AS target,
         SUM(COALESCE(fixed_val,0)) OVER (PARTITION BY c.country_id, c.month_date) AS fixed_sum,
         SUM(IFF(kind='NORM', w, 0)) OVER (PARTITION BY c.country_id, c.month_date) AS w_sum,
         w * (target - fixed_sum) / w_sum AS raw
  FROM cells c JOIN DIM_COUNTRY co ON co.country_id = c.country_id
),
lr AS (  -- largest remainder per country x month so the generated data ties exactly
  SELECT s.*, FLOOR(raw) AS fl,
         target - fixed_sum - SUM(IFF(kind='NORM', FLOOR(raw), 0)) OVER (PARTITION BY country_id, month_date) AS shortfall,
         IFF(kind='NORM', ROW_NUMBER() OVER (PARTITION BY country_id, month_date
                                              ORDER BY IFF(kind='NORM', raw - FLOOR(raw), -1) DESC, c, p), NULL) AS rn
  FROM scaled s
)
SELECT (c*1000 + p)*100 + month_num AS cell_id, 'V2027_FY', 'S_FY_BASE',
       country_id, channel_id, customer_id, category_id, brand_id, product_id, month_date,
       CASE kind WHEN 'NORM' THEN fl + IFF(rn <= shortfall, 1, 0) WHEN 'PIN' THEN fixed_val WHEN 'TINY' THEN fixed_val
            ELSE 0 END AS sales_val,
       CASE WHEN p = 500 OR MOD(ABS(HASH(c, p, month_num, 'ly')), 100) < 2 THEN 0
            ELSE ROUND(COALESCE(fixed_val, raw) * (0.85 + 0.2*MOD(ABS(HASH(c, p, month_num, 'f')),1000000)/1e6)) END,
       FALSE
FROM lr
ORDER BY country_id, month_date, customer_id, product_id;

-- Test fixture: baseline for resetting between scripted tests (not used for undo, ADR-0004). A plain copy, not a
-- CLONE, so that SP_SPREAD_RESET never turns the plan table into a clone (ADR-0019).
CREATE OR REPLACE TABLE FACT_SPREAD_BASELINE LIKE FACT_SPREAD_PLAN;
INSERT INTO FACT_SPREAD_BASELINE SELECT * FROM FACT_SPREAD_PLAN;
