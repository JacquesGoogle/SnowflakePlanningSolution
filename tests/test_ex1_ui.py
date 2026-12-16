"""Drives the Streamlit grid in headless Chromium through Exercise 1 tests 1 and 5. Needs the app on :8000."""
import sys, time
from playwright.sync_api import sync_playwright
import snowflake.connector

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
cur = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN").cursor()
cur.execute("CALL SP_FRC_RESET('V2026_10','S_BASE')")

ROW = {"total_bo": 1, "pct_blocked_o": 8, "total_o": 7, "price": 14, "markdown": 18, "pct_bonus": 20, "net_sales": 21,
       "net_turnover": 19, "pct_returns": 16}
# data-r indexes into ROWS incl. section rows
R = {"total_bo": 1, "pct_blocked_bo": 2, "total_o": 7, "pct_blocked_o": 8, "tot_shipped": 12, "price": 14,
     "pct_returns": 16, "markdown": 18, "net_turnover": 19, "pct_bonus": 20, "net_sales": 21}
M = {"Oct": 0, "Nov": 1, "Dec": 2, "Total": 3}

fails = []
def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name, detail)
    if not ok: fails.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 1000})
    pg.goto(url); pg.wait_for_selector("td[data-r='21'][data-m='0']", timeout=60000)
    cell = lambda r, m: pg.locator(f"td[data-r='{R[r]}'][data-m='{M[m]}']")
    num = lambda r, m: int(cell(r, m).inner_text().replace(",", ""))
    check("baseline Oct net sales 64,580", num("net_sales", "Oct") == 64580, cell("net_sales", "Oct").inner_text())

    # Test 1: Oct % blocked O 8% -> 20%
    t = time.time()
    cell("pct_blocked_o", "Oct").click(); pg.keyboard.type("20"); pg.keyboard.press("Enter")
    time.sleep(0.05)
    local = num("net_sales", "Oct")
    check("instant local recalculation (Oct net sales 57,183)", local == 57183, f"{local} after {time.time()-t:.2f}s")
    pg.wait_for_selector(".frc-badge.ok", timeout=15000)
    rt = time.time() - t
    check("confirmed by Snowflake", True, f"edit to confirmed {rt:.2f}s")
    check("Nov Total BO 591", num("total_bo", "Nov") == 591)
    check("Dec Total BO 884", num("total_bo", "Dec") == 884)
    check("Total net sales 259,991", num("net_sales", "Total") == 259991, cell("net_sales", "Total").inner_text())
    check("Oct net sales stays after server sync", num("net_sales", "Oct") == 57183)
    print("  badge:", pg.locator(".frc-bar").inner_text().replace("\n", " | "))

    # Test 5: refusals (locked cells, 120%)
    before = cell("net_sales", "Total").inner_text()
    cell("net_sales", "Oct").click(); pg.keyboard.type("5")
    check("typing in formula cell refused", "locked" in pg.locator(".frc-msg").inner_text().lower(), pg.locator(".frc-msg").inner_text())
    cell("total_o", "Total").click(); pg.keyboard.type("5")
    check("typing in Total cell refused", "locked" in pg.locator(".frc-msg").inner_text().lower())
    cell("total_bo", "Oct").click(); pg.keyboard.type("5")
    check("typing in opening actual refused", "locked" in pg.locator(".frc-msg").inner_text().lower())
    cell("pct_returns", "Oct").click(); pg.keyboard.type("120"); pg.keyboard.press("Enter")
    check("120% refused", "between 0% and 100%" in pg.locator(".frc-msg").inner_text(), pg.locator(".frc-msg").inner_text())
    check("nothing changed", cell("net_sales", "Total").inner_text() == before)
    pg.screenshot(path="/tmp/frc.png")
    b.close()

cur.execute("SELECT user_name, line_item, old_value, new_value FROM FRC_AUDIT_LOG ORDER BY edit_id DESC LIMIT 1")
print("last audit row:", cur.fetchone())
cur.execute("CALL SP_FRC_RESET('V2026_10','S_BASE')")
print("RESULT:", "ALL PASS" if not fails else f"FAILED {fails}")
