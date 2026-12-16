# ADR-0001: Exercise 1 runs at one brand × one customer

* **Status:** Accepted, 15 Dec 2026

## Context
The brief describes the FRC table as "product line × month × report line", but its example report and all five tests are a single slice with no product breakdown. Exercise 1 exists to prove the recursive roll-forward and the <2 s edit latency, not scale.

## Decision
Exercise 1 runs at the lowest level of detail shown in the brief: one brand × one customer, no product dimension. There's one slice per version and scenario: Oct–Dec plus Total, 19 report lines.

## Consequences
* There's no cross-slice total to maintain, and the whole slice is recalculated on every edit.
* Multiple brands, customers or products are out of scope for the demonstrator. The schema keeps `brand_id` and `customer_id` so they can be added later.
