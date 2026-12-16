# ADR-0006: One Excel-style grid with cell-level locks

* **Status:** Accepted, 15 Dec 2026. Grid technology is open.

## Context
`st.data_editor` locks whole columns only. Splitting input rows and formula rows into separate tables breaks the report layout. Reverting an edit after it has been typed breaks the rule that formula cells can't be typed into.

## Decision
Use a single grid with per-cell locks and colour coding: orange for input, blue for recalculated, grey for actuals.

## Consequences
* A custom component is needed. The candidates are AG Grid Community or Glide Data Grid on SPCS, or a custom Streamlit-in-Snowflake JS component. The choice is open with Yanny.
* Options are compared in `docs/ui_options/`: Plan A (Streamlit plus a custom grid component), Plan B (React on SPCS), Plan C (native `st.data_editor` with a transposed layout, as a fallback).
