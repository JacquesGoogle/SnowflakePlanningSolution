"""Exercise 2 benchmarks: spread and undo timings by warehouse size, plus a two-session concurrency test.

  python3 tests/bench_ex2.py sizes XSMALL SMALL MEDIUM [--reps 3]   # timings per size on PLAN_BENCH_WH
  python3 tests/bench_ex2.py concurrency [--size XSMALL]              # two planners at the same moment
  python3 tests/bench_ex2.py credits                                  # metered credits for PLAN_BENCH_WH

Each spread is followed by its undo, so the plan returns to the baseline without a reset.
Credits are estimated as size rate x elapsed time (per-second billing, ignoring the 60 s minimum on resume
and idle time before auto-suspend); `credits` reads the metered figure, which lags by up to 3 hours.
"""
import argparse, json, statistics, sys, threading, time
import snowflake.connector

WH = "PLAN_BENCH_WH"
RATE = {"XSMALL": 1, "SMALL": 2, "MEDIUM": 4, "LARGE": 8}  # credits per hour, standard warehouses
V, S = "V2027_FY", "S_FY_BASE"
CASES = [  # (label, filter, target)
    ("grand total +5% (3M cells)", {}, 60228000),
    ("country Italy +10% (300k)", {"country_id": "IT"}, 13200000),
    ("Italy x Dairy x Q1 -10% (15k)", {"country_id": "IT", "category_id": "DAIRY", "month_from": "2027-01-01",
                                       "month_to": "2027-03-01"}, 513641),
]


def connect():
    c = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN",
                                    session_parameters={"USE_CACHED_RESULT": False})
    return c, c.cursor()


def call(cur, sql, params):
    t = time.time()
    cur.execute(sql, params)
    return json.loads(cur.fetchone()[0]), time.time() - t


def spread(cur, f, target, user="bench"):
    return call(cur, "CALL SP_SPREAD(%s,%s,%s,PARSE_JSON(%s),%s,'PROPORTIONAL')", (V, S, user, json.dumps(f), target))


def undo(cur, sid, user="bench"):
    return call(cur, "CALL SP_UNDO_SPREAD(%s,%s)", (sid, user))


def partitions(cur):
    cur.execute("SELECT PARSE_JSON(SYSTEM$CLUSTERING_INFORMATION('FACT_SPREAD_PLAN')):total_partition_count::INT")
    return cur.fetchone()[0]


def setup(cur):
    # This account creates ADAPTIVE warehouses by default, which have no size; force a standard Gen2 warehouse
    # so it matches COMPUTE_WH and the XS-L comparison is real.
    cur.execute(f"CREATE WAREHOUSE IF NOT EXISTS {WH} WAREHOUSE_TYPE='STANDARD' GENERATION='2' "
                "WAREHOUSE_SIZE=XSMALL AUTO_SUSPEND=60 AUTO_RESUME=TRUE INITIALLY_SUSPENDED=TRUE "
                "COMMENT='Exercise 2 benchmarks'")


