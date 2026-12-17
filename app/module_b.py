"""Planning > Module B: Exercise 2 top-down spreading (country x month, €k). ADR-0003, ADR-0012."""
import time
import streamlit as st

import frc_data
import spread_data as sd
from spread_component import spread_grid

VERSION, SCENARIO = "V2027_FY", "S_FY_BASE"
KEY = "spread_state"
DIMS = ["Channel", "Category", "Brand", "Top customers"]


def _state():
    return st.session_state[KEY]


def _label(country_id, month_key):
    name = _state()["names"][country_id]
    return f"{name} full year" if month_key == "FY" else \
        f"{name} · {next(m['label'] for m in sd.MONTHS if m['key'] == month_key)}"


def on_spread():
    ev = st.session_state.spread_grid.spread
    if not ev:
        return
    s = _state()
    f = {"country_id": ev["country"]}
    if ev["month"] != "FY":
        f["month_from"] = f["month_to"] = ev["month"]
    res, secs = sd.call_spread(VERSION, SCENARIO, frc_data.planner_identity(), f, ev["value"])
    s["ack_seq"] = ev["seq"]
    if res.get("ok"):
        s["report"], s["error"] = res["report"], None
        s["undo"].append(res["spread_id"])
        s["last"] = {"seq": ev["seq"], "kind": "spread", "label": _label(ev["country"], ev["month"]),
                     "call_ms": round(secs * 1000), **{k: res.get(k) for k in (
                         "spread_id", "tie_out", "target", "new_total", "server_ms", "cells_changed",
                         "cells_in_slice", "method_used")}}
    else:
        s["error"], s["last"] = res.get("error", "Spread refused"), None
        s["report"] = sd.load_report(VERSION, SCENARIO)


def on_undo():
    ev = st.session_state.spread_grid.undo
    if not ev:
        return
    s = _state()
    res, secs = sd.call_undo(ev["spread_id"], frc_data.planner_identity())
    s["ack_seq"] = ev["seq"]
    if res.get("ok"):
        s["report"], s["error"] = res["report"], None
        if s["undo"] and s["undo"][-1] == ev["spread_id"]:
            s["undo"].pop()
        s["last"] = {"seq": ev["seq"], "kind": "undo", "spread_id": ev["spread_id"], "call_ms": round(secs * 1000),
                     "server_ms": res.get("server_ms"), "cells_restored": res.get("cells_restored")}
    else:
        s["error"], s["last"] = res.get("error", "Undo refused"), None
        s["report"] = sd.load_report(VERSION, SCENARIO)


@st.fragment
def breakdown():
    """On-demand breakdown of one country-month or country full year, read from the views."""
    s = _state()
    st.subheader("Breakdown")
    c1, c2, c3, c4 = st.columns([2, 2, 4, 1], vertical_alignment="bottom")
    country = c1.selectbox("Country", list(s["names"]), format_func=s["names"].get, key="bd_country")
    month = c2.selectbox("Period", ["FY"] + [m["key"] for m in sd.MONTHS], key="bd_month",
                         format_func=lambda k: "Full year" if k == "FY" else
                         next(m["label"] for m in sd.MONTHS if m["key"] == k))
    dim = c3.radio("By", DIMS, horizontal=True, key="bd_dim")
    if c4.button("Load", key="bd_load", use_container_width=True):
        df, secs = sd.breakdown(VERSION, SCENARIO, country, month, dim)
        s["bd"] = {"df": df, "secs": secs, "title": f"{_label(country, month)} by {dim.lower()}",
                   "at": time.strftime("%H:%M:%S"), "seq": s["ack_seq"]}
    bd = s.get("bd")
    if bd:
        stale = " · a spread has run since: reload" if bd["seq"] != s["ack_seq"] else ""
        st.caption(f"{bd['title']} · loaded {bd['at']} in {bd['secs']:.2f} s{stale}")
        st.dataframe(bd["df"], hide_index=True, use_container_width=True)


def page():
    if KEY not in st.session_state:
        cs = sd.countries()
        st.session_state[KEY] = {"countries": cs, "names": {c["id"]: c["name"] for c in cs},
                                 "report": sd.load_report(VERSION, SCENARIO), "ack_seq": 0, "error": None,
                                 "last": None, "undo": []}
    s = _state()
    user = frc_data.planner_identity()
    st.title("Planning")
    st.caption(f"Module B · Exercise 2: top-down spreading over 3M leaf cells | Version {VERSION} | "
               f"Scenario Baseline | Planner: {user}")
    st.markdown("Type a country-month or a country **Full year** (€k). Snowflake spreads it to every customer × "
                "product × month leaf below, keeping the mix, and every total is re-summed from the leaves.")
    spread_grid({"months": sd.MONTHS, "countries": s["countries"], "report": s["report"], "ack_seq": s["ack_seq"],
                 "error": s["error"], "last": s["last"], "undo_id": s["undo"][-1] if s["undo"] else None},
                key="spread_grid", on_spread=on_spread, on_undo=on_undo)
    if st.button("Reload from Snowflake", help="Pick up spreads made by other planners"):
        s["report"], s["error"] = sd.load_report(VERSION, SCENARIO), None
        st.rerun()
    breakdown()
