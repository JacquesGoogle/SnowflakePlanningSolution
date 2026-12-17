USE SCHEMA PLANNING_DEMO.PLAN;

-- Exercise 2 engine, SQL scripting only (ADR-0005): spread, undo, locks and the report.
-- A slice is a structured filter object, never raw SQL:
--   {country_id, channel_id, customer_id, category_id, brand_id, product_id, month_from, month_to, customer_ids:[...]}
-- Missing keys mean "all". Unknown keys are refused so a typo can never widen a spread to the whole plan.
-- The same slice predicate appears in each statement; Snowflake scripting has no macros and a UDF would stop pruning.

-- Report reads: every subtotal is a SUM over the leaves (ADR-0003). Nothing here is stored.
CREATE OR REPLACE VIEW VW_SPREAD_COUNTRY_MONTH AS
SELECT version_id, scenario_id, country_id, month_date, SUM(sales_val) AS net_sales, COUNT(*) AS cells
FROM FACT_SPREAD_PLAN GROUP BY version_id, scenario_id, country_id, month_date;

-- Country x month with the Full year column (month_key 'FY') and the Total row (country_id 'TOTAL').
CREATE OR REPLACE VIEW VW_SPREAD_REPORT AS
SELECT version_id, scenario_id,
       IFF(GROUPING(country_id) = 1, 'TOTAL', country_id) AS country_id,
       IFF(GROUPING(month_date) = 1, 'FY', TO_CHAR(month_date, 'YYYY-MM-DD')) AS month_key,
       SUM(sales_val) AS net_sales
FROM FACT_SPREAD_PLAN
GROUP BY GROUPING SETS ((version_id, scenario_id, country_id, month_date), (version_id, scenario_id, country_id),
                        (version_id, scenario_id, month_date), (version_id, scenario_id));

CREATE OR REPLACE VIEW VW_SPREAD_BY_CHANNEL AS
SELECT version_id, scenario_id, country_id, month_date, channel_id, SUM(sales_val) AS net_sales, COUNT(*) AS cells
FROM FACT_SPREAD_PLAN GROUP BY ALL;
CREATE OR REPLACE VIEW VW_SPREAD_BY_CATEGORY AS
SELECT version_id, scenario_id, country_id, month_date, category_id, SUM(sales_val) AS net_sales, COUNT(*) AS cells
FROM FACT_SPREAD_PLAN GROUP BY ALL;
CREATE OR REPLACE VIEW VW_SPREAD_BY_BRAND AS
SELECT version_id, scenario_id, country_id, month_date, category_id, brand_id, SUM(sales_val) AS net_sales,
       COUNT(*) AS cells
FROM FACT_SPREAD_PLAN GROUP BY ALL;
CREATE OR REPLACE VIEW VW_SPREAD_BY_CUSTOMER AS
SELECT version_id, scenario_id, country_id, month_date, channel_id, customer_id, SUM(sales_val) AS net_sales,
       COUNT(*) AS cells, COUNT_IF(is_locked) AS locked_cells
FROM FACT_SPREAD_PLAN GROUP BY ALL;

