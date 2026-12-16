# ADR-0008: Largest-remainder rounding for spreads

* **Status:** Accepted, 15 Dec 2026

## Context
Check 1 requires the leaves under a slice to add up exactly to the typed number after rounding. Rounding each cell independently drifts from that total.

## Decision
Round each leaf to whole €, then give the leftover units to the cells with the largest remainders (`ROW_NUMBER() OVER (ORDER BY remainder DESC)`). The report shows leaf sums in €k.

## Consequences
* The leaves tie exactly to the target, and shares stay within 0.01 points.
* The sort over up to 3M rows has a cost that must be benchmarked against the 5 s and 15 s targets.
* A typed €k target is treated as an exact € amount, pending F7 (ADR-0012). The remainder is computed in exact integer arithmetic so it can't drift.
* Measured: shares stay within 0.0004 points. But because Francesco's totals average about €19 per cell, a +5% spread leaves about half of all cells at their old whole-€ value (ADR-0012 §5).
