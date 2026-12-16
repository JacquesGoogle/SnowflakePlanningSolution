"""Exercise 2 acceptance: the 11 scripted spreads and the 6 checks, timed.

Run: python3 tests/test_ex2.py [--warehouse WH] [--json results.json]
Each test resets to the generated baseline, snapshots it (zero-copy clone), spreads, then one query compares
snapshot and result:
  1 tie      slice sums exactly to the target
  2 mix      each unlocked cell keeps its share of the slice's unlocked total within 0.01 points (not zero-base)
  3 outside  every cell outside the slice is identical (value, ly_actuals, lock)
  4 locks    locked cells unchanged; zero-base cells follow ly_actuals or an even split within 0.01 points
  5 roll-up  every report total (country x month, full year, Total row, channel, customer, category, brand)
             equals the sum of its leaves, and the report returned by SP_SPREAD matches
  6 speed    country spread (~300k cells) < 5 s; grand total (~3M) < 15 s, measured as the client round trip
"""
import argparse, json, statistics, time
import snowflake.connector

ap = argparse.ArgumentParser()
ap.add_argument("--warehouse")
ap.add_argument("--json")
args = ap.parse_args()

conn = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN",
                                   session_parameters={"USE_CACHED_RESULT": False})
cur = conn.cursor()
if args.warehouse:
    cur.execute(f"USE WAREHOUSE {args.warehouse}")
V, S = "V2027_FY", "S_FY_BASE"
TOL = 1e-4  # 0.01 percentage points as a share
fails, results = [], []


def q(sql, params=None):
    cur.execute(sql, params)
    return cur.fetchall()


def one(sql, params=None):
    return q(sql, params)[0]


def predicate(f, alias=""):
    """SQL predicate for a slice filter. Test-side only; the engine binds its filter values."""
    a = alias + "." if alias else ""
    parts = [f"{a}version_id='{V}'", f"{a}scenario_id='{S}'"]
    for k in ("country_id", "channel_id", "customer_id", "category_id", "brand_id", "product_id"):
        if k in f:
            parts.append(f"{a}{k}='{f[k]}'")
    if "month_from" in f:
        parts.append(f"{a}month_date >= '{f['month_from']}'")
    if "month_to" in f:
        parts.append(f"{a}month_date <= '{f['month_to']}'")
    if "customer_ids" in f:
        parts.append(f"{a}customer_id IN ({','.join(repr(c) for c in f['customer_ids'])})")
    return " AND ".join(parts)


def slice_total(f):
    return int(one(f"SELECT COALESCE(SUM(sales_val),0) FROM FACT_SPREAD_PLAN WHERE {predicate(f)}")[0])


def spread(f, target, method="PROPORTIONAL", user="tester"):
    t = time.time()
    cur.execute("CALL SP_SPREAD(%s,%s,%s,PARSE_JSON(%s),%s,%s)", (V, S, user, json.dumps(f), target, method))
    r = json.loads(cur.fetchone()[0])
    return r, time.time() - t


def undo(spread_id, user="tester"):
    t = time.time()
    cur.execute("CALL SP_UNDO_SPREAD(%s,%s)", (spread_id, user))
    return json.loads(cur.fetchone()[0]), time.time() - t