CREATE OR REPLACE PROCEDURE SP_SPREAD_REPORT(P_VERSION VARCHAR, P_SCENARIO VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
AS
$$
DECLARE
  v_rep VARIANT;
BEGIN
  SELECT OBJECT_AGG(country_id, m) INTO :v_rep FROM (
    SELECT country_id, OBJECT_AGG(month_key, net_sales::VARIANT) AS m FROM VW_SPREAD_REPORT
    WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO GROUP BY country_id);
  RETURN OBJECT_CONSTRUCT('ok', TRUE, 'report', :v_rep);
END;
$$;

-- Spread a target (whole €) over the leaves of a slice.
-- P_METHOD 'PROPORTIONAL': locked cells hold; unlocked cells scale by (target - locked) / (old - locked).
--   If the unlocked base is 0 it falls back to zero-base. 'ZERO_BASE': spread by ly_actuals, or evenly if none.
-- Rounding: exact integer largest remainder (ADR-0008), so the slice ties to the target to the euro.
CREATE OR REPLACE PROCEDURE SP_SPREAD(
  P_VERSION VARCHAR, P_SCENARIO VARCHAR, P_USER VARCHAR, P_FILTER VARIANT, P_TARGET NUMBER(18,0), P_METHOD VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
AS
$$
DECLARE
  t0 TIMESTAMP_LTZ;
  v_bad VARCHAR;
  f_country VARCHAR; f_channel VARCHAR; f_customer VARCHAR; f_category VARCHAR; f_brand VARCHAR; f_product VARCHAR;
  f_from DATE; f_to DATE; f_custs ARRAY;
  v_id NUMBER(18,0);
  n_cells NUMBER; n_unlocked NUMBER; old_total NUMBER(18,0); locked_total NUMBER(18,0);
  base_unlocked NUMBER(18,0); ly_unlocked NUMBER(18,0);
  v_method VARCHAR; v_free NUMBER(18,0); v_bsum NUMBER(18,0);
  n_changed NUMBER; new_total NUMBER(18,0);
  v_rep VARIANT;
BEGIN
  IF (:P_METHOD NOT IN ('PROPORTIONAL', 'ZERO_BASE')) THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Unknown method ' || COALESCE(:P_METHOD, 'NULL'));
  END IF;
  IF (:P_TARGET IS NULL OR :P_TARGET < 0) THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Target must be a whole number of euros, 0 or more');
  END IF;
  -- One round trip for the id, the start time and the unknown-key check (each small statement costs ~40 ms).
  SELECT s.id, SYSDATE(), k.bad INTO :v_id, :t0, :v_bad
  FROM (SELECT SPREAD_SEQ.NEXTVAL AS id) s,
       (SELECT LISTAGG(key, ', ') AS bad FROM TABLE(FLATTEN(INPUT => :P_FILTER))
        WHERE key NOT IN ('country_id','channel_id','customer_id','category_id','brand_id','product_id',
                          'month_from','month_to','customer_ids')) k;
  IF (:v_bad <> '') THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Unknown slice key(s): ' || :v_bad);
  END IF;
  f_country := GET(:P_FILTER, 'country_id')::VARCHAR;   f_channel := GET(:P_FILTER, 'channel_id')::VARCHAR;
  f_customer := GET(:P_FILTER, 'customer_id')::VARCHAR; f_category := GET(:P_FILTER, 'category_id')::VARCHAR;
  f_brand := GET(:P_FILTER, 'brand_id')::VARCHAR;       f_product := GET(:P_FILTER, 'product_id')::VARCHAR;
  f_from := COALESCE(GET(:P_FILTER, 'month_from')::DATE, '1900-01-01'::DATE);
  f_to := COALESCE(GET(:P_FILTER, 'month_to')::DATE, '9999-12-01'::DATE);
  f_custs := GET(:P_FILTER, 'customer_ids')::ARRAY;

  BEGIN TRANSACTION;
  -- Serialise spreads on this version x scenario: a second planner waits here, then reads committed data (ADR-0013).
  UPDATE SPREAD_LOCK SET last_spread_id = :v_id, locked_by = :P_USER, locked_at = CURRENT_TIMESTAMP()
    WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO;
  IF (SQLROWCOUNT = 0) THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Unknown version/scenario ' || :P_VERSION || '/' || :P_SCENARIO);
  END IF;

  SELECT COUNT(*), COUNT_IF(NOT is_locked), COALESCE(SUM(sales_val), 0), COALESCE(SUM(IFF(is_locked, sales_val, 0)), 0),
         COALESCE(SUM(IFF(is_locked, 0, sales_val)), 0), COALESCE(SUM(IFF(is_locked, 0, ly_actuals)), 0)
    INTO :n_cells, :n_unlocked, :old_total, :locked_total, :base_unlocked, :ly_unlocked
  FROM FACT_SPREAD_PLAN
  WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO
    AND (:f_country IS NULL OR country_id = :f_country) AND (:f_channel IS NULL OR channel_id = :f_channel)
    AND (:f_customer IS NULL OR customer_id = :f_customer) AND (:f_category IS NULL OR category_id = :f_category)
    AND (:f_brand IS NULL OR brand_id = :f_brand) AND (:f_product IS NULL OR product_id = :f_product)
    AND month_date BETWEEN :f_from AND :f_to
    AND (:f_custs IS NULL OR ARRAY_CONTAINS(customer_id::VARIANT, :f_custs));

  IF (n_cells = 0) THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'The slice has no cells');
  END IF;
  IF (:P_TARGET < locked_total) THEN  -- F5 assumption: reject (ADR-0012)
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Target ' || :P_TARGET || ' is below the locked cells in the slice (' ||
      locked_total || '). Unlock cells or raise the target.', 'locked_total', locked_total);
  END IF;
  IF (n_unlocked = 0) THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', :P_TARGET = locked_total, 'error',
      IFF(:P_TARGET = locked_total, NULL, 'Every cell in the slice is locked'), 'cells_changed', 0);
  END IF;

  v_free := :P_TARGET - locked_total;
  v_method := CASE WHEN :P_METHOD = 'PROPORTIONAL' AND base_unlocked > 0 THEN 'PROPORTIONAL'
                   WHEN ly_unlocked > 0 THEN 'ZERO_BASE_LY' ELSE 'ZERO_BASE_EVEN' END;
  v_bsum := CASE v_method WHEN 'PROPORTIONAL' THEN base_unlocked WHEN 'ZERO_BASE_LY' THEN ly_unlocked ELSE n_unlocked END;

  -- new = floor(b * free / bsum), then +1 for the `shortfall` cells with the largest remainders.
  -- r = b*free - fl*bsum is the exact integer remainder numerator (all share the denominator bsum).
  -- One multi-table insert writes the detail rows (changed cells only) and the journal header (rn = 1).
  INSERT ALL
    WHEN nv <> sales_val THEN INTO SPREAD_JOURNAL_DETAIL (spread_id, cell_id, old_val, new_val)
      VALUES (sid, cell_id, sales_val, nv)
    WHEN rn = 1 THEN INTO SPREAD_JOURNAL (spread_id, version_id, scenario_id, user_name, filter_predicate,
        target_total, status, method, method_used, old_total, locked_total, cells_in_slice, cells_changed)
      VALUES (sid, ver, scen, usr, fp, tgt, 'APPLIED', meth, meth_used, old_t, lock_t, n_cells, n_changed)
  SELECT :v_id AS sid, :P_VERSION AS ver, :P_SCENARIO AS scen, :P_USER AS usr, TO_JSON(:P_FILTER) AS fp,
         :P_TARGET AS tgt, :P_METHOD AS meth, :v_method AS meth_used, :old_total AS old_t, :locked_total AS lock_t,
         :n_cells AS n_cells, cell_id, sales_val, nv, rn, COUNT_IF(nv <> sales_val) OVER () AS n_changed
  FROM (
    SELECT cell_id, sales_val, ROW_NUMBER() OVER (ORDER BY r DESC, cell_id) AS rn,
           fl + IFF(rn <= :v_free - SUM(fl) OVER (), 1, 0) AS nv
    FROM (
      SELECT cell_id, sales_val, b, fl0 + IFF(b * :v_free - fl0 * :v_bsum < 0, -1, 0) AS fl,
             b * :v_free - (fl0 + IFF(b * :v_free - fl0 * :v_bsum < 0, -1, 0)) * :v_bsum AS r
      FROM (
        SELECT cell_id, sales_val, b, FLOOR(b * :v_free / :v_bsum) AS fl0
        FROM (
          SELECT cell_id, sales_val,
                 CASE :v_method WHEN 'PROPORTIONAL' THEN sales_val WHEN 'ZERO_BASE_LY' THEN ly_actuals ELSE 1 END::NUMBER(38,0) AS b
          FROM FACT_SPREAD_PLAN
          WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO AND NOT is_locked
            AND (:f_country IS NULL OR country_id = :f_country) AND (:f_channel IS NULL OR channel_id = :f_channel)
            AND (:f_customer IS NULL OR customer_id = :f_customer) AND (:f_category IS NULL OR category_id = :f_category)
            AND (:f_brand IS NULL OR brand_id = :f_brand) AND (:f_product IS NULL OR product_id = :f_product)
            AND month_date BETWEEN :f_from AND :f_to
            AND (:f_custs IS NULL OR ARRAY_CONTAINS(customer_id::VARIANT, :f_custs))))));
  n_changed := SQLROWCOUNT - 1;

  UPDATE FACT_SPREAD_PLAN f SET sales_val = d.new_val
  FROM SPREAD_JOURNAL_DETAIL d
  WHERE d.spread_id = :v_id AND f.cell_id = d.cell_id
    AND f.version_id = :P_VERSION AND f.scenario_id = :P_SCENARIO
    AND (:f_country IS NULL OR f.country_id = :f_country) AND f.month_date BETWEEN :f_from AND :f_to;

  -- Authoritative tie-out (check 1) inside the transaction: never commit a spread that does not tie.
  SELECT COALESCE(SUM(sales_val), 0) INTO :new_total
  FROM FACT_SPREAD_PLAN
  WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO
    AND (:f_country IS NULL OR country_id = :f_country) AND (:f_channel IS NULL OR channel_id = :f_channel)
    AND (:f_customer IS NULL OR customer_id = :f_customer) AND (:f_category IS NULL OR category_id = :f_category)
    AND (:f_brand IS NULL OR brand_id = :f_brand) AND (:f_product IS NULL OR product_id = :f_product)
    AND month_date BETWEEN :f_from AND :f_to
    AND (:f_custs IS NULL OR ARRAY_CONTAINS(customer_id::VARIANT, :f_custs));
  IF (new_total <> :P_TARGET) THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Tie-out failed: slice ' || new_total || ' vs target ' || :P_TARGET);
  END IF;

  COMMIT;

  -- Same query as SP_SPREAD_REPORT, inlined to save a nested CALL.
  SELECT OBJECT_AGG(country_id, m) INTO :v_rep FROM (
    SELECT country_id, OBJECT_AGG(month_key, net_sales::VARIANT) AS m FROM VW_SPREAD_REPORT
    WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO GROUP BY country_id);
  RETURN OBJECT_CONSTRUCT('ok', TRUE, 'spread_id', v_id, 'method_used', v_method, 'target', :P_TARGET,
    'old_total', old_total, 'new_total', new_total, 'locked_total', locked_total, 'cells_in_slice', n_cells,
    'cells_changed', n_changed, 'tie_out', new_total = :P_TARGET,
    'server_ms', DATEDIFF('millisecond', t0, SYSDATE()), 'report', v_rep);
