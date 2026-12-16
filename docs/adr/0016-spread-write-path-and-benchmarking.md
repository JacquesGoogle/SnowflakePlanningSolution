# ADR-0016: Spread write path (journal-first, one transaction) and how it is benchmarked

* **Status:** Accepted, 16 Dec 2026. Performance still open: the X-Small country spread misses 5 s (see Results).
* **Refines:** ADR-0004 (journal), ADR-0005 (SQL procedures), ADR-0008 (rounding)

## Context
A spread must compute new values for up to 3M cells, tie them exactly to the target, journal old and new values for undo, write them, and return the refreshed report. Targets: country (≈300k cells) under 5 s, grand total (≈3M) under 15 s. Exercise 1 showed Python procedures carry about 1.7 s of fixed overhead, and each SQL statement costs about 0.05–0.3 s on X-Small.

## Decision
One SQL scripting procedure, one transaction:
1. One `SELECT` gets the spread id, start time and unknown-key check (combined to save round trips).
2. `UPDATE SPREAD_LOCK` takes the serialisation lock (ADR-0013).
3. One aggregate `SELECT` returns cells, locked sum, unlocked base and last-year base, then validates (ADR-0012).
4. One multi-table `INSERT ALL … SELECT` computes the spread with largest remainder and writes `SPREAD_JOURNAL_DETAIL` (changed cells only) and the `SPREAD_JOURNAL` header.
5. `UPDATE FACT_SPREAD_PLAN … FROM SPREAD_JOURNAL_DETAIL` applies the new values.
6. A tie-out `SELECT` runs; if the slice total doesn't equal the target, the procedure rolls back. Then `COMMIT`.
7. It returns the country × month report (inlined query, no nested `CALL`).

## Alternatives considered
| Option | For | Against / measured |
| --- | --- | --- |
| **Journal-first: detail table doubles as the work table** | No DDL inside the transaction (DDL would auto-commit it). The journal is written as a by-product of the update. | Two passes over the slice (insert, then update join). |
| Temp table (`CREATE TEMP TABLE … AS`) then `UPDATE` | Familiar. | DDL commits the open transaction, breaking atomicity. It would have to be created before `BEGIN`, which adds a statement. |
| Single `UPDATE` with the new value computed inline (no join) | One pass. | No faster in the one run measured: 6.0 s for Italy (`ROUND(sales_val*1.1)`, no rounding step), against 2.7 s for the join, on the same clone after three earlier updates, so that layout may have been compacted. The cause wasn't isolated. Largest remainder needs window functions, which an `UPDATE`'s `SET` can't use directly, and the journal would still need its own pass. |
| `MERGE` from the detail rows | Standard upsert. | Measured the same as `UPDATE … FROM` (2.72 s vs 2.73 s). No benefit. |
| Rewrite the table (`INSERT OVERWRITE` / clone swap) for big spreads | Avoids partition-level update overhead. | Replaces the whole table, so a concurrent spread on another slice would be lost. Rejected (same defect as Time Travel). |
| Python / Snowpark procedure | Easier to read. | About 1.7 s of fixed overhead (Exercise 1). Rejected (ADR-0005). |
| Separate `SP_SPREAD_REPORT` `CALL` after commit | Reuse. | A nested call costs about 0.3 s. Inlined instead; the procedure is kept for read-only refreshes. |
| Float arithmetic for the remainders | Simpler SQL. | A rounding error could misrank remainders by one €, so the slice would not tie. Integer numerator `b·free − floor·Σb` is exact. |

## Results so far (standard Gen2 X-Small, `COMPUTE_WH`, `tests/test_ex2.py`)
| Spread | Cells | Client s | Server ms | Target |
| --- | ---: | ---: | ---: | --- |
| Grand total +5% (Test 1) | 3,000,000 | 9.75 | 9,501 | < 15 s **pass** |
| Italy −5% (Test 2) | 300,000 | 5.31 | 5,095 | < 5 s **miss** |
| Italy FY 13,200 (Test 8) | 300,000 | 5.54 | 5,315 | < 5 s **miss** |
| Italy +10%, 50 locked (Test 9) | 300,000 | 5.65 | 5,392 | < 5 s **miss** |
| Esselunga (Test 5) | 600 | 3.16 | 2,965 | — |

Profiled Italy spread: fact `UPDATE` 1.7 s, `INSERT ALL` 0.6–1.3 s, `COMMIT` 0.5 s, lock row 0.3–0.4 s, aggregate and report 0.3 s, compile time 0.1–0.3 s per statement.

**Micro-partition drift.** The fresh table has 8 micro-partitions (about 375k rows each). Snowflake rewrites a whole micro-partition on update, so even a 600-cell spread costs about 3 s. After repeated spreads and undos the table compacted to **2** partitions (about 1.5M rows each), and the Italy spread rose to about 8.4 s. Benchmarks must therefore report the partition count and measure both layouts. `tests/bench_ex2.py` does this.

## Benchmarking decisions
* **Use standard Gen2 warehouses, created explicitly with `WAREHOUSE_TYPE='STANDARD' GENERATION='2'`.** On this account a plain `CREATE WAREHOUSE` produced an **Adaptive** warehouse, which has no size (Snowflake sizes it automatically and bills per query). The first S/M run on it was therefore not an XS–L comparison, and I discarded it. Adaptive is worth a separate measurement for the cost model, but the brief asks for XS–L.
* **Use a dedicated `PLAN_BENCH_WH` (auto-suspend 60 s), not a resized `COMPUTE_WH`.** Resizing a shared warehouse would affect the app and other users, and would muddy the metering.
* **Credits:** estimated per spread as size rate × elapsed time (per-second billing), then reconciled with `WAREHOUSE_METERING_HISTORY`, which lags up to 3 h. The estimate ignores the 60 s minimum on resume and idle time before suspend; both matter for a 20-planner day and go into the Slide 10 model separately.

## Options if larger warehouses don't close the 5 s gap
In order of cost:
1. **The screen updates instantly in the browser, as in Exercise 1.** The country row scales in the browser immediately and Snowflake confirms afterwards, and both times are reported. This meets "on screen" without changing the engine; the confirmed time is reported honestly.
2. **Keep micro-partitions small** (e.g. periodic re-sort on load, or more partitions per country so an update rewrites less).
3. **Skip writing unchanged cells** (already done) and **skip the tie-out `SELECT`** by trusting the arithmetic. This saves about 0.1 s but loses the in-transaction guarantee. Not recommended.
4. **Delta ledger** (agents.md §6.3, post-MVP). Writes become appends, at the cost of reads summing base + deltas.
