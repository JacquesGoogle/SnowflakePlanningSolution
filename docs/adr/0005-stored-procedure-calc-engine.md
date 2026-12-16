# ADR-0005: Stored procedures as the calculation engine

* **Status:** Accepted, 15 Dec 2026

## Context
Edits must reach the screen in under 2 s (Exercise 1) and in under 5 s or 15 s (Exercise 2 spreads). Dynamic Tables and scheduled tasks have a minimum lag of about 60 s. Calculating only in the UI would let the logic drift from SQL and would not test Snowflake.

## Decision
Parameterised Snowflake stored procedures and recursive CTEs are the single source of truth. For Exercise 1, one call validates the edit, writes the input, appends to the audit log, recalculates the slice and returns it, all in one transaction. For Exercise 2, `SP_SPREAD` and `SP_UNDO_SPREAD` play the same role.

## Consequences
* Locks and range checks are enforced in Snowflake as well as in the grid.
* Any client-side preview math must be checked against the procedures by automated parity tests.
* Writeback options (append-only `INSERT`, `MERGE`) still need to be benchmarked. Hybrid Tables are covered by ADR-0009.
