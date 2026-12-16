# ADR-0007: Pass the real planner identity explicitly

* **Status:** Accepted, 15 Dec 2026

## Context
Streamlit in Snowflake runs with owner's rights by default, so `CURRENT_USER()` returns the app owner, not the planner. The audit log must record the real user.

## Decision
The UI captures the planner's identity (`st.user` or the SSO header) and passes it as a parameter to every writeback procedure.

## Consequences
* Procedures must not rely on `CURRENT_USER()` for audit fields.
* How to capture identity reliably under the chosen hosting option is still open with Yanny.
