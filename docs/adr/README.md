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
| [0011](0011-exercise-2-version-v2027-fy.md) | Exercise 2 data in its own Jan–Dec version `V2027_FY` | Accepted |
| [0012](0012-spread-contract.md) | `SP_SPREAD` contract: structured slices, locks always bind, reject below locked sum, unlocked-share check, exact € targets | Accepted (assumptions F4–F7) |
| [0013](0013-spread-concurrency-and-undo-order.md) | Overlapping spreads serialise on a lock row; overlapping undos run LIFO | Accepted (assumption F8) |
| [0014](0014-locked-customers-applied-in-test-9.md) | No locks in the baseline; 50 Italy customers designated and locked by Test 9 | Accepted |
| [0015](0015-exercise-2-synthetic-data.md) | Deterministic synthetic data tied exactly to Francesco's reference | Accepted |
| [0016](0016-spread-write-path-and-benchmarking.md) | Journal-first spread write path; benchmark on standard Gen2 warehouses; XS–L and concurrency results | Accepted (5 s country target open) |
| [0017](0017-streamlit-aggrid-spike.md) | streamlit-aggrid spike: JsCode blocked by the CSP; keep the custom grid, bundle AG Grid ourselves if Ex 2 needs it | Proposed (Snowsight check open) |
| [0018](0018-module-b-preview-confirm-ui.md) | Module B screen: instant browser preview, Snowflake confirms, on-demand breakdowns | Accepted |
| [0019](0019-measure-on-real-table-optima-layout.md) | Spreads measured on the real table, not a clone; Optima Clustering keeps the layout; hand-made country × month layout rejected | Accepted |
