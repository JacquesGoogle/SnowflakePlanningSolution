# ADR-0003: Exercise 2 is planned top-down; subtotals are derived from leaves

* **Status:** Accepted, 15 Dec 2026

## Context
Francesco's example is a net sales (€k) report by country × month with a Full year column and a Total row. The planner types Italy full year 12,000 → 13,200, and every Italy leaf moves +10% while keeping its mix.

## Decision
* The planner edits country × month or country full-year totals.
* The spread writes only to `customer × product × month` leaf cells. A full-year edit spreads across all 12 months in one pass, which keeps seasonality.
* Subtotals are never stored as editable values. Every subtotal is a `SUM` over the leaves, either through views or through slice-scoped aggregates refreshed in the same procedure call.

## Consequences
* The roll-up check (every total equals the sum of its cells) holds by construction.
* Only leaves under the edited slice change, so "nothing else moves" is verifiable by snapshot comparison.
* The brief says "any level", and several tests edit at category, product, customer or channel level. Which of those levels the demo grid exposes is still an open question (F4). The engine accepts all of them; the UI exposes country × month and country full year only (ADR-0012).