EXCEPTION
  WHEN OTHER THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', SQLERRM, 'sqlcode', SQLCODE);
END;
$$;

-- Undo one spread from its journal (ADR-0004). Never Time Travel.
-- Only cells still holding this spread's value are restored. If a later spread changed any of them,
-- the undo is refused and names that spread: undo overlapping spreads last-in, first-out (ADR-0013).
CREATE OR REPLACE PROCEDURE SP_UNDO_SPREAD(P_SPREAD_ID NUMBER(18,0), P_USER VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
AS
$$
DECLARE
  t0 TIMESTAMP_LTZ DEFAULT SYSDATE();
  v_version VARCHAR; v_scenario VARCHAR; v_status VARCHAR; v_changed NUMBER; n_restored NUMBER;
  v_later VARCHAR; v_rep VARIANT;
BEGIN
  SELECT MAX(version_id), MAX(scenario_id), MAX(status), MAX(cells_changed)
    INTO :v_version, :v_scenario, :v_status, :v_changed
  FROM SPREAD_JOURNAL WHERE spread_id = :P_SPREAD_ID;
  IF (v_status IS NULL) THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Unknown spread ' || :P_SPREAD_ID);
  END IF;
  IF (v_status <> 'APPLIED') THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Spread ' || :P_SPREAD_ID || ' is ' || v_status);
  END IF;

  BEGIN TRANSACTION;
  UPDATE SPREAD_LOCK SET locked_by = :P_USER, locked_at = CURRENT_TIMESTAMP()
    WHERE version_id = :v_version AND scenario_id = :v_scenario;
  UPDATE FACT_SPREAD_PLAN f SET sales_val = d.old_val
  FROM SPREAD_JOURNAL_DETAIL d
  WHERE d.spread_id = :P_SPREAD_ID AND f.cell_id = d.cell_id AND f.version_id = :v_version
    AND f.scenario_id = :v_scenario AND f.sales_val = d.new_val;
  n_restored := SQLROWCOUNT;
  IF (n_restored <> v_changed) THEN
    ROLLBACK;
    -- "Later" means committed later. spread_timestamp is set after the lock is taken, so it follows commit order;
    -- spread_id is drawn before the lock wait and can be out of order under concurrency.
    SELECT LISTAGG(DISTINCT d2.spread_id, ', ') WITHIN GROUP (ORDER BY d2.spread_id) INTO :v_later
    FROM SPREAD_JOURNAL_DETAIL d2
    JOIN SPREAD_JOURNAL j ON j.spread_id = d2.spread_id AND j.status = 'APPLIED' AND j.version_id = :v_version
     AND j.scenario_id = :v_scenario
    JOIN SPREAD_JOURNAL me ON me.spread_id = :P_SPREAD_ID AND j.spread_timestamp > me.spread_timestamp
    WHERE d2.cell_id IN (SELECT cell_id FROM SPREAD_JOURNAL_DETAIL WHERE spread_id = :P_SPREAD_ID);
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Spread ' || :P_SPREAD_ID || ' overlaps later spread(s) ' ||
      COALESCE(v_later, '?') || '. Undo those first.');
  END IF;
  UPDATE SPREAD_JOURNAL SET status = 'UNDONE', undone_by = :P_USER, undone_at = CURRENT_TIMESTAMP()
    WHERE spread_id = :P_SPREAD_ID;
  COMMIT;

  CALL SP_SPREAD_REPORT(:v_version, :v_scenario) INTO :v_rep;
  RETURN OBJECT_CONSTRUCT('ok', TRUE, 'spread_id', :P_SPREAD_ID, 'cells_restored', n_restored,
    'server_ms', DATEDIFF('millisecond', t0, SYSDATE()), 'report', GET(v_rep, 'report'));
