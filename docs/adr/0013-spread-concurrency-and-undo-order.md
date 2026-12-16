# ADR-0013: Overlapping spreads serialise; overlapping undos run last-in, first-out

* **Status:** Accepted, 16 Dec 2026, as a **working assumption** pending Francesco (F8). The two-session timing test hasn't been run yet (see "To measure" in `../open_questions.md`).
* **Refines:** ADR-0004 (journal undo)

## Context
Two planners may spread overlapping slices (Italy, and Italy × Dairy) at the same time. A spread is read → compute → write. If the second planner computes from data the first is about to change, its result is wrong (lost update). ADR-0004 left open what undo does when a later spread touched the same cells.

## Part 1: concurrent spreads
| Option | For | Against |
| --- | --- | --- |
| **Explicit lock row: each spread and undo first `UPDATE`s its `SPREAD_LOCK` row (one per version × scenario) inside the transaction** | Simple, explicit, and correct. The second planner waits, then reads committed data, so no lost update is possible. Disjoint scenarios don't block each other. | Disjoint slices in the same scenario (Italy vs UK) also wait. Costs about 0.3 s per spread on X-Small (measured). |
| Rely on Snowflake's implicit DML locking on `FACT_SPREAD_PLAN` | No extra statement. | The read and compute happen in an `INSERT … SELECT` before the `UPDATE` takes its lock. Correctness depends on lock timing I haven't verified. Rejected for now. |
| Optimistic: compute, then refuse if any cell changed since it was read | No waiting on disjoint slices. | Needs a version stamp per cell, an extra compare over up to 3M rows, and a retry prompt in the UI. |
| Append-only delta ledger (`FACT_SPREAD_DELTAS`) | No table-level queuing. | Post-MVP (agents.md §6.3). Every read becomes base + deltas. |

**Decision:** explicit lock row. It answers the brief's question "can two planners spread at the same time without losing edits?" with a provable yes. The cost is that the second planner waits about one spread's duration, roughly 5–10 s on X-Small.

## Part 2: undo after a later overlapping spread
| Option | For | Against |
| --- | --- | --- |
| **Restore only cells still holding this spread's `new_val`; if any don't, refuse and name the later spread(s). The planner undoes those first (LIFO).** | Never destroys another planner's later work, which is the reason ADR-0004 rejected Time Travel. Messages are specific. | A planner can be blocked by a colleague's spread and has to coordinate. |
| Restore `old_val` regardless | Always succeeds. | Silently overwrites the later spread's cells and breaks its tie-out. This is the same defect as Time Travel. Rejected. |
| Restore only the untouched cells (partial undo) | Always does something. | Leaves a slice that ties to neither target, so it's unexplainable to the planner. Rejected. |
| Re-apply as a delta (`cell += old − new`) | Composes with later spreads. | The later spread's target no longer ties, and its journal becomes wrong. Rejected. |

**Decision:** refuse with LIFO. `status` moves `APPLIED → UNDONE` with `undone_by` and `undone_at`, and a second undo is refused. Tested: undoing Italy while Italy × Dairy is applied is refused and names the Dairy spread. Undoing Dairy, then Italy, returns Italy to exactly 12,000,000.

## Consequences
* `SPREAD_LOCK` must hold a row for every version × scenario. Scenario cloning (`SP_CREATE_SCENARIO`) must insert one.
* Lock changes (`SP_SET_LOCK`) take the same lock row and are journalled as `LOCK` or `UNLOCK`.
* Still to measure: the second planner's wait time on XS–L warehouses (`tests/bench_ex2.py concurrency`).

## Revisit if
Francesco answers F8 with "apply it on top of the first", or the 20-planner pattern (L2) makes same-scenario queuing visible. The next step would then be a per-country lock row, which unblocks disjoint countries, before an optimistic or ledger design.
