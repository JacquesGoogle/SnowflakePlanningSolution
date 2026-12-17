"""Exercise 2 report grid as a Streamlit Custom Component v2 (container runtime). See ADR-0010."""
from pathlib import Path
import streamlit as st

_D = Path(__file__).parent
_grid = st.components.v2.component("spread_grid", js=(_D / "spread_grid.js").read_text(),
                                   css=(_D / "spread_grid.css").read_text())


def spread_grid(data: dict, key: str, on_spread, on_undo):
    """Render the grid. The callbacks run before the rerun when the planner commits a spread or clicks undo."""
    return _grid(data=data, key=key, on_spread_change=on_spread, on_undo_change=on_undo)
