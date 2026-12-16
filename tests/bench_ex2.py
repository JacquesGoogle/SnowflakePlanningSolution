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
        plan = [("fresh", c) for c in (CASES[1], CASES[2])] + [("fresh", CASES[0])] + \
               [("compacted", c) for c in (CASES[1], CASES[2])]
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
            print(f"  {layout:9s} ({parts} parts) {label:30s} spread {row['spread_client_s']:5.2f} s "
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
            _, c = sess[i]
            barrier.wait()
            t0 = time.time()
            r, s = spread(c, f, target, user=f"planner_{i + 1}")
            res[i] = {"planner": i + 1, "filter": f, "start": t0, "end": t0 + s, "secs": round(s, 2),
                      "ok": r.get("ok"), "spread_id": r.get("spread_id"), "server_ms": r.get("server_ms"),
                      "error": r.get("error"), "qid": c.sfqid}
        th = [threading.Thread(target=worker, args=(i, *x)) for i, x in enumerate((a, b))]
        [t.start() for t in th]; [t.join() for t in th]
        first, second = sorted(res, key=lambda x: x["end"])
        overlap = min(first["end"], second["end"]) - max(first["start"], second["start"])
        # Blocked time of the lock-row UPDATE inside each procedure call.
        cur0.execute(f"""SELECT user_name, MAX(transaction_blocked_time) FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
                         END_TIME_RANGE_START => DATEADD(minute, -5, CURRENT_TIMESTAMP()), RESULT_LIMIT => 200))
                         WHERE query_text ILIKE 'UPDATE SPREAD_LOCK%' GROUP BY 1""")
        blocked = cur0.fetchall()
        # Final state must equal one serial order: check both slices tie to their targets after the second commit.
        cur0.execute("SELECT SUM(IFF(country_id='IT',sales_val,0)), SUM(IFF(country_id='IT' AND category_id='DAIRY',sales_val,0)),"
                     " SUM(IFF(country_id='UK',sales_val,0)) FROM FACT_SPREAD_PLAN")
        it, it_dairy, uk = cur0.fetchone()
        row = {"scenario": title, "both_ok": first["ok"] and second["ok"],
               "first": {k: first[k] for k in ("planner", "secs", "server_ms", "spread_id")},
               "second": {k: second[k] for k in ("planner", "secs", "server_ms", "spread_id")},
               "second_waited_s": round(second["secs"] - (second["server_ms"] or 0) / 1000, 2),
               "after": {"IT": int(it), "IT_DAIRY": int(it_dairy), "UK": int(uk)}}
        print(f"{title}: planner {first['planner']} {first['secs']} s, planner {second['planner']} {second['secs']} s "
              f"(server {second['server_ms']} ms); both ok={row['both_ok']}; after {row['after']}")
        print(f"  lock-row blocked time by user (ms, includes earlier runs in the window): {blocked}")
        results.append(row)
        for x in sorted(res, key=lambda x: -x["spread_id"]):
            u, _ = undo(cur0, x["spread_id"])
            assert u["ok"], u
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
