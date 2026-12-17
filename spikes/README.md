# Spikes

Alternatives we built and tested, then didn't adopt (or haven't yet). Each folder has the code to rerun it and a README with the question and outcome. The findings and decision live in the linked ADR. Nothing here is part of the product or deployed with `PLANNING_APP`.

| Spike | Question | Outcome | ADR |
| --- | --- | --- | --- |
| [`streamlit_aggrid/`](streamlit_aggrid/) | Can `streamlit-aggrid` (AG Grid Community) replace the custom Exercise 1 grid? | No. Per-cell locks need JsCode, which an eval-blocking CSP like Snowflake's stops. The CSP-safe variant misses the 2 s target. Keep the custom grid. | [ADR-0017](../docs/adr/0017-streamlit-aggrid-spike.md) (Proposed) |