def check(name, ok, detail=""):
    print(f"    {'PASS' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
    if not ok:
        fails.append(f"{current} {name}")
    return ok


def reset():
    cur.execute("CALL SP_SPREAD_RESET()")


def snapshot():
    cur.execute("CREATE OR REPLACE TRANSIENT TABLE SNAP_BEFORE CLONE FACT_SPREAD_PLAN")


def report_from_leaves():
    rows = q(f"""SELECT country_id, TO_CHAR(month_date,'YYYY-MM-DD'), SUM(sales_val) FROM FACT_SPREAD_PLAN
                 WHERE version_id='{V}' AND scenario_id='{S}' GROUP BY 1,2""")
    rep = {}
    for c, m, v in rows:
        rep.setdefault(c, {})[m] = int(v)
        rep.setdefault("TOTAL", {}).setdefault(m, 0)
        rep["TOTAL"][m] += int(v)
    for c in rep:
        rep[c]["FY"] = sum(v for k, v in rep[c].items() if k != "FY")
    return rep


def checks(f, target, r, secs, limit=None, zero_base=False):
    """Checks 1-6 against SNAP_BEFORE. Returns a dict of measurements."""
    p_a, p_b = predicate(f, "a"), predicate(f, "b")
    m = one(f"""
      WITH j AS (
        SELECT a.cell_id, a.sales_val AS av, b.sales_val AS bv, a.ly_actuals AS aly, b.ly_actuals AS bly,
               a.is_locked AS alk, b.is_locked AS blk, ({p_b}) AS in_slice
        FROM FACT_SPREAD_PLAN a FULL OUTER JOIN SNAP_BEFORE b ON a.cell_id = b.cell_id
          AND a.version_id = b.version_id AND a.scenario_id = b.scenario_id
        WHERE COALESCE(a.version_id, b.version_id) = '{V}' AND COALESCE(a.scenario_id, b.scenario_id) = '{S}'),
      s AS (SELECT j.*, SUM(IFF(in_slice AND NOT blk, av, 0)) OVER () AS a_un,
                        SUM(IFF(in_slice AND NOT blk, bv, 0)) OVER () AS b_un,
                        SUM(IFF(in_slice AND NOT blk, bly, 0)) OVER () AS ly_un,
                        COUNT_IF(in_slice AND NOT blk) OVER () AS n_un FROM j)
      SELECT SUM(IFF(in_slice, av, 0)) AS slice_after,
             MAX(IFF(in_slice AND NOT blk, ABS(av / NULLIF(a_un,0) - bv / NULLIF(b_un,0)), 0)) AS mix_dev,
             COUNT_IF(NOT in_slice AND (av IS DISTINCT FROM bv OR aly IS DISTINCT FROM bly OR alk IS DISTINCT FROM blk)) AS outside_changed,
             COUNT_IF(av IS NULL OR bv IS NULL) AS rows_added_removed,
             COUNT_IF(in_slice AND blk) AS locked_cells,
             COUNT_IF(in_slice AND blk AND av <> bv) AS locked_changed,
             MAX(IFF(in_slice AND NOT blk,
                 ABS(av / NULLIF(a_un,0) - IFF(ly_un > 0, bly / NULLIF(ly_un,0), 1 / n_un)), 0)) AS zb_dev,
             COUNT_IF(in_slice AND NOT blk AND av = 0 AND IFF(ly_un > 0, bly > 0, TRUE)) AS zb_left_zero,
             COUNT_IF(in_slice) AS n_slice, COUNT_IF(in_slice AND av <> bv) AS n_changed
      FROM s""")
    slice_after, mix_dev, outside, addrem, n_locked, locked_changed, zb_dev, zb_zero, n_slice, n_changed = m
    out = {"slice_cells": n_slice, "cells_changed": n_changed, "client_s": round(secs, 2),
           "server_ms": r.get("server_ms"), "method_used": r.get("method_used")}
    check("1 tie", int(slice_after) == target and r.get("tie_out") is True,
          f"slice {int(slice_after):,} vs target {target:,} ({n_slice:,} cells, {n_changed:,} changed)")
    if zero_base:
        print(f"    SKIP 2 mix: zero-base spread, covered by check 4 ({r.get('method_used')})")
    else:
        check("2 mix", float(mix_dev) <= TOL, f"max share drift {float(mix_dev) * 100:.6f} points")
        out["mix_dev_points"] = float(mix_dev) * 100
    check("3 outside", outside == 0 and addrem == 0, f"{outside} outside cells changed, {addrem} rows added/removed")
    check("4 locks", locked_changed == 0, f"{n_locked:,} locked cells in slice, {locked_changed} changed")
    if zero_base:
        check("4 zero-base", float(zb_dev) <= TOL and zb_zero == 0,
              f"max drift from basis {float(zb_dev) * 100:.6f} points, {zb_zero} cells left at 0")
    # 5: report views and the procedure's returned report vs the leaves.
    leaves = report_from_leaves()
    view = {}
    for c, mk, v in q(f"SELECT country_id, month_key, net_sales FROM VW_SPREAD_REPORT WHERE version_id='{V}' AND scenario_id='{S}'"):
        view.setdefault(c, {})[mk] = int(v)
    bad = [(c, k) for c in leaves for k in leaves[c] if view.get(c, {}).get(k) != leaves[c][k]]
    bad += [(c, k) for c in leaves for k in leaves[c] if (r.get("report") or {}).get(c, {}).get(k) != leaves[c][k]]
    grand = int(one(f"SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE version_id='{V}' AND scenario_id='{S}'")[0])
    sub_bad = one(f"""SELECT
        (SELECT COUNT(*) FROM (SELECT country_id, month_date, SUM(net_sales) s FROM VW_SPREAD_BY_CHANNEL WHERE version_id='{V}' AND scenario_id='{S}' GROUP BY 1,2) x
           JOIN VW_SPREAD_COUNTRY_MONTH c USING (country_id, month_date) WHERE c.version_id='{V}' AND c.scenario_id='{S}' AND x.s <> c.net_sales)
      + (SELECT COUNT(*) FROM (SELECT country_id, month_date, SUM(net_sales) s FROM VW_SPREAD_BY_CUSTOMER WHERE version_id='{V}' AND scenario_id='{S}' GROUP BY 1,2) x
           JOIN VW_SPREAD_COUNTRY_MONTH c USING (country_id, month_date) WHERE c.version_id='{V}' AND c.scenario_id='{S}' AND x.s <> c.net_sales)
      + (SELECT COUNT(*) FROM (SELECT country_id, month_date, SUM(net_sales) s FROM VW_SPREAD_BY_CATEGORY WHERE version_id='{V}' AND scenario_id='{S}' GROUP BY 1,2) x
           JOIN VW_SPREAD_COUNTRY_MONTH c USING (country_id, month_date) WHERE c.version_id='{V}' AND c.scenario_id='{S}' AND x.s <> c.net_sales)
      + (SELECT COUNT(*) FROM (SELECT category_id, country_id, month_date, SUM(net_sales) s FROM VW_SPREAD_BY_BRAND WHERE version_id='{V}' AND scenario_id='{S}' GROUP BY 1,2,3) x
           JOIN VW_SPREAD_BY_CATEGORY c USING (category_id, country_id, month_date) WHERE c.version_id='{V}' AND c.scenario_id='{S}' AND x.s <> c.net_sales)""")[0]
    check("5 roll-up", not bad and sub_bad == 0 and view["TOTAL"]["FY"] == grand,
          f"{len(bad)} report mismatches, {sub_bad} breakdown mismatches, grand total {grand:,}")
    if limit:
        check("6 speed", secs < limit, f"{secs:.2f} s client, {r.get('server_ms')} ms server (limit {limit} s)")
    else:
        print(f"    INFO 6 speed: {secs:.2f} s client, {r.get('server_ms')} ms server")
    return out


def run(num, title, f, pct=None, target=None, limit=None, method="PROPORTIONAL", zero_base=False, pre=None, extra=None):
    global current
    current = f"Test {num}"
    print(f"Test {num}: {title}")
    reset()
    if pre:
        pre()
    snapshot()
    old = slice_total(f)
    if target is None:
        target = round(old * (1 + pct))
    r, secs = spread(f, target, method)
    if not check("spread ok", r.get("ok") is True, r.get("error") or f"spread_id {r.get('spread_id')}, {old:,} -> {target:,}"):
        return r
    res = checks(f, target, r, secs, limit, zero_base)
    if extra:
        extra(r)
    results.append({"test": num, "title": title, "filter": f, "old": old, "target": target, **res})
    return r


T9 = [c for (c,) in q("SELECT customer_id FROM DIM_CUSTOMER WHERE lock_group = 'T9' ORDER BY 1")]


def lock_t9():
    cur.execute("CALL SP_SET_LOCK(%s,%s,%s,PARSE_JSON(%s),TRUE)", (V, S, "tester", json.dumps({"customer_ids": T9})))
    r = json.loads(cur.fetchone()[0])
    print(f"    locked {r.get('cells'):,} cells of {len(T9)} Italy customers")


def francesco(r):
    rep = r["report"]
    k = lambda v: round(v / 1000)
    exp_it = [935, 935, 1100, 1045, 1100, 1155, 1100, 880, 1100, 1155, 1210, 1485]
    months = sorted(m for m in rep["IT"] if m != "FY")
    got_it = [k(rep["IT"][m]) for m in months]
    check("ref Italy months (€k)", got_it == exp_it, f"{got_it}")
    check("ref Italy full year 13,200", k(rep["IT"]["FY"]) == 13200, f"{k(rep['IT']['FY']):,}")
    exp_tot = [4148, 4148, 4880, 4636, 4880, 5124, 4880, 3904, 4880, 5124, 5368, 6588]
    got_tot = [k(rep["TOTAL"][m]) for m in months]
    check("ref Total row (€k)", got_tot == exp_tot and k(rep["TOTAL"]["FY"]) == 58560, f"{got_tot}, FY {k(rep['TOTAL']['FY']):,}")
    check("ref UK unchanged 10,800", rep["UK"]["FY"] == 10800000, f"{rep['UK']['FY']:,}")
    cells = dict(((c, p), int(v)) for c, p, v in q(
        "SELECT customer_id, product_id, sales_val FROM FACT_SPREAD_PLAN WHERE month_date='2027-03-01' AND "
        "(customer_id, product_id) IN (('C0501','P001'),('C0502','P002'),('C0587','P312'))"))
    mar = rep["IT"]["2027-03-01"]
    ok = cells == {("C0501", "P001"): 13200, ("C0502", "P002"): 9350, ("C0587", "P312"): 330}
    shares = {k_: f"{v / mar:.2%}" for k_, v in cells.items()}
    check("ref Esselunga/Conad/0587 March cells", ok, f"{cells} shares {shares}")
    # Seasonality: each month's share of the Italy year is unchanged.
    before = dict((m.strftime("%Y-%m-%d"), int(v)) for m, v in q(
        "SELECT month_date, SUM(sales_val) FROM SNAP_BEFORE WHERE country_id='IT' GROUP BY 1"))
    dev = max(abs(rep["IT"][m] / rep["IT"]["FY"] - before[m] / 12000000) for m in months)
    check("ref seasonality kept", dev <= TOL, f"max month-share drift {dev * 100:.6f} points")


current = ""
cur.execute("SELECT CURRENT_WAREHOUSE()")
wh = cur.fetchone()[0]
cur.execute(f"SHOW WAREHOUSES LIKE '{wh}'")
size = cur.fetchone()[3]
print(f"Warehouse {wh} ({size})")
q("SELECT COUNT(*) FROM FACT_SPREAD_PLAN")  # warm the warehouse

IT = {"country_id": "IT"}
run(1, "All countries +5%", {}, pct=0.05, limit=15)
run(2, "Italy total -5%", IT, pct=-0.05, limit=5)
run(3, "Italy x Dairy +10%", {"country_id": "IT", "category_id": "DAIRY"}, pct=0.10)
run(4, "Product A, all countries +20%", {"product_id": "P001"}, pct=0.20)
run(5, "One customer (Esselunga) +15%", {"customer_id": "C0501"}, pct=0.15)
run(6, "Italy x Key accounts +12%", {"country_id": "IT", "channel_id": "KA"}, pct=0.12)
run(7, "Italy x Dairy x Q1 -10%", {"country_id": "IT", "category_id": "DAIRY", "month_from": "2027-01-01",
                                   "month_to": "2027-03-01"}, pct=-0.10)
run(8, "Italy full year 12,000 -> 13,200 (Francesco's example)", IT, target=13200000, limit=5, extra=francesco)
run(9, "Italy +10% with 50 customers locked", IT, pct=0.10, limit=5, pre=lock_t9)
run("10a", "New product P499 (relaunch, has LY) zero base: 150,000", {"product_id": "P499"}, target=150000,
    zero_base=True, extra=lambda r: check("method falls back to ly_actuals", r["method_used"] == "ZERO_BASE_LY", r["method_used"]))

# 10b and 11 run back to back: 11 undoes 10b, the last spread.
current = "Test 10b"
print("Test 10b: New product P500 (launch, no LY) zero base: 57,600 -> even split")
reset(); snapshot()
f10 = {"product_id": "P500"}
r10, s10 = spread(f10, 57600)
if check("spread ok", r10.get("ok") is True, r10.get("error") or ""):
    res = checks(f10, 57600, r10, s10, zero_base=True)
    check("method falls back to even split", r10["method_used"] == "ZERO_BASE_EVEN", r10["method_used"])
    results.append({"test": "10b", "title": "New product P500 even split", "filter": f10, "old": 0, "target": 57600, **res})

current = "Test 11"
print("Test 11: Undo the last spread (10b)")
u, su = undo(r10.get("spread_id"))
check("undo ok", u.get("ok") is True, u.get("error") or f"{u.get('cells_restored'):,} cells restored in {su:.2f} s")
d = one("""SELECT COUNT(*) FROM FACT_SPREAD_PLAN a FULL OUTER JOIN SNAP_BEFORE b ON a.cell_id=b.cell_id
           AND a.version_id=b.version_id AND a.scenario_id=b.scenario_id
           WHERE a.sales_val IS DISTINCT FROM b.sales_val OR a.is_locked IS DISTINCT FROM b.is_locked""")[0]
check("every cell back as before", d == 0, f"{d} cells differ from the pre-spread snapshot")
st_ = one("SELECT status, undone_by FROM SPREAD_JOURNAL WHERE spread_id=%s", (r10.get("spread_id"),))
check("journal marked UNDONE", st_[0] == "UNDONE", f"{st_}")
u2, _ = undo(r10.get("spread_id"))
check("second undo refused", u2.get("ok") is False, u2.get("error"))
results.append({"test": 11, "title": "Undo last spread", "cells_restored": u.get("cells_restored"),
                "client_s": round(su, 2), "server_ms": u.get("server_ms")})

# Guards beyond the script: assumptions F5 and F8 (ADR-0012, ADR-0013) and input safety.
current = "Guards"
print("Guards")
reset(); lock_t9()
locked = int(one(f"SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE country_id='IT' AND is_locked")[0])
g, _ = spread(IT, locked - 1)
check("target below locked sum rejected (F5)", g.get("ok") is False, g.get("error"))
g, _ = spread({"country": "IT"}, 1)
check("unknown slice key rejected", g.get("ok") is False, g.get("error"))
g, _ = spread(IT, 1, method="FLAT")
check("unknown method rejected", g.get("ok") is False, g.get("error"))
# Overlapping undo: spread Italy, then Italy x Dairy; undoing the first must be refused until the second is undone.
a_, _ = spread(IT, 12500000)
b_, _ = spread({"country_id": "IT", "category_id": "DAIRY"}, 3000000)
g, _ = undo(a_["spread_id"])
check("undo of an overlapped spread refused", g.get("ok") is False and str(b_["spread_id"]) in g.get("error", ""), g.get("error"))
g1, _ = undo(b_["spread_id"]); g2, _ = undo(a_["spread_id"])
check("LIFO undo succeeds", g1.get("ok") and g2.get("ok"), f"{g1.get('cells_restored')}, {g2.get('cells_restored')} cells")
check("Italy back to 12,000,000", slice_total(IT) == 12000000, f"{slice_total(IT):,}")

reset()
cur.execute("DROP TABLE IF EXISTS SNAP_BEFORE")
print(f"\nTimings on {wh} ({size}):")
for x in results:
    print(f"  Test {x['test']}: {x.get('slice_cells', x.get('cells_restored', 0)):>9,} cells  client {x['client_s']:.2f} s  server {x['server_ms']} ms")
if args.json:
    json.dump({"warehouse": wh, "size": size, "results": results, "fails": fails}, open(args.json, "w"), indent=1, default=str)
print("RESULT:", "ALL PASS" if not fails else f"FAILED {fails}")
