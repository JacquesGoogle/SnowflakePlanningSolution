"""Exercise 1 grid as a Streamlit Custom Component v2 (container runtime). See ADR-0010."""
from pathlib import Path
import streamlit as st

_D = Path(__file__).parent
_JS = (_D / "frc_calc.js").read_text() + "\n" + (_D / "frc_grid.js").read_text()
_CSS = (_D / "frc_grid.css").read_text()

_grid = st.components.v2.component("frc_grid", js=_JS, css=_CSS)


def frc_grid(data: dict, key: str, on_edit):
    """Render the grid. `on_edit` runs before the rerun when the planner commits an edit."""
    return _grid(data=data, key=key, on_edit_change=on_edit)
