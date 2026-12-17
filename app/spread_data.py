"""Snowflake access for Exercise 2 (Module B). Only aggregates leave Snowflake; never the 3M leaf cells."""
import json
import time

from frc_data import DB_SCHEMA, session

MONTHS = [{"key": f"2027-{m:02d}-01", "label": l} for m, l in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)]


def countries():
    rows = session().sql(f"SELECT country_id, country_name FROM {DB_SCHEMA}.DIM_COUNTRY ORDER BY sort_order").collect()
    return [{"id": r[0], "name": r[1]} for r in rows]


def load_report(version: str, scenario: str) -> dict:
    """Country x month (+ 'FY') in whole €, plus the 'TOTAL' row."""
    rows = session().sql(f"CALL {DB_SCHEMA}.SP_SPREAD_REPORT(?,?)", params=[version, scenario]).collect()
    return json.loads(rows[0][0])["report"]


def call_spread(version: str, scenario: str, user: str, slice_filter: dict, target_eur: int):
    """One call: lock, spread, journal, write, tie-out, report. Returns (result_dict, seconds)."""
    t = time.time()
    rows = session().sql(f"CALL {DB_SCHEMA}.SP_SPREAD(?,?,?,PARSE_JSON(?),?,'PROPORTIONAL')",
                         params=[version, scenario, user, json.dumps(slice_filter), int(target_eur)]).collect()
    return json.loads(rows[0][0]), time.time() - t


def call_undo(spread_id: int, user: str):
    t = time.time()
    rows = session().sql(f"CALL {DB_SCHEMA}.SP_UNDO_SPREAD(?,?)", params=[int(spread_id), user]).collect()
    return json.loads(rows[0][0]), time.time() - t


# Breakdowns read the views (ADR-0003); every value is a SUM over the leaves at query time.
_BREAKDOWN = {
    "Channel": """SELECT d.channel_name AS "Channel", SUM(v.net_sales) AS eur, RATIO_TO_REPORT(SUM(v.net_sales)) OVER () AS share,
               SUM(v.cells) AS "Cells"
        FROM {s}.VW_SPREAD_BY_CHANNEL v JOIN {s}.DIM_CHANNEL d ON d.channel_id = v.channel_id
        WHERE {w} GROUP BY d.channel_name, d.sort_order ORDER BY d.sort_order""",
    "Category": """SELECT d.category_name AS "Category", SUM(v.net_sales) AS eur, RATIO_TO_REPORT(SUM(v.net_sales)) OVER () AS share,
               SUM(v.cells) AS "Cells"
        FROM {s}.VW_SPREAD_BY_CATEGORY v JOIN {s}.DIM_CATEGORY d ON d.category_id = v.category_id
        WHERE {w} GROUP BY d.category_name, d.sort_order ORDER BY d.sort_order""",
    "Brand": """SELECT b.brand_name AS "Brand", c.category_name AS "Category", SUM(v.net_sales) AS eur,
               RATIO_TO_REPORT(SUM(v.net_sales)) OVER () AS share, SUM(v.cells) AS "Cells"
        FROM {s}.VW_SPREAD_BY_BRAND v JOIN {s}.DIM_BRAND b ON b.brand_id = v.brand_id
        JOIN {s}.DIM_CATEGORY c ON c.category_id = v.category_id
        WHERE {w} GROUP BY b.brand_name, c.category_name ORDER BY eur DESC""",
    "Top customers": """SELECT d.customer_name AS "Customer", ch.channel_name AS "Channel", SUM(v.net_sales) AS eur,
               RATIO_TO_REPORT(SUM(v.net_sales)) OVER () AS share, SUM(v.cells) AS "Cells", SUM(v.locked_cells) AS "Locked cells"
        FROM {s}.VW_SPREAD_BY_CUSTOMER v JOIN {s}.DIM_CUSTOMER d ON d.customer_id = v.customer_id
        JOIN {s}.DIM_CHANNEL ch ON ch.channel_id = v.channel_id
        WHERE {w} GROUP BY d.customer_name, ch.channel_name ORDER BY eur DESC LIMIT 25""",
}


def breakdown(version: str, scenario: str, country_id: str, month_key: str, dim: str):
    """One breakdown of a country-month or country full year. Returns (DataFrame, seconds)."""
    t = time.time()
    m_from, m_to = ("2027-01-01", "2027-12-01") if month_key == "FY" else (month_key, month_key)
    w = "v.version_id = ? AND v.scenario_id = ? AND v.country_id = ? AND v.month_date BETWEEN ? AND ?"
    df = session().sql(_BREAKDOWN[dim].format(s=DB_SCHEMA, w=w),
                       params=[version, scenario, country_id, m_from, m_to]).to_pandas()
    # Share is of the whole country-period (computed before LIMIT), not of the rows shown.
    df.insert(df.columns.get_loc("EUR"), "Net sales, €k", (df["EUR"].astype(float) / 1000).round(1))
    df.insert(df.columns.get_loc("EUR") + 1, "Share", (df["SHARE"].astype(float) * 100).round(2).astype(str) + "%")
    return df.drop(columns=["EUR", "SHARE"]), time.time() - t
