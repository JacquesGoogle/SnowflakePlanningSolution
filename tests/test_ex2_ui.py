"""Drives Module B (Exercise 2) in headless Chromium: Francesco's Italy full year 12,000 -> 13,200, undo,
a country-month spread, refusals and a breakdown. Needs the app on :8000. Resets the plan before and after."""
import sys, time
from playwright.sync_api import sync_playwright
import snowflake.connector

url = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/") + "/module_b"
cur = snowflake.connector.connect(connection_name="default", database="PLANNING_DEMO", schema="PLAN").cursor()
cur.execute("CALL SP_SPREAD_RESET()")
IT, TOTAL, FY, MAR, DEC = 0, 10, 12, 2, 11

fails, timings = [], {}
def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name, detail)
    if not ok: fails.append(name)

def db(sql):
    cur.execute(sql); return cur.fetchone()[0]

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 1100})
    pg.goto(url); pg.wait_for_selector(f"td[data-r='{TOTAL}'][data-c='{FY}']", timeout=60000)
    cell = lambda r, c: pg.locator(f"td[data-r='{r}'][data-c='{c}']")
    num = lambda r, c: int(cell(r, c).inner_text().replace(",", ""))
    def confirmed():
        pg.wait_for_selector("text=Confirmed by Snowflake", timeout=60000)
    def times():
        return pg.locator(".spg-times").inner_text()
    check("baseline Italy FY 12,000 and Total 57,360", num(IT, FY) == 12000 and num(TOTAL, FY) == 57360)

    print("Francesco's example: Italy full year 12,000 -> 13,200")
    t = time.time()
    cell(IT, FY).click(); pg.keyboard.type("13200"); pg.keyboard.press("Enter")
    got = [num(IT, c) for c in range(12)]
    screen = time.time() - t
    check("instant preview: Italy months +10%", got == [935, 935, 1100, 1045, 1100, 1155, 1100, 880, 1100, 1155, 1210, 1485], f"{got}")
    check("instant preview: Total Mar 4,880, Dec 6,588, FY 58,560, UK unchanged",
          (num(TOTAL, MAR), num(TOTAL, DEC), num(TOTAL, FY), num(1, FY)) == (4880, 6588, 58560, 10800))
    check("preview shown before Snowflake answers", "waiting for Snowflake" in times(), times())
    confirmed(); total = time.time() - t
    timings["italy_fy"] = {"keystroke_to_preview_read_s": round(screen, 2), "keystroke_to_confirmed_s": round(total, 2), "bar": times()}
    print("   ", times())
    check("confirmed values match Francesco",
          num(IT, MAR) == 1100 and num(IT, DEC) == 1485 and num(IT, FY) == 13200 and num(TOTAL, FY) == 58560)
    tie = pg.locator(".spg-bar").inner_text()
    check("tie-out badge exact to the euro", "Tie-out exact: Italy full year = €13,200,000" in tie, tie.replace("\n", " | "))
    check("Snowflake: Italy leaves = 13,200,000", db("SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE country_id='IT'") == 13200000)
    check("Snowflake: Esselunga · Product A March = 13,200",
          db("SELECT sales_val FROM FACT_SPREAD_PLAN WHERE customer_id='C0501' AND product_id='P001' AND month_date='2027-03-01'") == 13200)
    check("journal records the real planner", db("SELECT user_name FROM SPREAD_JOURNAL ORDER BY spread_id DESC LIMIT 1") not in (None, "", "tester"),
          db("SELECT user_name FROM SPREAD_JOURNAL ORDER BY spread_id DESC LIMIT 1"))
    pg.screenshot(path="/tmp/modb_spread.png", full_page=True)

    print("Undo")
    t = time.time()
    pg.click("button.spg-undo")
    check("instant undo preview: Italy FY 12,000, Total 57,360", num(IT, FY) == 12000 and num(TOTAL, FY) == 57360)
    confirmed(); timings["undo"] = {"click_to_confirmed_s": round(time.time() - t, 2), "bar": times()}
    print("   ", times())
    check("undo confirmed: Italy 12,000,000 in Snowflake", db("SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE country_id='IT'") == 12000000)
    check("every leaf back to baseline", db("""SELECT COUNT(*) FROM FACT_SPREAD_PLAN a JOIN FACT_SPREAD_BASELINE b
          ON a.cell_id = b.cell_id WHERE a.sales_val <> b.sales_val""") == 0)
    check("undo button disabled with nothing left to undo", pg.locator("button.spg-undo").is_disabled())

    print("Country-month: Italy Mar 1,000 -> 1,100")
    t = time.time()
    cell(IT, MAR).click(); pg.keyboard.type("1100"); pg.keyboard.press("Enter")
    check("instant preview: Italy FY 12,100, Total Mar 4,880, Italy Apr unchanged",
          (num(IT, FY), num(TOTAL, MAR), num(IT, 3)) == (12100, 4880, 950))
    confirmed(); timings["italy_mar"] = {"keystroke_to_confirmed_s": round(time.time() - t, 2), "bar": times()}
    print("   ", times())
    check("Snowflake: Italy Mar = 1,100,000, other Italy months unchanged",
          db("SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE country_id='IT' AND month_date='2027-03-01'") == 1100000 and
          db("SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN WHERE country_id='IT' AND month_date<>'2027-03-01'") == 11000000)
    pg.click("button.spg-undo"); confirmed()

    print("Refusals")
    before = num(TOTAL, FY)
    cell(TOTAL, MAR).click(); pg.keyboard.type("5")
    check("Total row refused", "cannot be edited" in pg.locator(".spg-msg").inner_text(), pg.locator(".spg-msg").inner_text())
    cell(1, FY).click(); pg.keyboard.type("abc"); pg.keyboard.press("Enter")
    check("non-number refused", "Enter a number" in pg.locator(".spg-msg").inner_text(), pg.locator(".spg-msg").inner_text())
    check("nothing changed", num(TOTAL, FY) == before)

    print("Breakdown on demand")
    t = time.time()
    pg.get_by_role("button", name="Load", exact=True).click()
    pg.wait_for_selector("text=Italy full year by channel", timeout=30000)
    check("channel breakdown loaded", True, f"{time.time() - t:.2f} s")
    pg.get_by_text("Top customers").click(); pg.get_by_role("button", name="Load", exact=True).click()
    pg.wait_for_selector("text=Italy full year by top customers", timeout=30000)
    check("top customers breakdown loaded", True)
    exp = db("SELECT ROUND(SUM(sales_val) / 12000000 * 100, 2) FROM FACT_SPREAD_PLAN WHERE customer_id='C0501'")
    row = pg.locator("[data-testid=stDataFrame] tr", has_text="Esselunga").first.text_content()  # hidden a11y table
    check("Esselunga share is of all Italy, not of the rows shown", f"{float(exp)}%" in row, f"{row!r} expected {exp}%")
    pg.screenshot(path="/tmp/modb_breakdown.png", full_page=True)
    b.close()

check("baseline restored", db("SELECT SUM(sales_val) FROM FACT_SPREAD_PLAN") == 57360000)
cur.execute("CALL SP_SPREAD_RESET()")
print("timings:", timings)
print("RESULT:", "ALL PASS" if not fails else f"FAILED {fails}")
