# ADR-0016: Spread write path (journal-first, one transaction) and how it is benchmarked

* **Status:** Accepted, 16 Dec 2026. Results updated 17 Dec 2026. On X-Small the country spread is at the 5 s line: 5 of 6 final runs were under 5 s, and one took 5.05 s. The grand total passes with a wide margin (see Results, and ADR-0019).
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

## Results (standard Gen2 warehouses, medians of 3 unless noted)

### 1. Original layout (8 partitions), plan table created by CLONE, 17 Dec 2026
`bench_ex2.py sizes`, PLAN_BENCH_WH, client seconds. "Compacted" means after the grand-total spreads and undos.

| Size | Italy (300k), fresh | Italy, compacted (partitions) | Italy × Dairy × Q1 (15k) | Grand total (3M) | Est. credits, whole run |
| --- | ---: | ---: | ---: | ---: | ---: |
| X-Small | 6.36 | 9.16 (2) | 3.33 | 10.25 | 0.052 |
| Small | 6.54 | 4.89 (4) | 3.51 | 8.41 | 0.084 |
| Medium | 6.76 | 6.84 (6) | 3.81 | 8.17 | 0.177 |
| Large | 7.23 | 6.49 (7) | 3.47 | 8.42 | 0.375 |

* A larger warehouse doesn't speed up the country spread. Only the grand total gains, from 10.3 s to about 8.2–8.4 s between X-Small and Small.
* Per spread on X-Small: Italy costs about 0.0018 credits and the grand total about 0.0029.
* Profile (X-Small, median per statement):
  * Fact `UPDATE`: 2.4–2.6 s.
  * `INSERT ALL`: 0.85 s, of which 0.3 s is compile time.
  * `COMMIT`: 0.48 s.
  * Lock-row `UPDATE`: 0.34 s.
  * Report: 0.2 s.
  * Aggregate and tie-out: 0.1–0.15 s each.
  * Smaller statements: under 0.1 s each.

### 2. Final state: real (non-clone) table with Optima Clustering, X-Small, 17 Dec 2026
**`test_ex2.py` on COMPUTE_WH, two runs. All 11 spreads and checks 1–5 pass in both.**

| Test | Cells | Run A client s | Run B client s | Target |
| --- | ---: | ---: | ---: | --- |
| 1 Grand total +5% | 3,000,000 | 7.38 | 9.52 | < 15 s **pass** |
| 2 Italy −5% | 300,000 | 4.86 | 4.98 | < 5 s pass |
| 8 Italy FY 13,200 | 300,000 | 4.44 | 4.80 | < 5 s pass |
| 9 Italy +10%, 50 locked | 300,000 | **5.05** | 4.60 | < 5 s, **miss in run A** |
| 4 Product A, all countries | 5,688 | 5.79 | — | — |
| 5 Esselunga | 600 | 4.36 | — | — |
| 7 Italy × Dairy × Q1 | 15,000 | 6.88 | — | — |
| 11 Undo | 5,760 | 4.32 | — | — |

**`bench_ex2.py sizes XSMALL`, PLAN_BENCH_WH (39 partitions, with Optima reclustering in progress):**
* Italy: 4.36 s (range 4.05–4.63) fresh, and 5.13 s (range 4.25–5.72) after the grand-total spreads.
* Grand total: 6.82 s.
* Estimated cost: about 0.0012–0.0014 credits per Italy spread and 0.0019 per grand total. The run cost 0.040 credits.

**Through the UI (`test_ex2_ui.py`, local Streamlit, COMPUTE_WH), Italy FY 13,200:**
* The screen updated in about 1 ms.
* Snowflake confirmed on screen in 4.20–4.70 s over three runs, of which the procedure took 3.8–4.3 s.
* Undo confirmed in 3.5–4.6 s.

**What this means:**
* On X-Small the country spread meets 5 s at the median, but not with margin. Run-to-run variation is about ±0.7 s, and the partition count changes while Optima reclusters (3 → 39 → 34 were seen). The grand total meets 15 s easily.
* The instant screen update (ADR-0018) is what meets "on screen" reliably. The confirmed time is reported next to it.
* Options left if the confirmed time itself must stay under 5 s:
  * A Small warehouse. Not re-measured on the real table; on clones it gave 0.2–0.6 s.
  * Suspending reclustering together with a country × month layout. Measured within noise on the real table (ADR-0019).
  * The delta ledger (post-MVP).

