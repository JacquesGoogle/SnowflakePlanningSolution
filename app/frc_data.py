"""Snowflake access for Exercise 1."""
import json
import time
import streamlit as st

DB_SCHEMA = "PLANNING_DEMO.PLAN"


def session():
    return st.connection("snowflake").session()


def planner_identity() -> str:
    """Real planner, not the owner's-rights CURRENT_USER() (ADR-0007). Cached per browser session."""
    if "_planner" in st.session_state:
        return st.session_state["_planner"]
    u = st.user
    for k in ("user_name", "email", "name"):
        v = u.get(k) if hasattr(u, "get") else getattr(u, k, None)
        if v:
            st.session_state["_planner"] = str(v)
            return str(v)
    row = session().sql("SELECT CURRENT_USER()").collect()
    st.session_state["_planner"] = row[0][0]
    return row[0][0]


def call_edit(version: str, scenario: str, user: str, month, line, value):
    """One call: validate, audit, write, recalculate. Returns (result_dict, server_seconds)."""
    t = time.time()
    rows = session().sql(
        f"CALL {DB_SCHEMA}.SP_FRC_EDIT(?,?,?,?,?,?)",
        params=[version, scenario, user, month, line, value],
    ).collect()
    return json.loads(rows[0][0]), time.time() - t


def load_slice(version: str, scenario: str):
    res, _ = call_edit(version, scenario, "viewer", None, "GET", None)
    return res
