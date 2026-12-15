# Product Spec: Native Snowflake Planning Demonstrator

**Status:** Draft, December 2026. Nothing has been built yet.
**Owner:** Steve (sponsor). **Requirements:** Francesco. **UI:** Yanny. **Environment:** Sam.
**Related:** `snowflake_planning_exercises.md` (the brief), `agents.md` (build spec and guardrails; takes precedence on technical detail).

## 1. Problem

Planning teams use dedicated in-memory tools (Anaplan, Pigment, Board) for interactive forecasting. That means copying actuals out of Snowflake, reconciling them and paying for separate planning seats. We want to find out whether Snowflake alone can provide the two capabilities those tools are bought for:

1. **Excel-style data entry with instant cascading recalculation** (Exercise 1).
2. **Top-down entry that spreads across millions of cells and rolls back up** (Exercise 2).

## 2. Goals and non-goals

**Goals**
- Pass every scripted test and check in the brief, measured live in Snowflake.
- Meet the latency targets: under 2 s per Exercise 1 edit, under 5 s for a country spread and under 15 s for a grand-total spread.
- Produce evidence-based answers to the brief's questions for the Snowflake team (screen technology, recalculation, spread speed, concurrency, formula ownership, cost of 20 planners per day).

**Non-goals for the demonstrator**
- Production governance (approval workflow, row-level access by region).
- A no-code formula editor for finance.
- Excel import and export, and BI publishing.
- Multiple brands, customers or products in Exercise 1.

These are listed in `agents.md` §6 as post-MVP features.

## 3. Users

| User | Needs |
| --- | --- |
| Demand / commercial planner | Types drivers, sees every dependent number update at once, trusts that totals tie. |
| Finance / planning lead | Sets top-down targets per country and month, and needs the detail to follow while keeping the mix. |
| Snowflake evaluator (Steve, customer) | Sees measured speed, correctness and cost, not claims. |

## 4. Exercise 1: commercial report data entry

### Scope (decided)
- Runs at the **lowest level of detail**, exactly as in the brief's example table: **one brand × one customer, no product dimension**.
- Three months (Oct, Nov, Dec) plus Total, 19 report lines in three blocks: Backorder, Orders by delivery date, Net sales.
- Purpose: prove the **recursive month-to-month roll-forward** and keep **edit-to-screen latency under 2 seconds**. It is not a scale test.

### User stories
1. As a planner, I can type into an orange input cell, such as Oct % blocked O, and immediately see that month, every later month and the Total column update.
2. As a planner, I cannot type into formula, actual or Total cells, and the system rejects out-of-range values such as 120%.
3. As a lead, I can see who changed which cell, when, and from what value to what value.

### Behaviour
- **Key drivers:** `% BOR` (Backorder Recovery) is the share of free backorder recovered, meaning shipped, in the month. `% DELPER` (Delivery Performance) is how efficiently free orders requested in the month are delivered: the share shipped in the month.
- **Cascade:** an orange edit recalculates the whole slice in one call. The order is the edited month's formulas, then the next month's opening Total BO (Total BO + Total O − TOT shipped), then that month's formulas, and so on to December, then the Total column.
- **Engine:** a Snowflake stored procedure or recursive CTE is the single source of truth. It writes the input, logs the audit row, recalculates and returns the refreshed slice in one transaction. Locks are enforced in the procedure as well as in the grid.
- **Rounding (decided):** each cell is rounded to whole units for display. All calculations run at full precision, and rounded values are never fed into the next formula or month. Rounding at every step was tested and breaks the brief's figures. For example, Test 1 Oct net sales comes out as 57,190 instead of 57,183.

### Acceptance criteria
| # | Criterion | Target |
| --- | --- | --- |
| 1 | Baseline and Tests 1–4 match the brief and the reference model | Within 1 unit |
| 2 | Edit to updated screen | Under 2 s, with no refresh button or batch job |
| 3 | Formula, actual and Total cells | Not editable; out-of-range input refused |
| 4 | Audit log | Real user identity, timestamp, old and new value for every edit |

## 5. Exercise 2: top-down entry at scale

### Scope (decided)
- Planned from the **highest level**: a `Net sales, €k` report by **country × month**, with a Full year column and a Total row.
- The planner **increases or decreases** a country-month or country full-year total. The change must cascade **down** to every customer × product leaf cell and **back up** to every affected subtotal.
- Data: 10 countries × 5,000 customers (3 channels) × 500 products (5 categories, 20 brands) × 12 months, about 3M filled leaf cells, with zeros, tiny values and locked cells.

### Reference example (from Francesco)
The planner types **Italy full year 12,000 → 13,200** (+10%).

| Net sales, €k | Mar | Dec | Full year |
| --- | ---: | ---: | ---: |
| Italy before | 1,000 | 1,350 | 12,000 |
| Italy after | 1,100 | 1,485 | 13,200 (typed) |
| Total after | 4,880 | 6,588 | 58,560 |

