import streamlit as st

import frc_data as db
from frc_component import frc_grid

st.set_page_config(page_title="Native Snowflake Planning", layout="wide")

MONTHS = [
    {"key": "2026-10-01", "label": "Oct"},
    {"key": "2026-11-01", "label": "Nov"},
    {"key": "2026-12-01", "label": "Dec"},
]
VERSION, SCENARIO = "V2026_10", "S_BASE"
KEY = "frc_state"

if KEY not in st.session_state:
    r = db.load_slice(VERSION, SCENARIO)
    st.session_state[KEY] = {"cells": r["cells"], "ack_seq": 0, "error": None, "server_ms": None}

user = db.planner_identity()


def on_edit():
    ev = st.session_state.frc_grid.edit
    if not ev:
        return
    res, secs = db.call_edit(VERSION, SCENARIO, user, ev["month"], ev["line"], ev["value"])
    state = st.session_state[KEY]
    state["ack_seq"] = ev["seq"]
    state["server_ms"] = round(secs * 1000)
    if res.get("ok"):
        state["cells"], state["error"] = res["cells"], None
    else:
        state["error"] = res.get("error", "Edit refused")
        state["cells"] = db.load_slice(VERSION, SCENARIO)["cells"]


st.title("Planning")
st.caption(f"Exercise 1: commercial report (FRC) | Version {VERSION} | Scenario Baseline | Planner: {user}")
s = st.session_state[KEY]
frc_grid(
    {"months": MONTHS, "cells": s["cells"], "ack_seq": s["ack_seq"], "error": s["error"], "server_ms": s["server_ms"]},
    key="frc_grid",
    on_edit=on_edit,
)
