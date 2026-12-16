# ADR-0012: The `SP_SPREAD` contract: slices, methods, locks, targets and the share check

* **Status:** Accepted, 16 Dec 2026, as **working assumptions** pending Francesco (F4, F5, F6, F7). Each item below is cheap to change in `sql/05_ex2_engine.sql` if he answers differently.
* **Related:** ADR-0003, ADR-0008, `tests/test_ex2.py`

## Context
The brief names three spread formulas (proportional, proportional with locks, zero base) and says a planner can type "at any level". It doesn't say which levels are editable (F4), what happens when a target is below the locked cells (F5), what "mix kept" means once locks exist (F6), or how a typed €k target maps to whole-€ leaves (F7).

## 1. Slices: a structured filter, not SQL (F4)
| Option | For | Against |
| --- | --- | --- |
| **Structured object** `{country_id, channel_id, customer_id, category_id, brand_id, product_id, month_from, month_to, customer_ids}`; unknown keys refused | No SQL injection. A typo can't silently widen a spread to the whole plan. Covers all 11 tests. Bound values keep partition pruning. | A new slice type needs a code change. No OR-logic (e.g. "Italy or Spain"). |
| Raw SQL predicate string | Any slice at all. | Injection risk from the UI. Hard to validate. A bad predicate can spread over 3M cells. Rejected. |
| Fixed levels only (country × month, country FY) | Matches the decided UI scope exactly. | Tests 3–7 and 10 need category, product, customer, channel and quarter slices. Rejected. |

**Decision:** the structured object. The **engine** accepts every level the 11 tests need. The **UI** exposes only country × month and country full year (ADR-0003) until Francesco answers F4. `filter_predicate` in `SPREAD_JOURNAL` stores the object as JSON.

## 2. Methods and locks
| Option | For | Against |
| --- | --- | --- |
| **`PROPORTIONAL` honours locks always; falls back to zero base when the unlocked base is 0. `ZERO_BASE` forces last-year/even.** | A lock can't be overridden by picking a different method, which is what a lock is for. One proportional formula covers both of the brief's proportional rules (with no locks, locked = 0 and it reduces to the plain rule). | Can't "spread over everything, ignoring locks" in one call. You unlock first (`SP_SET_LOCK`). |
| Three methods: plain proportional (ignores locks), proportional with locks, zero base | Mirrors the brief's three headings literally. | "Plain" would overwrite locked cells, and there's no business case for a lock that a spread ignores. Rejected. |
| Zero base only on request | Explicit. | A spread into an empty slice (Test 10) would fail or leave zeros, against the brief ("not left at 0"). Rejected. |

`method_used` (`PROPORTIONAL`, `ZERO_BASE_LY`, `ZERO_BASE_EVEN`) is returned and journalled, so the fallback is visible.

## 3. Target below the locked sum (F5)
| Option | For | Against |
| --- | --- | --- |
| **Reject with an error naming the locked total** | No negative sales. No silent change to locked cells. The planner sees exactly what to do (unlock or raise the target). | One extra round trip for the planner. |
| Warn, then breach the locks | Always applies a number. | Breaks check 4 (locks hold). Rejected. |
| Allow negative unlocked cells | Ties out mathematically. | Negative net sales on leaves is nonsense for this data. Rejected. |
| Clamp unlocked to 0 and miss the target | No negatives. | Breaks check 1 (exact tie-out) silently. Rejected. |

**Decision:** reject. Tested in `test_ex2.py` ("Guards").

## 4. What check 2 measures (F6)
| Option | For | Against |
| --- | --- | --- |
| **Each unlocked cell's share of the slice's *unlocked* total, within 0.01 points; zero-base cells exempt (checked by check 4)** | This is invariant under the brief's own locked formula, so it's the only reading the formula can satisfy. | Differs from a literal "share of the slice" whenever locks exist. |
| Share of the whole slice | Literal reading. | Fails by construction with locks: locked cells hold, so everyone else's share of the full slice must change. Rejected. |

**Decision:** share of the unlocked total. With no locks the two readings are identical, which covers Tests 1–8.

## 5. €k target versus € leaves (F7)
| Option | For | Against |
| --- | --- | --- |
| **Typed €k × 1,000 is an exact € target (13,200 → €13,200,000); leaves are whole €; largest remainder ties exactly** | Check 1 holds to the euro. Leaves stay integers, so nothing drifts on later spreads. | A +5% on a €3 cell can't be "+5%". It stays €3 or becomes €4. Measured: a grand-total +5% changes 1.54M of 3M cells, and the rest round back to their old value. Shares still hold within 0.0004 points. |
| Leaves in cents (`NUMBER(18,2)`) | Fewer cells "fail to move". | The brief says whole € leaves. Twice the remainders to distribute. Still not literally +5% at €0.03. |
| Leaves unrounded (`FLOAT`) | Every cell moves exactly ×1.05. | Leaves no longer sum exactly to the typed number in decimal (check 1), and the brief asks for rounding. Rejected. |

**Decision:** exact € (ADR-0008). Largest remainder uses exact integer arithmetic: `r = b·free − floor·Σb`, so decimal rounding can't break the tie. The UI shows €k rounded.

## Consequences
* Every slice key is a bind variable, so no dynamic SQL is used.
* Francesco's data averages about €19 per cell (57.36M over 3M cells), so "every cell +5%" can't be literal at whole-€ precision. That's a property of the brief's own numbers, not of the engine. Raise it with Francesco together with F7.
