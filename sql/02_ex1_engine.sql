USE SCHEMA PLANNING_DEMO.PLAN;

-- Exercise 1 engine, SQL-only (ADR-0005). Python stored procs carry ~1.7 s fixed overhead, which blows the 2 s budget,
-- so the roll-forward is a recursive CTE view and the edit is a SQL scripting procedure.
-- FACT_FRC_PLAN holds only inputs plus the first-month opening Total BO (is_actual). Formula cells are derived on read.
-- Full precision throughout; rounding is display-only (ADR-0002).

DROP PROCEDURE IF EXISTS SP_FRC_EDIT(VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, FLOAT);

CREATE OR REPLACE VIEW VW_FRC_WIDE AS
WITH RECURSIVE inp AS (
  SELECT version_id, scenario_id, brand_id, customer_id, month_date,
         ROW_NUMBER() OVER (PARTITION BY version_id, scenario_id, brand_id, customer_id ORDER BY month_date) AS rn,
         MAX(IFF(line_item='pct_blocked_bo', value, NULL)) AS pct_blocked_bo,
         MAX(IFF(line_item='pct_bor',        value, NULL)) AS pct_bor,
         MAX(IFF(line_item='total_o',        value, NULL)) AS total_o,
         MAX(IFF(line_item='pct_blocked_o',  value, NULL)) AS pct_blocked_o,
         MAX(IFF(line_item='pct_delper',     value, NULL)) AS pct_delper,
         MAX(IFF(line_item='price',          value, NULL)) AS price,
         MAX(IFF(line_item='pct_returns',    value, NULL)) AS pct_returns,
         MAX(IFF(line_item='markdown',       value, NULL)) AS markdown,
         MAX(IFF(line_item='pct_bonus',      value, NULL)) AS pct_bonus,
         MAX(IFF(line_item='total_bo',       value, NULL)) AS bo_open
  FROM FACT_FRC_PLAN
  GROUP BY version_id, scenario_id, brand_id, customer_id, month_date
),
roll AS (
  SELECT i.*, i.bo_open AS total_bo,
         i.bo_open*(1-i.pct_blocked_bo)*i.pct_bor + i.total_o*(1-i.pct_blocked_o)*i.pct_delper AS tot_shipped
  FROM inp i WHERE i.rn = 1
  UNION ALL
  SELECT n.version_id, n.scenario_id, n.brand_id, n.customer_id, n.month_date, n.rn,
         n.pct_blocked_bo, n.pct_bor, n.total_o, n.pct_blocked_o, n.pct_delper, n.price,
         n.pct_returns, n.markdown, n.pct_bonus, n.bo_open,
         p.total_bo + p.total_o - p.tot_shipped,
         (p.total_bo + p.total_o - p.tot_shipped)*(1-n.pct_blocked_bo)*n.pct_bor
           + n.total_o*(1-n.pct_blocked_o)*n.pct_delper
  FROM roll p JOIN inp n
    ON n.version_id=p.version_id AND n.scenario_id=p.scenario_id AND n.brand_id=p.brand_id
   AND n.customer_id=p.customer_id AND n.rn = p.rn + 1
),
m AS (
  SELECT version_id, scenario_id, brand_id, customer_id, TO_CHAR(month_date,'YYYY-MM-DD') AS month_key, rn,
         total_bo, pct_blocked_bo, total_bo*(1-pct_blocked_bo) AS free_bo,
         pct_bor, total_bo*(1-pct_blocked_bo)*pct_bor AS free_bo_shipped,
         total_o, pct_blocked_o, total_o*(1-pct_blocked_o) AS free_o_req,
         pct_delper, total_o*(1-pct_blocked_o)*pct_delper AS free_o_shipped,
         tot_shipped, price, tot_shipped*price AS gross,
         pct_returns, tot_shipped*price*pct_returns AS returns, markdown,
         tot_shipped*price*(1-pct_returns) - markdown AS net_turnover,
         pct_bonus, (tot_shipped*price*(1-pct_returns) - markdown)*(1-pct_bonus) AS net_sales
  FROM roll
),
t AS (
  SELECT version_id, scenario_id, brand_id, customer_id, 'Total' AS month_key, 9999 AS rn,
         SUM(total_bo) AS total_bo,
         1 - SUM(free_bo)/NULLIF(SUM(total_bo),0) AS pct_blocked_bo, SUM(free_bo) AS free_bo,
         SUM(free_bo_shipped)/NULLIF(SUM(free_bo),0) AS pct_bor, SUM(free_bo_shipped) AS free_bo_shipped,
         SUM(total_o) AS total_o, 1 - SUM(free_o_req)/NULLIF(SUM(total_o),0) AS pct_blocked_o, SUM(free_o_req) AS free_o_req,
         SUM(free_o_shipped)/NULLIF(SUM(free_o_req),0) AS pct_delper, SUM(free_o_shipped) AS free_o_shipped,
         SUM(tot_shipped) AS tot_shipped, SUM(gross)/NULLIF(SUM(tot_shipped),0) AS price, SUM(gross) AS gross,
         SUM(returns)/NULLIF(SUM(gross),0) AS pct_returns, SUM(returns) AS returns, SUM(markdown) AS markdown,
         SUM(net_turnover) AS net_turnover, 1 - SUM(net_sales)/NULLIF(SUM(net_turnover),0) AS pct_bonus,
         SUM(net_sales) AS net_sales
  FROM m GROUP BY version_id, scenario_id, brand_id, customer_id
)
SELECT * FROM m UNION ALL SELECT * FROM t;

