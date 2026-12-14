**SDG UK · PLANNING CAPABILITY TEST**

# Snowflake planning test

Two data entry exercises to check if Snowflake can plan like Pigment or Anaplan

**1 · Data entry on a commercial report** | **2 · Top-down entry at scale**

December 2026

---

**EXERCISE 1 · WHAT TO BUILD IN SNOWFLAKE**

## Data entry on a commercial report

One edit in an orange cell must regenerate every number connected to it: that month, the months after it and the totals.

1. **Data.** One table for the forecast (FRC): product line × month × report line. October opening backorder loaded from actuals.
2. **Screen.** The report on the next slide: Oct, Nov, Dec and Total.
3. **Data entry.** Only the orange cells can be typed in. Formula cells are locked.
4. **Logic.** The formulas run on every edit, including the backorder roll-forward across months. No refresh button, no overnight job.
5. **Writeback.** Every edit is saved in Snowflake with user, time, old and new value.

### Snowflake passes if

1. Every number matches the reference model, within 1 unit.
2. The screen updates in under 2 seconds after an edit.
3. Formula cells cannot be typed in.
4. Every edit is logged.

---

**EXERCISE 1 · THE REPORT (FRC)**

## The full report, with its formulas

| Line | Oct | Nov | Dec | Total | How it is calculated |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **BACKORDER** | | | | | |
| Total BO | ⬜ 146 | 504 | 852 | 1,502 | Prior month: Total BO + Total O − TOT shipped |
| % blocked BO | 🟧 2% | 🟧 3% | 🟧 4% | 3% | **Input** |
| Free BO | 143 | 489 | 818 | 1,450 | Total BO × (1 − % blocked BO) |
| % BOR | 🟧 65% | 🟧 65% | 🟧 65% | 65% | **Input** |
| **Free BO shipped** | **93** | **318** | **532** | **942** | Free BO × % BOR |
| **ORDER BY DELIVERY DATE** | | | | | |
| Total O by delivery date | 🟧 1,121 | 🟧 1,510 | 🟧 1,168 | 3,799 | **Input** |
| % blocked O | 🟧 8% | 🟧 14% | 🟧 22% | 15% | **Input** |
| Free O requested in the month | 1,031 | 1,299 | 911 | 3,241 | Total O × (1 − % blocked O) |
| % DELPER | 🟧 65% | 🟧 65% | 🟧 65% | 65% | **Input** |
| **Free O shipped** | **670** | **844** | **592** | **2,107** | Free O requested × % DELPER |
| **TOT shipped (BO + O)** | **763** | **1,162** | **1,124** | **3,049** | Free BO shipped + Free O shipped |
| **NET SALES** | | | | | |
| Price (net of discounts) | 🟧 90 | 🟧 90 | 🟧 90 | 90 | **Input** |
| Gross turnover | 68,702 | 104,547 | 101,144 | 274,394 | TOT shipped × Price |
| % Returns | 🟧 6% | 🟧 6% | 🟧 3% | 5% | **Input** |
| Returns | 4,122 | 6,273 | 3,034 | 13,429 | Gross turnover × % Returns |
| Markdown | 🟧 0 | 🟧 0 | 🟧 0 | 0 | **Input** |
| **Net turnover** | **64,580** | **98,274** | **98,110** | **260,965** | Gross turnover − Returns − Markdown |
| % End year bonus | 🟧 0% | 🟧 0% | 🟧 0% | 0% | **Input** |
| **Net sales** | **64,580** | **98,274** | **98,110** | **260,965** | Net turnover × (1 − % End year bonus) |

🟧 Orange: typed by the planner. ⬜ Grey: loaded actual. Total: volumes summed, % and price recalculated from the totals.

---

**EXERCISE 1 · THE HARD PART**

## Each month starts from the month before

What is not shipped this month becomes next month’s backorder, so an edit in October must flow to November and December.

