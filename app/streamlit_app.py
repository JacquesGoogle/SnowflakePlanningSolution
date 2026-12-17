import streamlit as st

import module_a
import module_b

st.set_page_config(page_title="Native Snowflake Planning", layout="wide")

nav = st.navigation({"Planning": [
    st.Page(module_a.page, title="Module A: Commercial report", url_path="module_a", default=True),
    st.Page(module_b.page, title="Module B: Top-down spreading", url_path="module_b"),
]})
nav.run()
