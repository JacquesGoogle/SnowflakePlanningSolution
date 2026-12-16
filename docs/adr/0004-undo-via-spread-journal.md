# ADR-0004: Undo via spread journal, not Time Travel

* **Status:** Accepted, 15 Dec 2026

## Context
Time Travel (`AT(STATEMENT => ...)`) restores a whole table to a point in time. That would also wipe out edits other planners made after the spread being undone.

## Decision
Every spread writes `SPREAD_JOURNAL` (one row per `spread_id`) and `SPREAD_JOURNAL_DETAIL` (`spread_id, cell_id, old_val, new_val`). `SP_UNDO_SPREAD` restores only the cells listed for that `spread_id`.

## Consequences
* Undo is scoped to the planner's own spread and is auditable.
* The journal adds write volume: up to about 3M detail rows for a grand-total spread. This needs to be included in the performance benchmarks.
* When a later spread overlaps the same cells, undo is refused and names the later spread; overlapping undos run last-in, first-out (ADR-0013).
* The detail table also serves as the spread's work table, and only changed cells are journalled (ADR-0016).
