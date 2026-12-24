"""Reusable UI components & area/neighborhood selectors."""
from __future__ import annotations

from typing import Any

import streamlit as st

from config.settings import DEMO_DATA_DISCLAIMER
from services.supply_service import get_areas, get_neighborhoods


def show_demo_banner() -> None:
    st.markdown(
        f'<div class="paani-disclaimer">ℹ️ <strong>Transparency Notice:</strong> {DEMO_DATA_DISCLAIMER}</div>',
        unsafe_allow_html=True,
    )


def area_neighborhood_picker(
    key_prefix: str,
    include_all_option: bool = False,
    default_area_id: int | None = None,
) -> tuple[int | None, int | None, str, str]:
    areas = get_areas(active_only=True)
    if not areas:
        st.warning("No areas configured yet.")
        return None, None, "", ""

    area_map = {a["name"]: int(a["id"]) for a in areas}
    options = (["All Areas"] if include_all_option else []) + list(area_map.keys())
    idx = 0
    if default_area_id is not None:
        for i, name in enumerate(options):
            if area_map.get(name) == default_area_id:
                idx = i
                break

    col1, col2 = st.columns(2)
    with col1:
        selected_area_name = st.selectbox("Area", options, index=idx, key=f"{key_prefix}_area")
    if selected_area_name == "All Areas":
        with col2:
            st.selectbox("Neighborhood", ["All Neighborhoods"], disabled=True, key=f"{key_prefix}_hood_all")
        return None, None, "All Areas", "All Neighborhoods"

    aid = area_map[selected_area_name]
    hoods = get_neighborhoods(aid)
    hood_map = {h["name"]: int(h["id"]) for h in hoods}
    hood_opts = (["All Neighborhoods"] if include_all_option else []) + list(hood_map.keys())
    if not hood_opts:
        hood_opts = ["General Area"]

    with col2:
        selected_hood_name = st.selectbox("Neighborhood", hood_opts, key=f"{key_prefix}_hood")

    hid = hood_map.get(selected_hood_name)
    return aid, hid, selected_area_name, selected_hood_name


def verification_mini_bar(stats: dict[str, Any]) -> None:
    st.markdown(
        f"**YES:** `{stats.get('YES', 0)}` &nbsp;|&nbsp; "
        f"**NO:** `{stats.get('NO', 0)}` &nbsp;|&nbsp; "
        f"**PARTIAL:** `{stats.get('PARTIAL', 0)}` &nbsp;|&nbsp; "
        f"**NOT SURE:** `{stats.get('NOT SURE', 0)}` &nbsp;|&nbsp; "
        f"**PENDING:** `{stats.get('PENDING', 0)}`"
        + (" &nbsp; ⚠️ **CONFLICT DETECTED**" if stats.get("CONFLICT") else "")
    )
