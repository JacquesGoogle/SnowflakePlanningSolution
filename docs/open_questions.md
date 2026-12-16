# Open Questions

Single list of unresolved questions. When one is answered, record the answer here. If it is a decision, add an ADR in `adr/` and link it.

## Francesco (requirements)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| F1 | Link to the Google Sheets reference model (not in the PDF). | Ex 1 acceptance | Open |
| F2 | Does the Ex 1 Total column sum the rounded cells or round the full-precision total? | ADR-0002 | Open |
| F3 | Is the `Total BO` Total (1,502) meant to sum month-end balances? | Ex 1 Total column | Open |
| F4 | Besides country × month and country full year, which levels are editable in Ex 2 (channel, category, customer, product)? Tests 3–7 need some of these. | ADR-0003, test coverage | Open |
| F5 | If a target is below the sum of locked cells: reject, warn or allow negatives? | `SP_SPREAD` | Open |
| F6 | Does "mix kept" with locks mean each cell's share of the *unlocked* total? (Current assumption.) | Check 2 | Open |
| F7 | Does a typed €k target mean an exact € amount (13,200 → €13,200,000)? | ADR-0008 | Open |
| F8 | When two planners spread overlapping slices: block the second, or apply it on top of the first? | Concurrency, ADR-0004 | Open |
| F9 | Would a transposed Exercise 1 layout (months as rows, separate read-only Total table) satisfy "Excel-style" entry, as a fallback or for the final demo? See `ui_options/plan_c_data_editor_transposed.md`. | ADR-0006 | Open |

## Francesco & Lorenzo (planning context)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| L1 | Scenario and versioning expectations beyond `V2026_10` / `V2026_11` with Baseline / What-If. | Schema, Settings stage | Open |
| L2 | Realistic multi-planner concurrency patterns, for the 20-planner cost model. | Concurrency tests, cost model | Open |

## Yanny (UI)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| Y1 | Which grid gives per-cell locks, colour coding and Excel-style keyboard entry without a paid licence? | ADR-0006 | **Answered 16 Dec 2026:** a small custom vanilla-JS grid. See ADR-0010. Revisit a library for Ex 2 if needed. |
| Y2 | SPCS or a custom Streamlit-in-Snowflake component, given the 12-day build? | ADR-0006 | **Answered 16 Dec 2026:** Streamlit custom component; SPCS React is overkill for now and only worth it if requirements outgrow Streamlit. See ADR-0010. |
| Y3 | How do we capture the real user's identity when the app runs with owner's rights? | ADR-0007 | Open |
| Y4 | How does the grid show about 3M cells: on-demand slices with server-side totals? | Ex 2 UI | Open |
| Y5 | Does SiS support custom grid components well enough for Plan A, and how much effort does Plan C save? | ADR-0006, `ui_options/` | Open |

## Sam (environment)
| # | Question | Affects | Status |
| --- | --- | --- | --- |
| S1 | **Partly answered:** `CREATE COMPUTE POOL` works on the current account, and Plan A needs one (container runtime). Hybrid tables are not supported on trial accounts. When is the SDG account available, and does it have SPCS and Hybrid Tables enabled? | ADR-0006, ADR-0009, Y2 | Open |

## To measure (answered by benchmarks, not people)
* Do concurrent `UPDATE`/`MERGE` spreads on `FACT_SPREAD_PLAN` serialise? (Two-session test.)
* Writeback latency of append-only `INSERT` vs `MERGE` on standard tables against the <2 s target. Hybrid Table run on the SDG account only if needed (ADR-0009).
* Spread plus journal plus largest-remainder cost on XS–L warehouses against the 5 s and 15 s targets.
