# Architecture Decision Records

Each ADR records one decision: its context, the decision and its consequences. Status is `Accepted`, `Proposed` or `Superseded by ADR-NNNN`. Open items live in `../open_questions.md`.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-exercise-1-scope.md) | Exercise 1 runs at one brand × one customer, no products | Accepted |
| [0002](0002-full-precision-display-rounding.md) | Full-precision calculation, per-cell display rounding | Accepted |
| [0003](0003-exercise-2-top-down-cascade.md) | Exercise 2 top-down at country × month; subtotals derived from leaves | Accepted |
| [0004](0004-undo-via-spread-journal.md) | Undo via spread journal, not Time Travel | Accepted |
| [0005](0005-stored-procedure-calc-engine.md) | Stored procedures as the calculation engine; no Dynamic Tables or tasks | Accepted |
| [0006](0006-single-grid-cell-locking.md) | One Excel-style grid with cell-level locks | Accepted (technology: ADR-0010) |
| [0007](0007-explicit-user-identity.md) | Pass the real planner identity explicitly into writeback | Accepted |
| [0008](0008-largest-remainder-rounding.md) | Largest-remainder rounding for spreads | Accepted |
| [0009](0009-hybrid-tables.md) | Standard tables by default; Hybrid Tables for Ex 1 only if benchmarks need them | Accepted |
| [0010](0010-streamlit-custom-grid-component.md) | Streamlit in Snowflake with a custom grid component; SPCS React deferred | Accepted (pending spike) |