- Every Italy month moves +10% and keeps its seasonality. The other nine countries are unchanged, and the Total row moves only by Italy's change.
- Inside Italy · March (about 30,000 customer × product cells), every leaf moves +10% and keeps its share:

| Customer | Product | Before, € | After, € | Share of Italy March |
| --- | --- | ---: | ---: | --- |
| Esselunga | Product A | 12,000 | 13,200 | 1.20% → 1.20% |
| Conad | Product B | 8,500 | 9,350 | 0.85% → 0.85% |
| Customer 0587 | Product 312 | 300 | 330 | 0.03% → 0.03% |

### User stories
1. As a lead, I can type a new net sales total for a country and month (for example Italy · March), or for a country's full year, and every cell below it is adjusted while keeping its mix.
2. As a lead, I immediately see every subtotal that includes those cells update: the country's full year, the month's Total row, the grand total and the channel, customer, category and brand breakdowns. Nothing else changes.
3. As a lead, I can lock cells, such as 50 key customers, and the rest of the slice absorbs the change.
4. As a lead, a product with no history is filled from last year's actuals, or evenly if there are none, rather than left at zero.
5. As a lead, I can undo my last spread without affecting other planners' edits.

### Behaviour
- **Down:** the spread writes only to leaf cells. Each unlocked cell gets Old × (New − Locked) ÷ (Old − Locked). If the unlocked base is zero, the zero-base fallback applies. A full-year edit spreads across all 12 months in one pass, which is what keeps seasonality.
- **Rounding:** each leaf is rounded to whole €. The leftover is given to the cells with the largest remainders, so the leaves add up exactly to the typed target. The report shows the leaf sums in €k.
- **Up:** subtotals are always calculated from the leaves and are never stored as separate editable numbers. That makes "every total equals the sum of its cells" true by design.
- **Undo:** every spread records each changed cell's old and new value in a journal under its `spread_id`. Undo restores only those cells.

### Acceptance criteria (the brief's six checks, after each of its 11 test spreads)
| # | Check | Target |
| --- | --- | --- |
| 1 | Totals tie | Leaves under the slice add up exactly to the typed number after rounding |
| 2 | Mix kept | Each unlocked cell's share of the slice's unlocked total stays within 0.01 points |
| 3 | Nothing else moves | Every cell outside the slice is identical before and after |
| 4 | Locks and zeros | Locked cells unchanged; zero-base cells follow the chosen basis |
| 5 | Roll-up | Every customer, country, category and grand total equals the sum of its cells |
| 6 | Speed | Country spread (about 300k cells) on screen in under 5 s; grand total in under 15 s |

## 6. Solution outline

- **Data:** Snowflake tables scoped by version (a 12-month rolling cycle) and scenario. The schema is in `agents.md` §3.
- **Logic:** stored procedures for the Exercise 1 recalculation, `SP_SPREAD` and `SP_UNDO_SPREAD`. Dynamic Tables and scheduled tasks are ruled out because their minimum lag breaks the latency targets.
- **Screen:** one Excel-style grid with cell-level locks and colour coding: orange for input, blue for recalculated, grey for actuals. The technology choice (AG Grid or Glide on Snowpark Container Services, or a custom Streamlit component) is open with Yanny.
- **Evidence:** log query times per warehouse size (XS–L), two-session concurrency behaviour and credit usage, to answer the brief's questions for the Snowflake team.

## 7. Decisions log

| Date | Decision |
| --- | --- |
| 15 Dec 2026 | Exercise 1 runs at one brand × one customer, with no products. |
| 15 Dec 2026 | Each cell is rounded for display. Calculations run at full precision, and rounded values are never fed forward. |
| 15 Dec 2026 | Exercise 2 is edited top-down at country × month and country full year. It cascades down to the leaves and back up to all affected subtotals. |
| 15 Dec 2026 | Undo uses a spread journal, not Time Travel. The UI is a single grid, not separate row tables. |

## 8. Open questions

**Francesco**
1. Link to the Google Sheets reference model.
2. Does the Exercise 1 Total column sum the rounded cells or round the full-precision total? And is the Total BO total (1,502) meant to add up the month-end balances?
3. Besides country × month and country full year, which levels can be edited in Exercise 2 (channel, category, customer subtotals)?
4. What should happen if a target is below the sum of the locked cells: reject it, warn, or allow negative values?
5. Does "mix kept" with locked cells mean each cell's share of the unlocked total (our current assumption)?
6. When two planners spread overlapping slices, should the second be blocked or applied on top of the first?

**Yanny**
1. Which grid gives per-cell locks, colour coding and Excel-style keyboard entry without a paid licence?
2. Snowpark Container Services or a custom Streamlit in Snowflake component, given the 12-day build?
3. How do we capture the real user's identity for the audit log when the app runs with owner's rights?
4. How does the grid show about 3M cells: load slices on demand, with totals calculated on the server?

## 9. Milestones

The 12-day plan in `agents.md` §5: alignment and UI spike (days 1–2), Exercise 1 engine and audit (days 3–5), Exercise 2 engine at 3M cells (days 6–9), UI and evidence scorecard (days 10–12).
