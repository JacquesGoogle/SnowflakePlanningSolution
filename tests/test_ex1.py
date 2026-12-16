"""Exercise 1 acceptance: the five scripted tests, timed. Run: python3 tests/test_ex1.py"""
import json, time, snowflake.connector

conn = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN")
cur = conn.cursor()
V, S = "V2026_10", "S_BASE"

def reset():
    cur.execute("CALL SP_FRC_RESET(%s,%s)", (V, S))

def edit(month, line, val, user="tester"):
    t = time.time()
    cur.execute("CALL SP_FRC_EDIT(%s,%s,%s,%s,%s,%s)", (V, S, user, month, line, val))
    r = json.loads(cur.fetchone()[0])
    return r, time.time() - t

def get(sl, m, k):
    return sl["cells"][m][k]

O, N, D = "2026-10-01", "2026-11-01", "2026-12-01"
fails = []
def check(name, actual, expected, tol=1.0):
    ok = abs(actual - expected) <= tol
    print(f"  {'PASS' if ok else 'FAIL'} {name}: {actual:,.2f} (expected {expected:,})")
    if not ok: fails.append(name)

reset()
r, _ = edit(O, "pct_blocked_o", 0.08)  # no-op edit to read baseline
sl = r
print("Baseline")
for m, e in [(O, 64580), (N, 98274), (D, 98110), ("Total", 260965)]:
    check(f"net_sales {m}", get(sl, m, "net_sales"), e)

tests = [
 ("Test 1: Oct % blocked O 8%->20%", [(O, "pct_blocked_o", 0.20)],
  [(O, "net_sales", 57183), (N, "total_bo", 591), (D, "total_bo", 884), ("Total", "net_sales", 259991)]),
 ("Test 2: Nov Price 90->95", [(N, "price", 95)],
  [(N, "net_sales", 103734), ("Total", "net_sales", 266424)]),
 ("Test 3: Dec Markdown 5000, bonus 2%", [(D, "markdown", 5000), (D, "pct_bonus", 0.02)],
  [(D, "net_turnover", 93110), (D, "net_sales", 91248), ("Total", "net_sales", 254102)]),
 ("Test 4: Oct Total O 1121->1300", [(O, "total_o", 1300)],
  [(O, "net_sales", 73636), (N, "total_bo", 576), (D, "total_bo", 879), ("Total", "net_sales", 275307)]),
]
timings = []
for name, edits, expects in tests:
    reset(); print(name)
    for m, l, v in edits:
        r, dt = edit(m, l, v); timings.append(dt)
    for m, k, e in expects: check(f"{k} {m}", get(r, m, k), e)

print("Test 5: refusals")
reset()
before = get(edit(O, "pct_blocked_o", 0.08)[0], "Total", "net_sales")
for m, l, v in [(O, "net_sales", 1), ("Total", "total_o", 1), (O, "total_bo", 1), (N, "total_bo", 1), (O, "pct_returns", 1.2)]:
    r, _ = edit(m, l, v)
    ok = r["ok"] is False
    print(f"  {'PASS' if ok else 'FAIL'} refuse {l}@{m}={v}: {r.get('error')}")
    if not ok: fails.append(f"refuse {l}")
after = get(edit(O, "pct_blocked_o", 0.08)[0], "Total", "net_sales")
check("nothing changed", after, before, 1e-6)

cur.execute("SELECT COUNT(*), COUNT_IF(user_name='tester') FROM FRC_AUDIT_LOG")
print("Audit rows (total, tester):", cur.fetchone())
print(f"Edit latency (s): max {max(timings):.2f}, mean {sum(timings)/len(timings):.2f}  (target < 2)")
import statistics
print(f"median {statistics.median(timings):.2f}s")
if statistics.median(timings) >= 2: fails.append("latency")
reset()
print("RESULT:", "ALL PASS" if not fails else f"FAILED {fails}")
