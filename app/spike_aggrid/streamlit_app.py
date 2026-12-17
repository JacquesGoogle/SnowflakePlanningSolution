"""Spike: Exercise 1 grid on streamlit-aggrid (AG Grid Community) instead of the custom component (ADR-0010, ADR-0017).

Two lock variants, chosen in the sidebar:
* A, JsCode: per-cell `editable` and `cellClass` callbacks. streamlit-aggrid evaluates JsCode with `new Function`,
  which the Streamlit in Snowflake CSP may block.
* B, no JsCode: month columns are editable, colours come from CSS keyed on row-index/col-id, and SP_FRC_EDIT
  refuses edits to locked cells (the grid then reloads). Nothing is evaluated in the browser.
"""
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st
from st_aggrid import AgGrid, GridOptionsBuilder, JsCode

# frc_data.py sits one level up in the repo; the deploy script copies it next to this file on the stage.
sys.path.append(str(Path(__file__).resolve().parent.parent))
import frc_data as db  # noqa: E402

st.set_page_config(page_title="AG Grid spike", layout="wide")

MONTHS = [("2026-10-01", "Oct"), ("2026-11-01", "Nov"), ("2026-12-01", "Dec")]
VERSION, SCENARIO = "V2026_10", "S_BASE"
KEY = "agg_state"

# Same rows as app/frc_grid.js. f: int | pct | price.
ROWS = [
    {"sec": "BACKORDER"},
    {"k": "total_bo", "l": "Total BO", "f": "int", "opening_actual": True},
    {"k": "pct_blocked_bo", "l": "% blocked BO", "f": "pct", "input": True},
    {"k": "free_bo", "l": "Free BO", "f": "int"},
    {"k": "pct_bor", "l": "% BOR", "f": "pct", "input": True},
    {"k": "free_bo_shipped", "l": "Free BO shipped", "f": "int"},
    {"sec": "ORDER BY DELIVERY DATE"},
    {"k": "total_o", "l": "Total O by delivery date", "f": "int", "input": True},
    {"k": "pct_blocked_o", "l": "% blocked O", "f": "pct", "input": True},
    {"k": "free_o_req", "l": "Free O requested in the month", "f": "int"},
    {"k": "pct_delper", "l": "% DELPER", "f": "pct", "input": True},
    {"k": "free_o_shipped", "l": "Free O shipped", "f": "int"},
    {"k": "tot_shipped", "l": "TOT shipped (BO + O)", "f": "int"},
    {"sec": "NET SALES"},
    {"k": "price", "l": "Price (net of discounts)", "f": "price", "input": True},
    {"k": "gross", "l": "Gross turnover", "f": "int"},
    {"k": "pct_returns", "l": "% Returns", "f": "pct", "input": True},
    {"k": "returns", "l": "Returns", "f": "int"},
    {"k": "markdown", "l": "Markdown", "f": "int", "input": True},
    {"k": "net_turnover", "l": "Net turnover", "f": "int"},
    {"k": "pct_bonus", "l": "% End year bonus", "f": "pct", "input": True},
    {"k": "net_sales", "l": "Net sales", "f": "int"},
]
BY_KEY = {r["k"]: r for r in ROWS if "k" in r}
LABEL_TO_MONTH = {lbl: key for key, lbl in MONTHS}


def fmt(v, f):
    if v is None:
        return ""
    if f == "pct":
        return f"{round(v * 100, 1):g}%"
    if f == "price":
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return f"{round(v):,}"


def parse(row, text):
    """Mirror of parseInput() in frc_grid.js. Returns (value, error)."""
    t = str(text).strip().replace(",", "").rstrip("%")
    try:
        n = float(t)
    except ValueError:
        return None, "Enter a number"
    if row["f"] == "pct":
        if n < 0 or n > 100:
            return None, "Percentages must be between 0% and 100%"
        return n / 100, None
    if n < 0:
        return None, "Value cannot be negative"
    return n, None


def kind(row, month_index):
    if row.get("opening_actual") and month_index == 0:
        return "actual"
    return "input" if row.get("input") else "calc"


def grid_rows(cells, changed):
    out = []
    for row in ROWS:
        if "sec" in row:
            out.append({"line": row["sec"], "k": "", "sec": True, "input": False, "chg": ""})
            continue
        rec = {"line": row["l"], "k": row["k"], "sec": False, "input": bool(row.get("input")),
               "chg": " ".join(lbl for key, lbl in MONTHS if (key, row["k"]) in changed)}
        for key, lbl in MONTHS:
            rec[lbl] = fmt(cells[key][row["k"]], row["f"])
        rec["Total"] = fmt(cells["Total"][row["k"]], row["f"])
        out.append(rec)
    return out


def css_for(changed):
    """Variant B: colours by row-index/col-id, no callbacks. Row order is fixed, so row-index is stable."""
    css = {
        ".ag-cell": {"text-align": "right"},
        ".ag-cell[col-id='line']": {"text-align": "left"},
        ".ag-cell[col-id='Total']": {"font-weight": "700", "background": "#f3f4f6"},
    }
    for i, row in enumerate(ROWS):
        r = f".ag-row[row-index='{i}']"
        if "sec" in row:
            css[f"{r} .ag-cell"] = {"background": "#374151", "color": "#fff", "font-weight": "700"}
            continue
        for mi, (key, lbl) in enumerate(MONTHS):
            colour = {"actual": "#d1d5db", "input": "#fed7aa", "calc": "#fff"}[kind(row, mi)]
            if (key, row["k"]) in changed:
                colour = "#fdba74" if row.get("input") else "#bfdbfe"
            css[f"{r} .ag-cell[col-id='{lbl}']"] = {"background": colour}
    return css


