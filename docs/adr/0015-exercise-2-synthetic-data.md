# ADR-0015: Deterministic synthetic data that ties exactly to Francesco's reference

* **Status:** Accepted, 16 Dec 2026
* **Implements:** `sql/03_schema_ex2.sql`, `sql/04_ex2_data.sql`

## Context
The brief asks for about 3M leaf cells: 10 countries, 5,000 customers in 3 channels, 500 products in 5 categories and 20 brands, 12 months, about 50 products per customer, with seasonality, zeros, tiny values and locks. It also gives reference numbers: country full years (Italy 12,000 … Switzerland 1,200 €k, Total 57,360), Italy's months (Mar 1,000, Dec 1,350), and three Italy March cells (Esselunga · Product A €12,000, Conad · Product B €8,500, Customer 0587 · Product 312 €300).

## Decisions, with alternatives

**1. Exact tie to the reference rather than approximate.**
* Each country × month target is the country full year × Italy's month weight ÷ 12,000. Every country in Francesco's table is an exact multiple of Italy's row, so this reproduces the whole table to the € (verified: 0 of 120 country-months off).
* Inside each country-month, cells are random weights scaled to the target with largest-remainder rounding. Pinned and tiny cells are subtracted first.
* *Alternative:* purely random data and compare only percentages. Rejected: Test 8 could then only be checked as "+10%", not against Francesco's figures.

**2. Hash-based values, not `RANDOM()`.**
* Every value derives from `HASH(customer, product, month, tag)`, so a rerun gives identical data, and test results are reproducible across sessions and accounts.
* *Alternative:* `RANDOM(seed)`. Rejected: its sequence isn't guaranteed stable under parallel execution.

**3. Exactly 3,000,000 cells: 500 customers per country, exactly 50 products each.**
* Products per customer are `(offset + j·step) mod 500` for j = 0…49, with `step` coprime to 500. That guarantees 50 distinct products without a dedupe pass, and the offset forces the named customer–product pairs to exist.
* *Trade-off:* Italy March has 25,000 cells, against the brief's "about 30,000". Giving Italy 600 customers would match it but take other countries below 500 and the country spread off "≈300,000". I kept uniform sizes so the country SLA test is exactly 300k cells.
* *Alternative:* random sampling of 50 products per customer. Rejected: needs dedupe and gives a variable total cell count.

**4. Identifiers that make the brief's examples real.**
* Italy is customers C0501–C1000, so "Customer 0587" is Italian. C0501 is Esselunga and C0502 Conad (Key accounts). P001 is Product A, P002 Product B, P312 Product 312.
* *Alternative:* alias names in a lookup. Rejected as more confusing in test output.

**5. Value distribution.**
* Channel sizes: Key accounts 6–12, Modern trade 1.5–3.5, Traditional 0.6–1.4 (relative weights). Product weight is a lognormal-like factor; cell noise is ±20%.
* About 3.5% of cells are zero (including the two new products), 2% are forced tiny values (€1–9), and 2% have zero `ly_actuals`. Altogether 1.45M cells end up between €1 and €9, mostly through scaling (see the trade-off below).
* *Trade-off, and a property of the brief:* the reference totals average about **€19 per cell** (57.36M over 3M), and about €4 in Switzerland. So many cells are single-digit € whatever the distribution. The first draft was more skewed (median €4); the shipped one has a median of €9. This is why whole-€ rounding leaves small cells unchanged on small percentage spreads (ADR-0012 §5).

**6. Zero-base products.**
* P499 "New product (relaunch)" has zero sales but has `ly_actuals`, so a spread follows last year. P500 "New product (launch)" has zero sales and zero `ly_actuals`, so a spread is split evenly.
* This covers both branches of Test 10.
* *Alternative:* one new product only. Rejected: it tests one fallback branch only.

**7. Physical layout.**
* Rows are inserted sorted by `(country_id, month_date, customer_id, product_id)` with `CLUSTER BY (version_id, scenario_id, country_id, month_date)` (agents.md §3). On this account the table gets Optima Clustering, which reclusters it in the background (ADR-0019).
* `FACT_SPREAD_BASELINE` is a plain copy, kept as a test fixture for `SP_SPREAD_RESET`. It is never used for undo (ADR-0004). It was a zero-copy clone until 17 Dec 2026; ADR-0019 explains why that changed.

## Consequences
* Generation takes about 20 s on X-Small. Run `sql/03` before `sql/04`: `sql/04` appends to the tables `sql/03` recreates, so it isn't rerunnable on its own.
* See ADR-0019 for how the layout behaves after spreads, and why the tests no longer use a clone.
