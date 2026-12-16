# ADR-0002: Full-precision calculation, per-cell display rounding

* **Status:** Accepted, 15 Dec 2026

## Context
Rounding at every step was tested against the brief and breaks its published figures: Test 1 Oct net sales comes out as 57,190 instead of 57,183, Dec Total BO as 885 instead of 884, and total net sales as 259,935 instead of 259,991. Full precision reproduces every published figure.

## Decision
All formulas and the month-to-month roll-forward run at full precision (`NUMBER(38,10)` or `FLOAT`). Each cell is rounded to whole units for display only. Rounded values are never fed into the next formula or month.

## Consequences
* Displayed cells may not sum exactly to a displayed total (a difference of 1–2 units).
* Still open: whether the Total column should sum the rounded cells or round the full-precision total (see open questions).