def sizes(names, reps):
    conn, cur = connect()
    setup(cur)
    cur.execute("CALL SP_SPREAD_RESET()")
    out = []
    for size in names:
        cur.execute(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE={size}")
        cur.execute(f"USE WAREHOUSE {WH}")
        cur.execute("SELECT COUNT(*), SUM(sales_val) FROM FACT_SPREAD_PLAN")  # resume + warm
        t_size = time.time()
        cur.execute("CALL SP_SPREAD_RESET()")
        print(f"{size}")
        # fresh: the generated layout after a reset; after_grand: the same cases after the grand-total
        # spreads and undos, to show whether the layout drifts. The partition count is recorded for every case.
        plan = [("fresh", c) for c in (CASES[1], CASES[2])] + [("fresh", CASES[0])] + \
               [("after_grand", c) for c in (CASES[1], CASES[2])]
        for layout, (label, f, target) in plan:
            sp, un, srv = [], [], []
            parts = partitions(cur)
            for _ in range(reps):
                r, s = spread(cur, f, target)
                assert r["ok"] and r["tie_out"], r
                u, su = undo(cur, r["spread_id"])
                assert u["ok"], u
                sp.append(s); un.append(su); srv.append(r["server_ms"])
            row = {"size": size, "layout": layout, "partitions_before": parts, "case": label,
                   "spread_client_s": round(statistics.median(sp), 2),
                   "spread_server_ms": int(statistics.median(srv)), "undo_client_s": round(statistics.median(un), 2),
                   "spread_min_s": round(min(sp), 2), "spread_max_s": round(max(sp), 2), "reps": reps,
                   "est_credits_per_spread": round(RATE[size] * statistics.median(sp) / 3600, 5)}
            out.append(row)
            print(f"  {layout:11s} ({parts} parts) {label:30s} spread {row['spread_client_s']:5.2f} s "
                  f"(server {row['spread_server_ms']} ms, range {row['spread_min_s']}-{row['spread_max_s']})  "
                  f"undo {row['undo_client_s']:5.2f} s  ~{row['est_credits_per_spread']:.5f} cr/spread")
        print(f"  size wall time {time.time() - t_size:.0f} s, est {RATE[size] * (time.time() - t_size) / 3600:.3f} credits")
    cur.execute(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE=XSMALL")
    cur.execute(f"ALTER WAREHOUSE {WH} SUSPEND")
    cur.execute("CALL SP_SPREAD_RESET()")
    json.dump(out, open(f"/tmp/bench_sizes_{'_'.join(names)}.json", "w"), indent=1)
    return out


def concurrency(size):
    """Two sessions call SP_SPREAD at the same moment. Records whether the second waits (serialises)."""
    conn0, cur0 = connect()
    setup(cur0)
    cur0.execute(f"ALTER WAREHOUSE {WH} SET WAREHOUSE_SIZE={size}")
    cur0.execute(f"USE WAREHOUSE {WH}")
    cur0.execute("CALL SP_SPREAD_RESET()")
    cur0.execute("SELECT COUNT(*) FROM FACT_SPREAD_PLAN")
    scenarios = [
        ("overlapping: Italy vs Italy x Dairy", ({"country_id": "IT"}, 13200000), ({"country_id": "IT", "category_id": "DAIRY"}, 3000000)),
        ("disjoint: Italy vs UK", ({"country_id": "IT"}, 13200000), ({"country_id": "UK"}, 11880000)),
    ]
    results = []
    for title, a, b in scenarios:
        sess = [connect() for _ in range(2)]
        for _, c in sess:
            c.execute(f"USE WAREHOUSE {WH}")
        barrier, res = threading.Barrier(2), [None, None]

        def worker(i, f, target):
            cn, c = sess[i]
            barrier.wait()
            t0 = time.time()
            r, s = spread(c, f, target, user=f"planner_{i + 1}")
            res[i] = {"planner": i + 1, "filter": f, "target": target, "start": t0, "end": t0 + s, "secs": round(s, 2),
                      "ok": r.get("ok"), "spread_id": r.get("spread_id"), "server_ms": r.get("server_ms"),
                      "error": r.get("error"), "session_id": cn.session_id}
        th = [threading.Thread(target=worker, args=(i, *x)) for i, x in enumerate((a, b))]
        [t.start() for t in th]; [t.join() for t in th]
        assert all(x["ok"] for x in res), res
        # Commit order, not spread_id order: the id is drawn before the lock wait, so ids can be out of order.
        cur0.execute("SELECT spread_id FROM SPREAD_JOURNAL WHERE spread_id IN (%s,%s) ORDER BY spread_timestamp, spread_id",
                     (res[0]["spread_id"], res[1]["spread_id"]))
        order = [x for (x,) in cur0.fetchall()]
        first, second = sorted(res, key=lambda x: order.index(x["spread_id"]))
        # Lock-row wait per session: the procedure's child UPDATE SPREAD_LOCK, blocked behind the other transaction.
        waits = {}
        for x in res:
            cur0.execute("""SELECT MAX(transaction_blocked_time), MAX(total_elapsed_time) FROM TABLE(
                              INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(SESSION_ID => %s, RESULT_LIMIT => 100))
                            WHERE query_text ILIKE 'UPDATE SPREAD_LOCK%%'""", (x["session_id"],))
            blocked_ms, elapsed_ms = cur0.fetchone()
            waits[x["planner"]] = {"lock_blocked_ms": blocked_ms, "lock_update_elapsed_ms": elapsed_ms}
        # Nothing lost: the result must equal running the two spreads one after the other in commit order.
        # (a) the later spread's slice ties exactly to its target; (b) the earlier spread's target still holds outside
        # the later slice; (c) for cells both touched, the later spread journalled the earlier one's new value as its
        # old value, i.e. it read committed data rather than the pre-spread value.
        tot = lambda f: (cur0.execute("SELECT COALESCE(SUM(sales_val),0) FROM FACT_SPREAD_PLAN WHERE " +
                         " AND ".join(f"{k} = %s" for k in f), tuple(f.values())), int(cur0.fetchone()[0]))[1]
        second_ties = tot(second["filter"]) == second["target"]
        f1, f2 = first["filter"], second["filter"]
        inside = lambda a, b: all(a.get(k) == v for k, v in b.items())   # slice a lies within slice b
        if inside(f2, f1):   # later slice inside the earlier one: earlier = its target - later's value before + target
            cur0.execute("SELECT COALESCE(SUM(new_val),0) FROM SPREAD_JOURNAL_DETAIL d1 JOIN FACT_SPREAD_PLAN f "
                         "ON f.cell_id = d1.cell_id WHERE d1.spread_id = %s AND " +
                         " AND ".join(f"f.{k} = %s" for k in f2), (first["spread_id"], *f2.values()))
            first_new_in_second = int(cur0.fetchone()[0])
            cur0.execute("SELECT COALESCE(SUM(f.sales_val),0) FROM FACT_SPREAD_BASELINE f WHERE " +
                         " AND ".join(f"f.{k} = %s" for k in f2) + " AND f.cell_id NOT IN (SELECT cell_id FROM "
                         "SPREAD_JOURNAL_DETAIL WHERE spread_id = %s)", (*f2.values(), first["spread_id"]))
            unchanged_in_second = int(cur0.fetchone()[0])
            first_holds = tot(f1) == first["target"] - (first_new_in_second + unchanged_in_second) + second["target"]
        elif inside(f1, f2):
            first_holds = True   # earlier slice inside the later one: fully overwritten, (a) covers it
        else:
            first_holds = tot(f1) == first["target"]   # disjoint
        cur0.execute("""SELECT COUNT(*), COUNT_IF(d2.old_val <> d1.new_val) FROM SPREAD_JOURNAL_DETAIL d1
                        JOIN SPREAD_JOURNAL_DETAIL d2 ON d2.cell_id = d1.cell_id AND d2.spread_id = %s
                        WHERE d1.spread_id = %s""", (second["spread_id"], first["spread_id"]))
        shared, stale = cur0.fetchone()
        stale = stale or 0   # COUNT_IF over no shared cells returns NULL
        row = {"scenario": title, "both_ok": True, "commit_order": [first["planner"], second["planner"]],
               "first": {k: first[k] for k in ("planner", "secs", "server_ms", "spread_id")},
               "second": {k: second[k] for k in ("planner", "secs", "server_ms", "spread_id")},
               "waits": waits, "second_ties": second_ties, "first_holds": first_holds,
               "shared_cells": shared, "stale_reads": stale,
               "no_lost_update": second_ties and first_holds and stale == 0}
        print(f"{title}: commit order planner {first['planner']} then {second['planner']}; "
              f"planner {first['planner']} {first['secs']} s (server {first['server_ms']} ms), "
              f"planner {second['planner']} {second['secs']} s (server {second['server_ms']} ms)")
        print(f"  lock-row wait: {waits}")
        print(f"  later ties={second_ties}, earlier holds={first_holds}, shared cells={shared}, stale reads={stale} "
              f"-> no lost update={row['no_lost_update']}")
        results.append(row)
        if shared:   # undoing the earlier spread first must be refused and name the later one (ADR-0013)
            u, _ = undo(cur0, first["spread_id"])
            row["undo_out_of_order_refused"] = (not u["ok"]) and str(second["spread_id"]) in u.get("error", "")
            print(f"  undo of earlier spread {first['spread_id']} first: refused={not u['ok']} "
                  f"names later {second['spread_id']}={row['undo_out_of_order_refused']} ({u.get('error')})")
        for x in (second, first):   # LIFO in commit order
            u, _ = undo(cur0, x["spread_id"])
            assert u["ok"], u
        assert tot({"country_id": "IT"}) == 12000000 and tot({"country_id": "UK"}) == 10800000
    cur0.execute(f"ALTER WAREHOUSE {WH} SUSPEND")
    json.dump(results, open("/tmp/bench_concurrency.json", "w"), indent=1, default=str)


def credits():
    _, cur = connect()
    cur.execute("""SELECT DATE_TRUNC('hour', start_time) h, SUM(credits_used), SUM(credits_used_compute)
                   FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY WHERE warehouse_name = %s
                   AND start_time > DATEADD(day, -2, CURRENT_TIMESTAMP()) GROUP BY 1 ORDER BY 1""", (WH,))
    for r in cur.fetchall():
        print(r)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sizes", "concurrency", "credits"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--size", default="XSMALL")
    a = ap.parse_args()
    if a.mode == "sizes":
        sizes([n.upper() for n in a.names] or ["XSMALL"], a.reps)
    elif a.mode == "concurrency":
        concurrency(a.size.upper())
    else:
        credits()
