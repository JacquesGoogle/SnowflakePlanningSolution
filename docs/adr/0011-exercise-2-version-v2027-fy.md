# ADR-0011: Exercise 2 data lives in its own Jan–Dec version, `V2027_FY`

* **Status:** Accepted, 16 Dec 2026. Chosen in the build session from the options below.
* **Related:** ADR-0003 (top-down report), agents.md §2 (rolling 12-month versions), open question L1

## Context
Every fact table is scoped by `version_id × scenario_id` (agents.md §3). The only version so far is `V2026_10`, a rolling cycle covering **Oct 2026 – Sep 2027**, used by Exercise 1. Francesco's Exercise 2 report and its reference numbers are laid out **Jan – Dec** (Italy Jan 850 … Dec 1,350, Full year 12,000). `DIM_SCENARIO.scenario_id` is the primary key on its own, so a scenario id belongs to exactly one version.

## Options considered
| Option | For | Against |
| --- | --- | --- |
| **A. New version `V2027_FY` (Jan–Dec 2027), scenario `S_FY_BASE`** | Columns, seasonality and every reference figure line up with the brief one-to-one, so Test 8 can be checked cell by cell. No change to Exercise 1 data. | Two versions with different horizons. Exercise 1 and Exercise 2 can't be shown side by side in one version yet. Departs from the "every version is a rolling cycle" model. |
| B. Reuse `V2026_10` with `S_BASE` (Oct–Sep) | One version for the whole demo, consistent with the rolling-cycle model and Phase 4 pre-seeding (`V2026_10`, `V2026_11`). | Columns run Oct → Sep, so Francesco's table has to be re-ordered and his "Jan … Dec, Full year" no longer reads the same. The Full year then spans two calendar years. `S_BASE` would hold both exercises' data, coupling their resets. |
| C. Reuse `V2026_10` but relabel months Jan–Dec | Keeps one version id. | The month dates would be false (Jan labelled on an Oct date). Rejected: it corrupts the time dimension that Accuracy and rolling cycles depend on. |
| D. No version for Exercise 2 | Simplest table. | Breaks the mandatory version × scenario isolation (§3) and scenario cloning. Rejected. |

## Decision
Option A. `DIM_VERSION` gets `V2027_FY` ("FY 2027 Jan – Dec", `start_month 2027-01-01`, `end_month 2027-12-01`, `actuals_cutoff_month 2026-12-01`, so all 12 months are open forecast months). `DIM_SCENARIO` gets `S_FY_BASE` ("Baseline"). A `SPREAD_LOCK` row exists for that pair.

## Justification
The point of Exercise 2 is to prove the spread against Francesco's numbers. Option A is the only one where his table can be compared without translation, and `tests/test_ex2.py` checks his Italy months, Total row and three named cells exactly. The cost (a second version with a calendar horizon) is a labelling question and is cheap to reverse, because the generator is deterministic and takes about 15 s.

## Consequences
* The Module B page defaults to `V2027_FY · Baseline`. Module A stays on `V2026_10 · Baseline`.
* Phase 4's rolling cycles (`V2026_10`, `V2026_11`) don't yet hold Exercise 2 data. If the demo needs both modules in one cycle, rerun `sql/04_ex2_data.sql` with that version's 12 months. The month list and version id are the only inputs to change.
* Scenario ids are global (`S_FY_BASE`, not `S_BASE`) because `DIM_SCENARIO` is keyed on `scenario_id` alone.

## Revisit if
Francesco or Lorenzo (L1) want Exercise 2 inside the rolling cycle, or the demo must show both modules in one version.
