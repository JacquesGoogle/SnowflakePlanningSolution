# ADR-0019: Spreads are measured on the real table, not a clone; Optima Clustering keeps the layout, and a hand-made layout was rejected

* **Status:** Accepted, 17 Dec 2026, from the measurements below
* **Refines:** ADR-0016 (write path, option 2 "keep micro-partitions small"), ADR-0015 §7 (physical layout)
* **Implements:** `SP_SPREAD_RESET` (`sql/05_ex2_engine.sql`) and the baseline copy at the end of `sql/04_ex2_data.sql`

## Context
On X-Small the country spread missed 5 s: 5.3–5.65 s in `test_ex2.py`, 6.36 s median in `bench_ex2.py`, and about 9 s after the table compacted to 2 partitions. Larger warehouses didn't help: Italy took 6.36 s on XS, 6.54 s on S, 6.76 s on M and 7.23 s on L (ADR-0016 §1). The fact `UPDATE` took 2.4–2.7 s of it. Snowflake rewrites whole micro-partitions on DML, so the first hypothesis was layout.

## What was measured (X-Small unless noted, all on this account, 17 Dec 2026)
1. **Country × month layout (one `INSERT` per country-month, about 204 partitions), on clone-created tables:**
   * Interleaved A/B, 4 fresh rounds, against one sorted `INSERT` (8 partitions):
     * Italy FY: 4.22 vs 5.87 s.
     * Italy · Mar: 3.81 vs 5.58 s.
     * Product A across all countries: 8.21 vs 4.52 s (worse).
     * Grand total: 8.16 vs 8.60 s.
   * A grand-total spread plus its undo collapsed 204 partitions to 14–18.
   * A rebuild procedure (`SP_SPREAD_RELAYOUT`, 120 inserts under the spread lock) took 87–114 s on a clone and ended at 18 partitions.
2. **The same data in a table created by `INSERT`:**
   * A grand-total spread plus undo left 192 → 192 partitions.
   * Italy took 3.3–4.2 s, and the rebuild took 52 s.
   * Product A took 4.47 s.
3. **Why clones differ:**
   * `SHOW TABLES` reports `automatic_clustering = OFF` on a clone. The table created by `CREATE TABLE … CLUSTER BY` reports `ON`, and `SYSTEM$CLUSTERING_INFORMATION` gives `"version": "OPTIMA"`. Since September 2026, newly clustered tables use Optima Clustering, which reclusters in the background.
   * About 30 minutes after the measurements in item 2, the 204-partition plan table had become **3 partitions** (average depth 1.67), while the untouched baseline copy still had 8. I infer that Optima reclustered it. `AUTOMATIC_CLUSTERING_HISTORY` returned no rows at the time, so this is not confirmed by metering.
4. **On the Optima-reclustered table (3 partitions):**
   * Italy FY: 4.66 / 4.79 / 4.85 s.
   * Grand total: 4.01 / 4.46 s.
   * The partition count stayed at 3.
   * With reclustering suspended and the 204-style layout rebuilt (156 partitions): Italy 3.59–5.81 s, grand total 3.96–4.23 s. That's the same within run-to-run noise.

## Decisions, with alternatives

**1. The test fixture never turns the plan table into a clone.**

| Option | For | Against |
| --- | --- | --- |
| **Baseline is a plain copy (`LIKE` + `INSERT`); `SP_SPREAD_RESET` restores only differing cells with one `UPDATE … FROM` baseline** | Tests and benchmarks run on a table that behaves like production (clustering on). Reset measured at 1.6–2.8 s. | 17 MB of storage for the baseline. Assumes the engine never adds or removes cells, which is true today. |
| Keep `CREATE OR REPLACE … CLONE` (the original) | About 1 s per reset, zero-copy. | The clone has clustering off and coalesces on DML. Spreads ran 1.5–2× slower than on the real table, and every earlier benchmark was pessimistic. Rejected. |

**2. Physical layout: one sorted `INSERT` plus Optima Clustering (the account default for the agents.md §3 cluster key).**

| Option | For | Against |
| --- | --- | --- |
| **Keep the generator's single sorted insert and let Optima Clustering maintain the table** | No extra code. Matches agents.md §3. Measured Italy 4.66–4.85 s, grand total 4.0–4.5 s. | Optima's cost per spread isn't known yet. It bills by data ingested, and a spread rewrites up to 3M rows. Needed for the Slide 10 model. |
| Country × month layout via `SP_SPREAD_RELAYOUT`, with reclustering suspended | Clearly faster on clones (−1.7 s for Italy). | On the real table the gain is within noise, and Optima merges the layout back unless reclustering is suspended. That departs from §3, holds the spread lock for about 52 s per rebuild, and slows cross-country product spreads on clones. Built, measured and **removed**. |
| Bigger warehouse | No code change. | Measured no gain on the country spread, at 2–8× the credits. Rejected. |
| Skip the in-transaction tie-out (ADR-0016 option 3) | Saves about 0.1 s. | Loses the guarantee that an untied spread never commits. Rejected. |

## Consequences
* **Results:** all 11 spreads and 6 checks pass on X-Small. Final timings are in ADR-0016 §2. The country spread meets 5 s, but with little margin (about 4–4.9 s, with single runs to about 5.8 s), so it can't be promised on every run. ADR-0018's instant screen update is what makes "on screen" reliable.
* **Old figures:** every result measured before this ADR (16–17 Dec, clone-created tables) is pessimistic. ADR-0016 marks them superseded.
* **Scenario cloning:** `SP_CREATE_SCENARIO` for Exercise 2 copies rows into the same fact table with `INSERT … SELECT`, so the clone behaviour doesn't arise there. Don't build planning tables with `CLONE` unless reclustering is resumed on them.
* **Open (cost model, Sam):**
  * Measure Optima Clustering credits per spread from `AUTOMATIC_CLUSTERING_HISTORY` once metering catches up. It may lag; it returned nothing during this session.
  * Confirm the same behaviour on the SDG account.

## Revisit if
Optima Clustering turns out to be costly per spread. Then suspend reclustering on `FACT_SPREAD_PLAN` and re-measure the country × month layout on the real table. The rebuild procedure was not kept; its design (120 inserts, one per country-month, inside one transaction holding the `SPREAD_LOCK` row) is described above.