# Variant A: the same rules as callbacks (evaluated with new Function by streamlit-aggrid).
JS_EDITABLE = JsCode("function(p){ return p.data.input === true; }")
JS_CELL_CLASS = JsCode("""function(p){
  if (p.data.sec) return 'c-sec';
  var f = p.colDef.field;
  if (f === 'Total') return 'c-tot';
  var base = (p.data.k === 'total_bo' && f === 'Oct') ? 'c-actual' : (p.data.input ? 'c-input' : 'c-calc');
  return (' ' + p.data.chg + ' ').indexOf(' ' + f + ' ') >= 0 ? base + ' c-chg' : base;
}""")
CSS_A = {
    ".ag-cell": {"text-align": "right"},
    ".ag-cell[col-id='line']": {"text-align": "left"},
    ".c-sec": {"background": "#374151 !important", "color": "#fff", "font-weight": "700"},
    ".c-tot": {"font-weight": "700", "background": "#f3f4f6"},
    ".c-actual": {"background": "#d1d5db"},
    ".c-input": {"background": "#fed7aa"},
    ".c-calc": {"background": "#fff"},
    ".c-chg.c-calc, .c-chg.c-actual": {"background": "#bfdbfe"},
    ".c-chg.c-input": {"background": "#fdba74"},
}


def grid_options(variant):
    gb = GridOptionsBuilder()
    gb.configure_default_column(sortable=False, filter=False, resizable=True, suppressMovable=True,
                                suppressHeaderMenuButton=True)
    gb.configure_column("line", header_name="Line", pinned="left", width=240, editable=False)
    for _, lbl in MONTHS:
        if variant == "A":
            gb.configure_column(lbl, width=120, editable=JS_EDITABLE, cellClass=JS_CELL_CLASS)
        else:
            gb.configure_column(lbl, width=120, editable=True)
    gb.configure_column("Total", width=120, editable=False,
                        **({"cellClass": JS_CELL_CLASS} if variant == "A" else {}))
    for hidden in ("k", "sec", "input", "chg", "gen"):
        gb.configure_column(hidden, hide=True)
    gb.configure_grid_options(singleClickEdit=True, stopEditingWhenCellsLoseFocus=True,
                              enterNavigatesVerticallyAfterEdit=True, suppressCellFocus=False)
    return gb.build()


variant = st.sidebar.radio("Lock variant", ["A", "B"], format_func=lambda v: {
    "A": "A: JsCode callbacks (per-cell locks)",
    "B": "B: no JsCode (CSS colours, server refuses)"}[v])

if KEY not in st.session_state:
    st.session_state[KEY] = {"cells": db.load_slice(VERSION, SCENARIO)["cells"], "changed": set(),
                             "msg": None, "server_ms": None, "rows": None, "gen": 0}
S = st.session_state[KEY]
user = db.planner_identity()


def on_grid_change(resp):
    """Find the edited cell by diffing against what was sent, then call SP_FRC_EDIT."""
    df = resp.data
    if df is None or S["rows"] is None:
        return
    edit = None
    for i, sent in enumerate(S["rows"]):
        if sent["sec"]:
            continue
        for _, lbl in MONTHS + [(None, "Total")]:
            new = df.iloc[i][lbl]
            if str(new) != sent[lbl]:
                edit = (sent["k"], lbl, new)
    if edit is None:
        return
    k, lbl, text = edit
    row = BY_KEY[k]
    value, err = (None, None)
    if lbl == "Total":
        err = "Total column cells are locked and cannot be edited."
    else:
        value, err = parse(row, text)
    if err is None:
        t = time.time()
        res, _ = db.call_edit(VERSION, SCENARIO, user, LABEL_TO_MONTH[lbl], k, value)
        S["server_ms"] = round((time.time() - t) * 1000)
        if res.get("ok"):
            old = S["cells"]
            S["cells"] = res["cells"]
            S["changed"] = {(m, line) for m, _ in MONTHS for line in BY_KEY
                            if abs((res["cells"][m][line] or 0) - (old[m][line] or 0)) > 1e-9}
            S["msg"] = None
        else:
            err = res.get("error", "Edit refused")
    if err:
        S["msg"] = err + " - nothing changed."
        S["changed"] = set()
    S["gen"] += 1  # changes the data hash, so the grid reloads and a refused value is replaced (server_wins)


st.title("AG Grid spike: Exercise 1")
st.caption(f"streamlit-aggrid, AG Grid Community | Variant {variant} | Version {VERSION} | Planner: {user}")
status = st.empty()
if S["msg"]:
    status.error(S["msg"])
elif S["server_ms"] is not None:
    status.success(f"Saved. Snowflake call {S['server_ms'] / 1000:.2f} s")
else:
    status.info("Ready")

S["rows"] = grid_rows(S["cells"], S["changed"])
AgGrid(
    pd.DataFrame(S["rows"]).assign(gen=S["gen"]),
    gridOptions=grid_options(variant),
    height=720,  # height=None (autoHeight) renders a zero-height iframe in streamlit-aggrid 1.2.1
    allow_unsafe_jscode=(variant == "A"),
    enable_enterprise_modules=False,
    custom_css=CSS_A if variant == "A" else css_for(S["changed"]),
    update_on=["cellValueChanged"],
    server_sync_strategy="server_wins",
    callback=on_grid_change,
    # B: custom_css is only injected on mount, so a new key per edit remounts the grid to repaint highlights.
    key=f"agg_B_{S['gen']}" if variant == "B" else "agg_A",
    theme="streamlit",
)
st.caption("Orange: input. Grey: actual. Blue: recalculated by the last edit. Bold grey: Total (locked).")