| October | | November | | December | |
| :--- | ---: | :--- | ---: | :--- | ---: |
| Total BO | 146 | Total BO | 504 | Total BO | 852 |
| + Total O | 1,121 | + Total O | 1,510 | + Total O | 1,168 |
| − TOT shipped | 763 | − TOT shipped | 1,162 | − TOT shipped | 1,124 |
| **= Nov Total BO** | **504** | **= Dec Total BO** | **852** | **= Jan Total BO** | **896** |

### Why it is hard in SQL

Each month needs a result calculated in the month before. That is a recursive query or a stored procedure, not a simple view.

### What to ask

Dynamic Tables refresh on a schedule, with a minimum target lag of 60 seconds. Ask how they get from edit to screen in seconds.

---

**EXERCISE 1 · TEST SCRIPT**

## Five edits, with the expected results

Start: FRC net sales Oct 64,580 · Nov 98,274 · Dec 98,110 · Total 260,965. Reset before each test.

| # | Edit in FRC | Expected result |
| :--- | :--- | :--- |
| 1 | Oct % blocked O: 8% → 20% | Oct net sales 57,183. Nov Total BO 591, Dec 884. Total net sales 259,991. |
| 2 | Nov Price: 90 → 95 | Nov net sales 103,734. Oct and Dec do not move. Total 266,424. |
| 3 | Dec Markdown 5,000 and % End year bonus 2% | Dec net turnover 93,110. Dec net sales 91,248. Total 254,102. |
| 4 | Oct Total O: 1,121 → 1,300 | Oct net sales 73,636. Nov Total BO 576, Dec 879. Total 275,307. |
| 5 | Type in a formula or Total cell. Type 120% in a % cell. | Both refused. Nothing changes. |

Test 1 is the key one: orders blocked in October come back as backorder, so Oct falls while Nov and Dec rise.

---

**EXERCISE 2 · WHAT TO BUILD IN SNOWFLAKE**

## Top-down entry at real scale

A planner types one number at any level. Snowflake spreads it to every customer, product and month below, keeps the mix and rolls every total back up.

| 10 | 5,000 | 500 | 12 | ≈3M |
| :--- | :--- | :--- | :--- | :--- |
| **Countries** | **Customers** | **Products** | **Months** | **Filled cells** |
| Each with its own customers | In 3 channels | In 5 categories and 20 brands | With real seasonality | Each customer buys about 50 products |

* **PROPORTIONAL SPREAD:** New cell = Old cell × New total ÷ Old total
* **WITH LOCKED CELLS:** New cell = Old cell × (New total − Locked) ÷ (Old total − Locked)
* **ZERO BASE:** Spread by last year’s actuals, or evenly if there are none

Generate the data in Snowflake with realistic values: some zeros, some tiny values, some locked cells.

---

**EXERCISE 2 · THE REPORT AND AN EXAMPLE**

## Example: the planner types Italy’s full year

| Net sales, €k | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Full year |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Italy | 🟦 935 | 🟦 935 | 🟦 1,100 | 🟦 1,045 | 🟦 1,100 | 🟦 1,155 | 🟦 1,100 | 🟦 880 | 🟦 1,100 | 🟦 1,155 | 🟦 1,210 | 🟦 1,485 | 🟧 13,200 |
| UK | 765 | 765 | 900 | 855 | 900 | 945 | 900 | 720 | 900 | 945 | 990 | 1,215 | 10,800 |
| France | 680 | 680 | 800 | 760 | 800 | 840 | 800 | 640 | 800 | 840 | 880 | 1,080 | 9,600 |
| Germany | 595 | 595 | 700 | 665 | 700 | 735 | 700 | 560 | 700 | 735 | 770 | 945 | 8,400 |
| Spain | 425 | 425 | 500 | 475 | 500 | 525 | 500 | 400 | 500 | 525 | 550 | 675 | 6,000 |
| Netherlands | 255 | 255 | 300 | 285 | 300 | 315 | 300 | 240 | 300 | 315 | 330 | 405 | 3,600 |
| Belgium | 170 | 170 | 200 | 190 | 200 | 210 | 200 | 160 | 200 | 210 | 220 | 270 | 2,400 |
| Poland | 136 | 136 | 160 | 152 | 160 | 168 | 160 | 128 | 160 | 168 | 176 | 216 | 1,920 |
| Sweden | 102 | 102 | 120 | 114 | 120 | 126 | 120 | 96 | 120 | 126 | 132 | 162 | 1,440 |
| Switzerland | 85 | 85 | 100 | 95 | 100 | 105 | 100 | 80 | 100 | 105 | 110 | 135 | 1,200 |
| Total | 🟦 4,148 | 🟦 4,148 | 🟦 4,880 | 🟦 4,636 | 🟦 4,880 | 🟦 5,124 | 🟦 4,880 | 🟦 3,904 | 🟦 4,880 | 🟦 5,124 | 🟦 5,368 | 🟦 6,588 | 🟦 58,560 |

