# ADR-0009: Standard tables by default; Hybrid Tables only if benchmarks need them

* **Status:** Accepted, 16 Dec 2026

## Context
Hybrid Tables (Unistore) offer low-latency point reads and writes, enforced constraints and row-level locking. That suits Exercise 1 edits, which are small transactional writes of about 57 cells per slice. However:
* Snowflake docs: "Hybrid tables are not supported in trial accounts" ([limitations](https://docs.snowflake.com/en/user-guide/tables-hybrid-limitations)). We start on an Enterprise trial.
* Exercise 2 spreads are bulk updates of up to 3M rows, followed by a sort and aggregation. Standard columnar tables clustered by `(version_id, scenario_id, country_id, month_date)` suit that better.
* An Exercise 1 slice is small, so standard tables may already meet the <2 s target. This is not yet measured.

## Decision
* Exercise 1 (`FACT_FRC_PLAN`, `FRC_AUDIT_LOG`) is built on standard tables first, and edit-to-screen latency is measured.
* Hybrid Tables are tried for those two tables only on the SDG account, and only if the target is missed or the two-session test shows edits queueing.
* Exercise 2 (`FACT_SPREAD_PLAN`, spread journal) stays on standard tables.

## Consequences
* No dependency on a feature the trial account can't provide.
* If Hybrid Tables are adopted, follow the documented guidance: use `INSERT`/`UPDATE` rather than `MERGE` for small writes, set `READ_LATEST_WRITES` where another session must see an edit immediately, and note that `CHECK` constraints can only be defined at table creation.
* The benchmark results feed the brief's recalculation and concurrency questions.
