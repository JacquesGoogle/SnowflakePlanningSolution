# Open Questions

Single list of unresolved questions. When one is answered, record the answer here. If it is a decision, add an ADR in `adr/` and link it.

## Francesco (requirements)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| F1 | Link to the Google Sheets reference model (not in the PDF). | Ex 1 acceptance | Open |
| F2 | Does the Ex 1 Total column sum the rounded cells or round the full-precision total? | ADR-0002 | Open |
| F3 | Is the `Total BO` Total (1,502) meant to sum month-end balances? | Ex 1 Total column | Open |
| F4 | Besides country × month and country full year, which levels are editable in Ex 2 (channel, category, customer, product)? Tests 3–7 need some of these. | ADR-0003, test coverage | **Assumed (ADR-0012):** the engine accepts every level the 11 tests need; the UI exposes country × month and country full year only. Ask Francesco. |
| F5 | If a target is below the sum of locked cells: reject, warn or allow negatives? | `SP_SPREAD` | **Assumed (ADR-0012):** reject with an error naming the locked total. Ask Francesco. |
| F6 | Does "mix kept" with locks mean each cell's share of the *unlocked* total? (Current assumption.) | Check 2 | **Assumed (ADR-0012):** yes. It is the only reading the brief's locked formula can satisfy. Ask Francesco. |
| F7 | Does a typed €k target mean an exact € amount (13,200 → €13,200,000)? | ADR-0008 | **Assumed (ADR-0012):** yes, with whole-€ leaves. Ask Francesco, and also tell him that his totals average about €19 per cell, so a +5% spread leaves about half of all cells at their old whole-€ value. Is that acceptable, or does he want cent precision? |
| F8 | When two planners spread overlapping slices: block the second, or apply it on top of the first? | Concurrency, ADR-0004 | **Assumed (ADR-0013):** the second waits (serialised per version × scenario). Undo of an overlapped spread is refused until the later one is undone (LIFO). Ask Francesco. |
| F9 | Would a transposed Exercise 1 layout (months as rows, separate read-only Total table) satisfy "Excel-style" entry, as a fallback or for the final demo? See `ui_options/plan_c_data_editor_transposed.md`. | ADR-0006 | Open |
| F10 | Should the delivered Ex 2 data already contain locked cells? Currently the baseline has none; Test 9 locks 50 designated Italy customers, so that Tests 1 and 8 match his example exactly (ADR-0014). | Data, Tests 1/8/9 | Open |
| F11 | Is a separate Jan–Dec version for Ex 2 acceptable, or must it sit inside the rolling cycle (`V2026_10`, Oct–Sep)? (ADR-0011) | Versions, Phase 4 | Open |

## Francesco & Lorenzo (planning context)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| L1 | Scenario and versioning expectations beyond `V2026_10` / `V2026_11` with Baseline / What-If. | Schema, Settings stage | Open |
| L2 | Realistic multi-planner concurrency patterns, for the 20-planner cost model. | Concurrency tests, cost model | Open |

## Yanny (UI)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| Y1 | Which grid gives per-cell locks, colour coding and Excel-style keyboard entry without a paid licence? | ADR-0006 | **Answered 16 Dec 2026:** a small custom vanilla-JS grid. See ADR-0010. Revisit a library for Ex 2 if needed. **17 Dec 2026:** `streamlit-aggrid` spiked (ADR-0017): its JsCode fails under an eval-blocking CSP like Snowflake's, so if Ex 2 needs a library, bundle AG Grid Community into our own component. |
| Y2 | SPCS or a custom Streamlit-in-Snowflake component, given the 12-day build? | ADR-0006 | **Answered 16 Dec 2026:** Streamlit custom component; SPCS React is overkill for now and only worth it if requirements outgrow Streamlit. See ADR-0010. |
| Y3 | How do we capture the real user's identity when the app runs with owner's rights? | ADR-0007 | Open |
| Y4 | How does the grid show about 3M cells: on-demand slices with server-side totals? | Ex 2 UI | **Answered 17 Dec 2026 (ADR-0018):** the grid shows only country × month (130 numbers). Breakdowns (channel, category, brand, top 25 customers) are aggregate queries on the views, loaded on demand. No leaf cells reach the browser. |
| Y5 | Does SiS support custom grid components well enough for Plan A, and how much effort does Plan C save? | ADR-0006, `ui_options/` | **Partly answered (ADR-0017):** `streamlit-aggrid` is deployed from wheels on the container runtime (start-up in Snowsight not yet checked). Anything relying on `eval`/`new Function` fails under an eval-blocking CSP (reproduced locally). |

## Sam (environment)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| S2 | On this account `CREATE WAREHOUSE` without a type creates an **Adaptive** warehouse (no size; billed per query). Is that the SDG account default too, and should the Slide 10 cost model include Adaptive alongside standard XS–L? (ADR-0016) | Benchmarks, cost model | Open |
| S1 | **Partly answered:** `CREATE COMPUTE POOL` works on the current account, and Plan A needs one (container runtime). Hybrid tables are not supported on trial accounts. When is the SDG account available, and does it have SPCS and Hybrid Tables enabled? | ADR-0006, ADR-0009, Y2 | Open |

## To measure (answered by benchmarks, not people)
* **Concurrent spreads. Measured 17 Dec 2026 (ADR-0013, ADR-0016 §3):**
  * They serialise on `SPREAD_LOCK`. On X-Small the second planner waits 2.4–5.1 s, for both overlapping and disjoint slices.
  * No update was lost in 4 runs.
  * Still open: the wait on S–L, and the 20-planner queuing pattern (L2).
* Writeback latency of append-only `INSERT` vs `MERGE` on standard tables against the <2 s target. A Hybrid Table run happens on the SDG account only if needed (ADR-0009).
* **Spread plus journal plus largest remainder on XS–L. Measured 17 Dec 2026 (ADR-0016, ADR-0019):**
  * Warehouse size doesn't help the country spread: Italy took 6.4 s on XS, 6.5 s on S, 6.8 s on M and 7.2 s on L. That was on clone-created tables, which are pessimistic.
  * On the real table on X-Small, the country spread meets 5 s and the grand total 15 s; the final figures are in ADR-0016 §2.
  * The country spread has little margin: 1 of 6 final runs took 5.05 s.
  * Not yet repeated on S–L on the real table.
  * Still to do: `WAREHOUSE_METERING_HISTORY` reconciliation (`tests/bench_ex2.py credits`; it lags up to 3 h).
* **Optima Clustering cost per spread (new, ADR-0019):**
  * `FACT_SPREAD_PLAN` gets Optima Clustering, which bills by data ingested, and a spread rewrites up to 3M rows.
  * Measure it from `AUTOMATIC_CLUSTERING_HISTORY` for the Slide 10 model. It returned no rows on 17 Dec 2026.
  * Also confirm that clones behave the same way (reclustering off, slower spreads) on the SDG account.