-- Long format for the grid: one row per cell.
CREATE OR REPLACE VIEW VW_FRC_SLICE AS
SELECT version_id, scenario_id, brand_id, customer_id, month_key, LOWER(line_item) AS line_item, value
FROM VW_FRC_WIDE
UNPIVOT (value FOR line_item IN (total_bo, pct_blocked_bo, free_bo, pct_bor, free_bo_shipped, total_o,
  pct_blocked_o, free_o_req, pct_delper, free_o_shipped, tot_shipped, price, gross, pct_returns,
  returns, markdown, net_turnover, pct_bonus, net_sales));

-- Validate, audit, write the input, return the recalculated slice. Locks are enforced here, not just in the grid.
CREATE OR REPLACE PROCEDURE SP_FRC_EDIT(
  P_VERSION VARCHAR, P_SCENARIO VARCHAR, P_USER VARCHAR,
  P_MONTH VARCHAR, P_LINE VARCHAR, P_NEW FLOAT)
RETURNS VARIANT
LANGUAGE SQL
AS
$$
DECLARE
  v_is_pct BOOLEAN;
  v_res VARIANT;
BEGIN
  IF (:P_LINE IS NOT NULL AND :P_LINE <> 'GET') THEN
    IF (:P_LINE NOT IN ('pct_blocked_bo','pct_bor','pct_blocked_o','pct_delper','pct_returns','pct_bonus',
                        'total_o','price','markdown')) THEN
      RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', :P_LINE || ' is a formula or actual cell and cannot be edited');
    END IF;
    IF (:P_NEW IS NULL) THEN
      RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'A value is required');
    END IF;
    v_is_pct := :P_LINE LIKE 'pct_%';
    IF (v_is_pct AND (:P_NEW < 0 OR :P_NEW > 1)) THEN
      RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Percentages must be between 0% and 100%');
    END IF;
    IF (NOT v_is_pct AND :P_NEW < 0) THEN
      RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Value cannot be negative');
    END IF;
    BEGIN TRANSACTION;
    INSERT INTO FRC_AUDIT_LOG (version_id,scenario_id,user_name,brand_id,customer_id,month_date,line_item,old_value,new_value)
      SELECT :P_VERSION,:P_SCENARIO,:P_USER,brand_id,customer_id,month_date,line_item,value,:P_NEW
      FROM FACT_FRC_PLAN
      WHERE version_id=:P_VERSION AND scenario_id=:P_SCENARIO AND month_date=TRY_TO_DATE(:P_MONTH)
        AND line_item=:P_LINE AND is_actual = FALSE;
    IF (SQLROWCOUNT = 0) THEN
      ROLLBACK;
      RETURN OBJECT_CONSTRUCT('ok', FALSE, 'error', 'Month ' || COALESCE(:P_MONTH,'?') || ' is not open for editing');
    END IF;
    UPDATE FACT_FRC_PLAN SET value=:P_NEW, updated_by=:P_USER, updated_at=CURRENT_TIMESTAMP()
      WHERE version_id=:P_VERSION AND scenario_id=:P_SCENARIO AND month_date=TRY_TO_DATE(:P_MONTH)
        AND line_item=:P_LINE AND is_actual = FALSE;
    COMMIT;
  END IF;
  SELECT OBJECT_AGG(month_key, cells) INTO :v_res FROM (
    SELECT month_key, OBJECT_AGG(line_item, value::VARIANT) AS cells
    FROM VW_FRC_SLICE WHERE version_id=:P_VERSION AND scenario_id=:P_SCENARIO GROUP BY month_key);
  RETURN OBJECT_CONSTRUCT('ok', TRUE, 'cells', :v_res);
END;
$$;

CREATE OR REPLACE PROCEDURE SP_FRC_RESET(P_VERSION VARCHAR, P_SCENARIO VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
BEGIN
  DELETE FROM FACT_FRC_PLAN WHERE version_id = :P_VERSION AND scenario_id = :P_SCENARIO;
  INSERT INTO FACT_FRC_PLAN (version_id,scenario_id,brand_id,customer_id,month_date,line_item,value,is_actual,updated_by)
    SELECT :P_VERSION, :P_SCENARIO, 'B01','C01', month_date, line_item, value,
           (line_item = 'total_bo'), 'baseline'
    FROM FRC_BASELINE_INPUT;
  RETURN 'reset';
END;
$$;

DROP PROCEDURE IF EXISTS T_PY();
DROP PROCEDURE IF EXISTS T_SQL();
DROP PROCEDURE IF EXISTS T_SQL2();