🟧 Typed (orange): Italy full year 12,000 → 13,200. 🟦 Recalculated (blue): every Italy month +10% with its seasonality kept (Mar 1,000 → 1,100), and the totals.

**Inside one cell, Italy · March: about 30,000 customer × product cells, each +10%**

| Customer | Product | Before, € | After, € | Share of Italy March |
| :--- | :--- | ---: | ---: | :--- |
| Esselunga | Product A | 12,000 | 13,200 | 1.20% → 1.20% |
| Conad | Product B | 8,500 | 9,350 | 0.85% → 0.85% |
| Customer 0587 | Product 312 | 300 | 330 | 0.03% → 0.03% |

---

**EXERCISE 2 · TEST SCRIPT**

## Eleven spreads, from the grand total to one customer

| # | Planner types at | What must move |
| :--- | :--- | :--- |
| 1 | All countries: +5% | All ≈3M cells +5%, mix kept everywhere |
| 2 | Italy total | Only Italy: all its customers, products and months |
| 3 | Italy × Dairy category | Only Italy Dairy; other Italy categories unchanged |
| 4 | One product, all countries | Every customer who buys it, in every country |
| 5 | One customer | Only that customer’s products and months |
| 6 | Italy × Key accounts channel | Only key account customers in Italy |
| 7 | Italy × Dairy × Q1 | Only that slice; other quarters unchanged |
| 8 | Italy, full year | 12 months move, keeping their seasonality |
| 9 | Italy, with 50 customers locked | Locked cells hold; the rest absorbs it in its mix |
| 10 | New product with zero base | Filled by last year or evenly, not left at 0 |
| 11 | Undo the last spread | Every cell back as before |

---

**EXERCISE 2 · HOW WE CHECK IT**

## Six checks on millions of cells

We cannot list expected results cell by cell. After each spread, one query compares a snapshot taken before with one taken after.

| 1. Totals tie | 2. Mix kept | 3. Nothing else moves |
| :--- | :--- | :--- |
| The cells under the slice add up exactly to the typed number, after rounding. | Each unlocked cell keeps its share of the slice, within 0.01 points. | Every cell outside the slice is identical before and after. |

| 4. Locks and zeros | 5. Roll-up | 6. Speed |
| :--- | :--- | :--- |
| Locked cells keep their value. Zero-base cells follow the chosen basis. | Every total (customer, country, category, grand total) equals the sum of its cells. | A country spread (≈300,000 cells) on screen in under 5 seconds; the grand total in under 15. |

---

**BEFORE THEY BUILD**

## Questions for the Snowflake team

### How it works

1. Which data entry screen do you use (Streamlit, Sigma, other), and does it need its own licence?
2. How does the backorder roll-forward recalculate on each edit?
3. How does a spread over 3 million cells run, and how long does it take?
4. Can two planners spread at the same time without losing edits?

### Effort, cost and proof

1. Where do formulas live, and can finance change them without an engineer?
2. What does a day of 20 planners cost in Snowflake credits?
3. How many days did the two exercises take to build?
4. Which clients run planning, not only reporting, on Snowflake today?

Answer key with all formulas: reference model in Sheets