EXCEPTION
  WHEN OTHER THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', SQLERRM, 'sqlcode', SQLCODE);
END;
$$;

-- Lock or unlock the cells of a slice (e.g. Test 9's 50 Italy customers). Logged in SPREAD_JOURNAL as LOCK/UNLOCK.
CREATE OR REPLACE PROCEDURE SP_SET_LOCK(
  P_VERSION VARCHAR, P_SCENARIO VARCHAR, P_USER VARCHAR, P_FILTER VARIANT, P_LOCKED BOOLEAN)
RETURNS VARIANT
LANGUAGE SQL
AS
$$
DECLARE
  v_bad VARCHAR; v_id NUMBER(18,0); n NUMBER;
  f_country VARCHAR; f_customer VARCHAR; f_product VARCHAR; f_from DATE; f_to DATE; f_custs ARRAY;
BEGIN
  SELECT LISTAGG(key, ', ') INTO :v_bad FROM TABLE(FLATTEN(INPUT => :P_FILTER))
    WHERE key NOT IN ('country_id','customer_id','product_id','month_from','month_to','customer_ids');
  IF (:v_bad <> '' OR :P_FILTER IS NULL OR ARRAY_SIZE(OBJECT_KEYS(:P_FILTER)) = 0) THEN
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Lock filter needs known keys; unknown: ' || COALESCE(:v_bad, ''));
  END IF;
  f_country := GET(:P_FILTER, 'country_id')::VARCHAR; f_customer := GET(:P_FILTER, 'customer_id')::VARCHAR;
  f_product := GET(:P_FILTER, 'product_id')::VARCHAR;
  f_from := COALESCE(GET(:P_FILTER, 'month_from')::DATE, '1900-01-01'::DATE);
  f_to := COALESCE(GET(:P_FILTER, 'month_to')::DATE, '9999-12-01'::DATE);
  f_custs := GET(:P_FILTER, 'customer_ids')::ARRAY;
  SELECT SPREAD_SEQ.NEXTVAL INTO :v_id;
  BEGIN TRANSACTION;
  UPDATE SPREAD_LOCK SET locked_by = :P_USER, locked_at = CURRENT_TIMESTAMP()
    WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO;
  UPDATE FACT_SPREAD_PLAN SET is_locked = :P_LOCKED
  WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO
    AND (:f_country IS NULL OR country_id = :f_country) AND (:f_customer IS NULL OR customer_id = :f_customer)
    AND (:f_product IS NULL OR product_id = :f_product) AND month_date BETWEEN :f_from AND :f_to
    AND (:f_custs IS NULL OR ARRAY_CONTAINS(customer_id::VARIANT, :f_custs));
  n := SQLROWCOUNT;
  INSERT INTO SPREAD_JOURNAL (spread_id, version_id, scenario_id, user_name, filter_predicate, status, cells_in_slice)
    SELECT :v_id, :P_VERSION, :P_SCENARIO, :P_USER, TO_JSON(:P_FILTER), IFF(:P_LOCKED, 'LOCK', 'UNLOCK'), :n;
  COMMIT;
  RETURN OBJECT_CONSTRUCT('ok', TRUE, 'cells', n);
EXCEPTION
  WHEN OTHER THEN
    ROLLBACK;
    RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', SQLERRM);
END;
$$;

-- Test fixture only: put every cell back to the generated baseline and clear the journal. Not an undo path.
-- Restores only the cells that differ, in place, rather than replacing the table with a CLONE: a clone has
-- reclustering suspended and its spreads ran 1.5-2x slower than on the real table (ADR-0019).
-- The engine never adds or removes cells, so the cell set always matches the baseline.
CREATE OR REPLACE PROCEDURE SP_SPREAD_RESET()
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
BEGIN
  UPDATE FACT_SPREAD_PLAN f SET sales_val = b.sales_val, ly_actuals = b.ly_actuals, is_locked = b.is_locked
  FROM FACT_SPREAD_BASELINE b
  WHERE f.cell_id = b.cell_id AND f.version_id = b.version_id AND f.scenario_id = b.scenario_id
    AND (f.sales_val <> b.sales_val OR f.ly_actuals <> b.ly_actuals OR f.is_locked <> b.is_locked);
  TRUNCATE TABLE SPREAD_JOURNAL;
  TRUNCATE TABLE SPREAD_JOURNAL_DETAIL;
  RETURN 'reset';
END;
$$;