**Not repeated on the real table:** S, M and L. Section 1 shows no size gain for country spreads.

### 3. Two planners at once (`bench_ex2.py concurrency`, X-Small, 4 runs: 3 on clone-created tables, 1 on the final table)
| Case | First to commit | Second | Second's wait on `SPREAD_LOCK` | Lost update? |
| --- | ---: | ---: | ---: | --- |
| Overlapping: Italy vs Italy × Dairy | 3.8–4.9 s | 6.5–9.2 s | 2.6–3.5 s | No. 55,414–57,093 shared cells, 0 stale reads; the later slice ties exactly and the earlier target holds. |
| Disjoint: Italy vs UK | 3.5–6.7 s | 6.3–11.5 s | 2.4–5.1 s | No. Both tie. |

* Disjoint slices in the same scenario also wait, as ADR-0013 predicted.
* The wait is shorter than a whole spread, because the lock is taken about 0.4 s into the procedure and the report is read after `COMMIT`.
* Sequence values are cached per session, so `spread_id` order can differ from commit order. One run got ids 212 then 109. `SP_UNDO_SPREAD` now orders by `spread_timestamp`, and undoing 212 first was refused with "overlaps later spread(s) 109".

### Superseded figures
* ADR-0016 first reported (16 Dec 2026, clone-created table): grand total 9.75 s, Italy 5.31–5.65 s, Esselunga 3.16 s, and "even a 600-cell spread costs about 3 s".
* The micro-partition drift it described (8 → 2) was observed only on clone-created tables, which have reclustering off (ADR-0019).
* Section 1 was also measured on clones.

### Credits: estimate vs metered (PLAN_BENCH_WH, 17 Dec 2026)
* **Metered** (`WAREHOUSE_METERING_HISTORY`, read about 2 h after the runs): 0.48 credits at 01:00, 1.57 at 02:00 and at least 0.23 at 03:00 (still incomplete). That's about **2.3 credits** in total, of which about 2.1 was compute.
* **Estimated** (size rate × spread time, summed over the same runs, including the discarded layout experiments): about 1.5 credits.
* The per-spread estimate is therefore low by about 1.5×. It leaves out:
  * the 60 s minimum on each resume;
  * up to 60 s idle before auto-suspend;
  * set-up, reset and verification queries between spreads.
* The Slide 10 model should use the metered figure per hour of activity, not per-spread estimates.
* Automatic-clustering credits for `FACT_SPREAD_PLAN` were 0 in `ACCOUNT_USAGE` at the time (ADR-0019).

## Benchmarking decisions
* **Use standard Gen2 warehouses, created explicitly with `WAREHOUSE_TYPE='STANDARD' GENERATION='2'`.** On this account a plain `CREATE WAREHOUSE` produced an **Adaptive** warehouse, which has no size (Snowflake sizes it automatically and bills per query). The first S/M run on it was therefore not an XS–L comparison, and I discarded it. Adaptive is worth a separate measurement for the cost model, but the brief asks for XS–L.
* **Use a dedicated `PLAN_BENCH_WH` (auto-suspend 60 s), not a resized `COMPUTE_WH`.** Resizing a shared warehouse would affect the app and other users, and would muddy the metering.
* **Credits:** estimated per spread as size rate × elapsed time (per-second billing), then reconciled with `WAREHOUSE_METERING_HISTORY`, which lags up to 3 h. The estimate ignores the 60 s minimum on resume and idle time before suspend; both matter for a 20-planner day and go into the Slide 10 model separately.

## Options if larger warehouses don't close the 5 s gap
Larger warehouses didn't close it. Option 1 was taken (ADR-0018). Option 2 was built, measured and rejected, and the clone-free fixture was adopted instead (ADR-0019). In order of cost:
1. **The screen updates instantly in the browser, as in Exercise 1.** The country row scales in the browser immediately and Snowflake confirms afterwards, and both times are reported. This meets "on screen" without changing the engine; the confirmed time is reported honestly.
2. **Keep micro-partitions small** (e.g. periodic re-sort on load, or more partitions per country so an update rewrites less).
3. **Skip writing unchanged cells** (already done) and **skip the tie-out `SELECT`** by trusting the arithmetic. This saves about 0.1 s but loses the in-transaction guarantee. Not recommended.
4. **Delta ledger** (agents.md §6.3, post-MVP). Writes become appends, at the cost of reads summing base + deltas.
