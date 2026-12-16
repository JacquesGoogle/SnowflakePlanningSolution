# Plan C: native `st.data_editor` with a transposed layout

* **Status:** Fallback and day-1 engine-testing screen (ADR-0006, ADR-0010). Its layout needs Francesco's acceptance.
* **Owner:** whoever builds the Exercise 1 engine; no JS skills needed
* **Related:** `plan_a_streamlit_custom_component.md`, `plan_b_spcs_react.md`

## Summary
Use Streamlit's built-in `st.data_editor` with no custom JS. It can lock only whole columns, so the Exercise 1 report is transposed: **months become rows and report lines become columns**. Every column then holds a single report line, which is either an input in every month or a formula in every month, so whole-column locks become enough.

## Layout
Editable editor (open months only):

| Month | % blocked BO | % BOR | Total O | % blocked O | ... | Net sales (locked) |
| --- | --- | --- | --- | --- | --- | --- |
| Oct | input | input | input | input | ... | formula |
| Nov | input | input | input | input | ... | formula |
| Dec | input | input | input | input | ... | formula |

A separate read-only table below it holds the **Total** row. In later versions, the same goes for **closed months** (actuals), because `st.data_editor` can't lock rows.

Exercise 2 keeps its natural layout (country × month plus Full year, all editable). Its **Total** row goes in a separate read-only table.

## How it works
1. Formula columns are set with `disabled=...`. The % columns use `st.column_config.NumberColumn(min_value=0, max_value=1)` to refuse out-of-range values.
2. When an edit is detected, the app calls the writeback procedure (ADR-0005) with the identity from `st.user` (ADR-0007).
3. Streamlit reruns and shows the returned slice.

## Meets the brief?
| Requirement | Plan C |
| --- | --- |
| Original report layout | **No:** transposed, about 19 columns wide, with Total split into a separate table |
| Per-cell locks; locked cells can't be typed into | Partly: input and formula columns, yes; the Total row and closed months only by moving them to a separate table |
| Orange, blue and grey colour coding | **Unverified** how far `st.data_editor` supports per-cell styling |
| Excel-style keyboard entry | Basic editing only |
| Out-of-range values refused | Yes, through column config and in the procedure |
| Ex 1: edit to screen in under 2 s | Unknown: one rerun per edit; must be measured |
| Ex 2: drill-down over about 3M cells | Limited: separate tables or filters per level |

## Pros
* No custom JS, no containers, nothing to verify about components or SPCS.
* Can be built on the trial account on day 1.
* Guarantees a working screen for the engine benchmarks, whatever happens with Plans A and B.

## Cons and risks
* Breaks the familiar report layout. That weakens the demo's answer to "can Snowflake give Excel-style planning?".
* Separate Total and closed-month tables are a mild form of the splitting that `agents.md` guardrail 3 warns against.
* Fewer grid features: colour coding, keyboard navigation and partial redraw.

## Open questions
* **Francesco:** would a transposed layout with a separate Total table satisfy the brief's "Excel-style" requirement, as a fallback or for the final demo?
* **Yanny:** how much effort does Plan C save compared with Plan A, and does it feel acceptable to use?

## Decision triggers
* **Use as the primary UI if:** both A and B fail their spikes, and Francesco accepts the layout.
* **Otherwise:** keep it as the day-1 screen for testing the engines, and replace it when A or B is ready.
