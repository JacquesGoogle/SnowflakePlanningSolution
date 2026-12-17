"""Drives the AG Grid spike (spikes/streamlit_aggrid) in headless Chromium through Exercise 1 Tests 1 and 5.

Runs each lock variant twice: as served, and with a CSP on the grid iframe that blocks eval/new Function
(script-src without 'unsafe-eval'), which approximates the Streamlit in Snowflake CSP. Needs the spike on :8000.
Usage: python3 spikes/streamlit_aggrid/test_ui.py [url]
"""
import sys
import time
from playwright.sync_api import sync_playwright
import snowflake.connector

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
cur = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN").cursor()

R = {"total_bo": 1, "pct_blocked_o": 8, "pct_returns": 16, "net_sales": 21}  # row-index, incl. section rows
CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src * data: blob:; font-src * data:"
ORANGE, BLUE = "rgb(254, 215, 170)", "rgb(191, 219, 254)"
results = {}


def run(variant, csp):
    name = f"{variant}{' +CSP' if csp else ''}"
    fails, notes = [], []

    def check(label, ok, detail=""):
        print(("  PASS " if ok else "  FAIL ") + label, detail)
        if not ok:
            fails.append(label)

    print(f"== Variant {name}")
    cur.execute("CALL SP_FRC_RESET('V2026_10','S_BASE')")
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1200, "height": 1100})
        if csp:
            def add_csp(route):
                r = route.fetch()
                route.fulfill(response=r, headers={**r.headers, "content-security-policy": CSP})
            ctx.route("**/component/**/index.html*", add_csp)
        pg = ctx.new_page()
        console = []
        pg.on("console", lambda m: console.append(m.text) if m.type in ("error", "warning") else None)
        pg.goto(url)
        if variant == "B":
            pg.get_by_text("B: no JsCode").click()
        g = pg.frame_locator("iframe[title*='agGrid']")
        cell = lambda k, m: g.locator(f".ag-center-cols-container .ag-row[row-index='{R[k] if isinstance(k, str) else k}'] .ag-cell[col-id='{m}']")
        try:
            cell("net_sales", "Oct").wait_for(timeout=60000)
        except Exception as e:
            check("grid rendered", False, str(e).splitlines()[0])
            print("  console:", [c[:160] for c in console[:5]])
            b.close()
            return name, fails, console
        time.sleep(1)
        txt = lambda k, m: cell(k, m).inner_text().strip()
        bg = lambda k, m: cell(k, m).evaluate("e => getComputedStyle(e).backgroundColor")
        check("baseline Oct net sales 64,580", txt("net_sales", "Oct") == "64,580", txt("net_sales", "Oct"))
        check("input cell is orange", bg("pct_blocked_o", "Oct") == ORANGE, bg("pct_blocked_o", "Oct"))

        # Test 1: Oct % blocked O 8% -> 20%
        cell("pct_blocked_o", "Oct").click()
        editing = g.locator(".ag-cell-inline-editing input")
        try:
            editing.wait_for(timeout=3000)
        except Exception:
            check("input cell opens an editor", False)
        else:
            editing.fill("20")
            t = time.time()
            editing.press("Enter")
            deadline = t + 20
            while time.time() < deadline and txt("net_sales", "Oct") != "57,183":
                time.sleep(0.05)
            secs = time.time() - t
            check("Test 1 Oct net sales 57,183", txt("net_sales", "Oct") == "57,183", f"edit to screen {secs:.2f}s")
            notes.append(f"edit to screen {secs:.2f}s")
            time.sleep(0.5)
            check("Nov Total BO 591", txt("total_bo", "Nov") == "591", txt("total_bo", "Nov"))
            check("Dec Total BO 884", txt("total_bo", "Dec") == "884", txt("total_bo", "Dec"))
            check("Total net sales 259,991", txt("net_sales", "Total") == "259,991", txt("net_sales", "Total"))
            check("recalculated cell is blue", bg("net_sales", "Nov") == BLUE, bg("net_sales", "Nov"))

        # Test 5: refusals
        before = txt("net_sales", "Total")
        cell("net_sales", "Oct").click()
        opened = g.locator(".ag-cell-inline-editing input").count() > 0
        if opened:  # variant B: the grid lets you type; Snowflake must refuse
            g.locator(".ag-cell-inline-editing input").fill("5")
            g.locator(".ag-cell-inline-editing input").press("Enter")
            pg.wait_for_function("() => document.body.innerText.includes('cannot be edited')", timeout=15000)
            time.sleep(0.8)
            check("formula cell edit refused by Snowflake and value restored", txt("net_sales", "Oct") == "57,183",
                  txt("net_sales", "Oct"))
        else:
            check("formula cell is not editable in the grid", True)
        cell("net_sales", "Total").click()
        check("Total cell is not editable in the grid", g.locator(".ag-cell-inline-editing input").count() == 0)
        pg.keyboard.press("Escape")
        cell("pct_returns", "Oct").click()
        e = g.locator(".ag-cell-inline-editing input")
        if e.count():
            e.fill("120"); e.press("Enter")
            try:
                pg.wait_for_function("() => document.body.innerText.includes('between 0% and 100%')", timeout=15000)
                time.sleep(0.8)
                check("120% refused", True)
            except Exception:
                check("120% refused", False)
            check("refused 120% replaced by old value", txt("pct_returns", "Oct") != "120", txt("pct_returns", "Oct"))
        check("nothing changed by refusals", txt("net_sales", "Total") == before, txt("net_sales", "Total"))
        pg.screenshot(path=f"/tmp/spike_aggrid_{variant}{'_csp' if csp else ''}.png", full_page=True)
        b.close()
    evals = [c[:200] for c in console if "eval" in c.lower() or "content security" in c.lower()]
    if evals:
        print("  CSP console:", evals[:3])
    return name, fails, notes + evals[:1]


for variant in ("A", "B"):
    for csp in (False, True):
        n, f, notes = run(variant, csp)
        results[n] = (f, notes)

cur.execute("SELECT user_name, line_item, old_value, new_value FROM FRC_AUDIT_LOG ORDER BY edit_id DESC LIMIT 1")
print("last audit row:", cur.fetchone())
cur.execute("CALL SP_FRC_RESET('V2026_10','S_BASE')")
print("\nSUMMARY")
for n, (f, notes) in results.items():
    print(f"  {n:8} {'ALL PASS' if not f else 'FAILED: ' + '; '.join(f)} {notes}")
