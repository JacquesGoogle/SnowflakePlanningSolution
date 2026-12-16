# ADR-0014: The baseline has no locks; 50 Italy customers are pre-designated and locked by Test 9

* **Status:** Accepted, 16 Dec 2026. Chosen in the build session from the options below.
* **Related:** ADR-0012 (locks always bind), ADR-0015 (data generator)

## Context
The brief asks for generated data with "some locked cells", and Test 9 locks 50 Italy customers. Two other tests constrain where locks can be:
* **Test 8** is Francesco's worked example. Italy full year 12,000 → 13,200 must move **every** Italy month and leaf by exactly +10% (Mar 1,000 → 1,100, Esselunga €12,000 → €13,200).
* **Test 1** ("All countries +5%") expects all ≈3M cells +5% with mix kept everywhere.

Under ADR-0012, locked cells hold their value. So any lock inside a spread's slice makes the other cells move by more than the headline percentage.

## Options considered
| Option | For | Against |
| --- | --- | --- |
| **A. No locks in the baseline. `DIM_CUSTOMER.lock_group = 'T9'` marks 50 Italy customers; Test 9 locks them with `SP_SET_LOCK`, spreads, checks, and the test reset clears them** | Tests 1 and 8 reproduce the brief exactly. Test 9 still has 50 real locked customers (30,000 cells, spread across all 3 channels). Locking is exercised through the same procedure the UI will use. | The data as delivered has no locked cells, so "some locked cells in the data" is met only during Test 9. |
| B. 50 Italy customers locked permanently | Data matches the brief's "generate … some locked cells" literally. Test 9 is natural. | Test 8 can't match Francesco: the unlocked cells absorb more than +10%, and months move by different amounts because the locked share varies by month. Esselunga would not be exactly €13,200. Test 1 is not +5% everywhere. |
| C. Locked customers permanently in another country (e.g. Germany), plus Test 9 locks Italy | Locks in the data, and Francesco's Italy example stays exact. | Test 1 (grand total +5%) still can't be +5% everywhere. Two lock populations to explain. |
| D. Random locked cells scattered across all countries | Most "realistic". | Breaks Tests 1, 2, 8 and 9's clean expectations at once. Hardest to verify. |

## Decision
Option A. The designated customers are those with `MOD(customer_number − 1, 10) = 5` in Italy (C0506, C0516, … C0996): 5 Key accounts, 20 Modern trade and 25 Traditional trade. Esselunga, Conad and Customer 0587 are not among them.

## Justification
Francesco's worked example is the strongest acceptance evidence we have, and only A keeps it exact while still proving locks at the scale Test 9 asks for. Measured with A: Test 9 locks 30,000 cells; 0 change; the remaining 270,000 cells tie to 13,200,000 with shares of the unlocked total within 0.0001 points.

## Consequences
* The demo shows locks by locking first (`SP_SET_LOCK` or a future UI action), not by starting from locked data.
* `SP_SPREAD_RESET` (a test fixture) clears locks along with the values.

## Revisit if
Francesco wants the delivered dataset to contain locks. Option C is then the smallest change: seed Germany's T9-equivalent with `is_locked = TRUE`, and relax Test 1's expectation to "+5% on unlocked cells".
