"""Interactive Karachi GIS Water Management Map — Realistic Satellite / Street / Topo / Control-Room Dark modes."""
from __future__ import annotations

import folium
from folium.plugins import Fullscreen, MeasureControl, MiniMap, MousePosition
import streamlit as st
from streamlit_folium import st_folium

from config.settings import (
    COMPLAINT_TYPES,
    COORDS_DISCLAIMER,
    FLOOD_RISK_LEVELS,
    KARACHI_LAT,
    KARACHI_LON,
    SUPPLY_STATUSES,
)
from services.complaint_service import get_complaints
from services.drainage_service import get_drainage_tasks
from services.supply_service import get_areas, get_supplies_with_stats
from services.tanker_service import get_available_tankers


# High-resolution, real-world GIS basemaps — NO API key required.
BASEMAP_OPTIONS = {
    "Satellite Hybrid (Real Aerial + Labels)": "satellite_hybrid",
    "Street GIS (Detailed Roads & Areas)": "osm",
    "Topographic GIS (Terrain & Hydrology)": "esri_topo",
    "Control Room Dark (Night Ops)": "dark",
}

LEGEND_ITEMS = [
    ("#15803d", "Green", "Resident-confirmed supply"),
    ("#ca8a04", "Yellow", "Awaiting verification / partial"),
    ("#dc2626", "Red", "Disputed / failed supply"),
    ("#1d4ed8", "Blue", "Scheduled supply"),
    ("#ea580c", "Orange", "Water shortage complaint"),
    ("#7e22ce", "Purple", "Available tanker service"),
    ("#7f1d1d", "Dark Red", "Flood-risk zone (scaled radius)"),
    ("#0891b2", "Cyan", "Pipe leakage report"),
    ("#475569", "Slate", "Drainage / nala maintenance"),
]


def _tactical_pin(bg_hex: str, symbol: str, pulse: bool = False) -> folium.DivIcon:
    """Crisp, serious GIS tactical marker pin (no cartoonish bubbles)."""
    ring = (
        f'<span style="position:absolute;top:-5px;left:-5px;width:36px;height:36px;'
        f'border-radius:50%;border:2px solid {bg_hex};opacity:0.75;'
        f'box-shadow:0 0 12px {bg_hex};"></span>'
        if pulse
        else ""
    )
    html = f"""
    <div style="position:relative;width:26px;height:26px;">
        {ring}
        <div style="
            position:relative;
            width:26px;height:26px;
            border-radius:50% 50% 50% 0;
            background:{bg_hex};
            transform:rotate(-45deg);
            border:2px solid #ffffff;
            box-shadow:0 2px 6px rgba(0,0,0,0.55);
            display:flex;align-items:center;justify-content:center;
        ">
            <span style="
                transform:rotate(45deg);
                color:#ffffff;
                font-size:11px;
                font-weight:800;
                line-height:1;
                font-family:Arial,sans-serif;
            ">{symbol}</span>
        </div>
    </div>
    """
    return folium.DivIcon(html=html, icon_size=(26, 26), icon_anchor=(13, 26), popup_anchor=(0, -24))


def _offset(lat: float, lon: float, idx: int) -> tuple[float, float]:
    """Subtle clean separation so overlapping category pins at an area centroid stay clickable."""
    offsets = [
        (0.0, 0.0), (0.0045, 0.0045), (-0.0045, 0.0045), (0.0045, -0.0045),
        (-0.0045, -0.0045), (0.0068, 0.0), (-0.0068, 0.0), (0.0, 0.0068), (0.0, -0.0068),
    ]
    dy, dx = offsets[idx % len(offsets)]
    return lat + dy, lon + dx


def _add_basemap_layers(m: folium.Map, selected_style: str) -> None:
    """Attach switchable professional GIS layers (Esri Satellite + Labels, OSM, Esri Topo, Dark)."""
    # 1. Esri World Imagery (Real high-res satellite photos)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
        name="Satellite Imagery (Esri)",
        overlay=False,
        control=True,
        show=(selected_style == "satellite_hybrid"),
    ).add_to(m)

    # Labels & boundaries overlay for Satellite Hybrid
    if selected_style == "satellite_hybrid":
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
            attr="Labels © Esri",
            name="City & Place Labels",
            overlay=True,
            control=True,
            show=True,
        ).add_to(m)
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
            attr="Roads © Esri",
            name="Roads Overlay",
            overlay=True,
            control=True,
            show=True,
        ).add_to(m)

    # 2. OpenStreetMap detailed street GIS
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="Street GIS (OpenStreetMap)",
        overlay=False,
        control=True,
        show=(selected_style == "osm"),
    ).add_to(m)

    # 3. Esri World Topographic
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles © Esri — Topographic Map",
        name="Topographic GIS (Esri)",
        overlay=False,
        control=True,
        show=(selected_style == "esri_topo"),
    ).add_to(m)

    # 4. Control Room Dark Mode
    folium.TileLayer(
        tiles="CartoDB dark_matter",
        name="Control Room Dark",
        overlay=False,
        control=True,
        show=(selected_style == "dark"),
    ).add_to(m)


def render_karachi_map(compact_header: bool = False) -> None:
    if not compact_header:
        st.subheader("🛰️ Karachi Live GIS Water Intelligence Map")
    st.caption(f"{COORDS_DISCLAIMER} — Basemap: Real public Esri Satellite / OpenStreetMap / Topo tiles (no API key required).")

    areas = get_areas(active_only=True)
    area_by_id = {int(a["id"]): a for a in areas}

    # Basemap style selector + filters
    with st.expander("🧭 Map Layer & Filter Controls", expanded=True):
        top_c1, top_c2, top_c3 = st.columns([1.6, 1.1, 1.1])
        with top_c1:
            basemap_label = st.selectbox(
                "Map Style (Real GIS Basemap)",
                list(BASEMAP_OPTIONS.keys()),
                index=0,
                key="gis_basemap_style",
            )
        with top_c2:
            area_filter = st.selectbox("Focus Area", ["All Areas"] + [a["name"] for a in areas], key="map_area")
        with top_c3:
            status_filter = st.selectbox("Water Supply Status", ["ALL"] + SUPPLY_STATUSES, key="map_sup_status")

        f1, f2, f3, f4, f5 = st.columns(5)
        with f1:
            ctype_filter = st.selectbox("Complaint Filter", ["ALL"] + COMPLAINT_TYPES, key="map_ctype")
        with f2:
            flood_filter = st.selectbox("Flood Risk", ["ALL"] + FLOOD_RISK_LEVELS, key="map_flood")
        with f3:
            show_supplies = st.checkbox("Supply Pins", value=True, key="map_show_sup")
            show_tankers = st.checkbox("Tanker Fleet", value=True, key="map_show_tnk")
        with f4:
            show_complaints = st.checkbox("Complaints/Leaks", value=True, key="map_show_cmp")
            show_drainage = st.checkbox("Drainage/Nalas", value=True, key="map_show_drn")
        with f5:
            show_flood_zones = st.checkbox("Flood Risk Zones", value=True, key="map_show_flood")
            show_labels = st.checkbox("Area Labels", value=True, key="map_show_lbl")

    selected_style = BASEMAP_OPTIONS[basemap_label]
    selected_aid = next((int(a["id"]) for a in areas if a["name"] == area_filter), None)

    supplies = get_supplies_with_stats(area_id=selected_aid, status=status_filter)
    complaints = get_complaints(area_id=selected_aid, complaint_type=ctype_filter)
    tankers = get_available_tankers(area_id=selected_aid, only_available=True)
    drainage = get_drainage_tasks(area_id=selected_aid)

    sup_by_area: dict[int, list] = {}
    for s in supplies:
        sup_by_area.setdefault(int(s["area_id"]), []).append(s)
    cmp_by_area: dict[int, list] = {}
    for c in complaints:
        cmp_by_area.setdefault(int(c["area_id"]), []).append(c)
    drn_by_area: dict[int, list] = {}
    for d in drainage:
        drn_by_area.setdefault(int(d["area_id"]), []).append(d)

    def build_area_popup(aid: int, heading: str, accent: str, detail_html: str) -> str:
        a = area_by_id.get(aid, {})
        area_sups = sup_by_area.get(aid, [])
        area_cmps = cmp_by_area.get(aid, [])
        area_drns = drn_by_area.get(aid, [])
        area_tankers = [t for t in tankers if not t.get("service_area_ids") or str(aid) in t["service_area_ids"].split(",")]
        shortages = sum(1 for c in area_cmps if c["complaint_type"] == "Water Shortage")
        last_upd = area_sups[0]["updated_at"] if area_sups else (area_cmps[0]["updated_at"] if area_cmps else "N/A")
        return f"""
        <div style="font-family:'Segoe UI',Arial,sans-serif;font-size:12px;min-width:260px;color:#0f172a;">
            <div style="background:{accent};color:#fff;padding:6px 9px;border-radius:4px 4px 0 0;margin:-1px -1px 6px -1px;">
                <div style="font-size:13px;font-weight:700;">{a.get('name', 'Karachi')}</div>
                <div style="font-size:11px;opacity:0.95;">{heading}</div>
            </div>
            <div style="padding:0 4px 4px 4px;line-height:1.45;">
                {detail_html}
                <hr style="margin:6px 0;border:none;border-top:1px solid #cbd5e1;">
                <table style="width:100%;font-size:11.5px;border-collapse:collapse;">
                    <tr><td><b>District</b></td><td style="text-align:right;">{a.get('district', 'Karachi')}</td></tr>
                    <tr><td><b>Active Complaints</b></td><td style="text-align:right;">{len(area_cmps)} (Shortages: {shortages})</td></tr>
                    <tr><td><b>Tankers Available</b></td><td style="text-align:right;">{len(area_tankers)}</td></tr>
                    <tr><td><b>Flood Baseline</b></td><td style="text-align:right;"><b>{a.get('flood_baseline_risk', 'Moderate')}</b></td></tr>
                    <tr><td><b>Drainage Tasks</b></td><td style="text-align:right;">{len(area_drns)}</td></tr>
                </table>
                <div style="font-size:10px;color:#64748b;margin-top:5px;">
                    Coords: {a.get('latitude', 0):.4f}, {a.get('longitude', 0):.4f} (centroid) | Updated: {last_upd}
                </div>
            </div>
        </div>
        """

    center = [KARACHI_LAT + 0.03, KARACHI_LON + 0.04]
    zoom = 11
    if selected_aid and selected_aid in area_by_id:
        center = [float(area_by_id[selected_aid]["latitude"]), float(area_by_id[selected_aid]["longitude"])]
        zoom = 13

    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True)
    _add_basemap_layers(m, selected_style)

    # Professional GIS plugins
    Fullscreen(position="topleft", title="Full Screen GIS View", title_cancel="Exit Full Screen").add_to(m)
    MeasureControl(position="topleft", primary_length_unit="kilometers", primary_area_unit="sqkilometers").add_to(m)
    MousePosition(
        position="bottomleft",
        separator=" | Lon: ",
        prefix="Lat: ",
        num_digits=4,
    ).add_to(m)
    MiniMap(toggle_display=True, position="bottomright", tile_layer="OpenStreetMap", zoom_level_offset=-4).add_to(m)

    # FeatureGroups for clean LayerControl toggles
    fg_flood = folium.FeatureGroup(name="Flood-Risk Hazard Zones", show=show_flood_zones)
    fg_supply = folium.FeatureGroup(name="Water Supply Status", show=show_supplies)
    fg_complaints = folium.FeatureGroup(name="Complaints & Pipe Leaks", show=show_complaints)
    fg_tankers = folium.FeatureGroup(name="Available Tanker Services", show=show_tankers)
    fg_drainage = folium.FeatureGroup(name="Drainage / Nala Maintenance", show=show_drainage)
    fg_labels = folium.FeatureGroup(name="Area Name Labels", show=show_labels)

    # 1. Real-scale flood risk hazard zones (radius in meters!)
    for a in areas:
        aid = int(a["id"])
        if selected_aid and aid != selected_aid:
            continue
        risk = a.get("flood_baseline_risk", "Moderate")
        if flood_filter != "ALL" and risk != flood_filter:
            continue
        if risk in {"High", "Critical"}:
            radius_m = 1600 if risk == "Critical" else 1100
            col = "#991b1b" if risk == "Critical" else "#b91c1c"
            detail = (
                f"<div><b>Baseline Flood Zone:</b> {risk}</div>"
                f"<div>Illustrative hazard radius: ~{radius_m/1000:.1f} km around area centroid.</div>"
            )
            folium.Circle(
                location=[float(a["latitude"]), float(a["longitude"])],
                radius=radius_m,
                color=col,
                weight=2,
                dash_array="6 4",
                fill=True,
                fill_color=col,
                fill_opacity=0.22 if risk == "Critical" else 0.14,
                tooltip=f"{a['name']} — {risk} Flood-Risk Zone",
                popup=folium.Popup(build_area_popup(aid, f"Flood Hazard Zone: {risk}", col, detail), max_width=320),
            ).add_to(fg_flood)

    # 2. Tactical water supply markers
    for s in supplies:
        aid = int(s["area_id"])
        st_val = s["status"]
        if st_val == "RESIDENT CONFIRMED":
            color, sym, pulse = "#15803d", "✓", False
        elif st_val == "DISPUTED":
            color, sym, pulse = "#dc2626", "!", True
        elif st_val in {"PENDING VERIFICATION", "AUTHORITY REPORTED", "PARTIALLY CONFIRMED"}:
            color, sym, pulse = "#ca8a04", "?", False
        else:
            color, sym, pulse = "#1d4ed8", "S", False
        lat, lon = _offset(float(s["latitude"]), float(s["longitude"]), 0)
        stats = s["stats"]
        detail = (
            f"<div><b>Supply ID:</b> {s['supply_code']} ({s.get('neighborhood_name') or 'All'})</div>"
            f"<div><b>Scheduled:</b> {s['scheduled_date']} {s.get('scheduled_time') or ''}</div>"
            f"<div><b>Actual:</b> {s.get('actual_date') or 'Not yet'} {s.get('actual_time') or ''}</div>"
            f"<div><b>Verification:</b> YES={stats['YES']}, NO={stats['NO']}, PARTIAL={stats['PARTIAL']}, PENDING={stats['PENDING']}</div>"
        )
        folium.Marker(
            location=[lat, lon],
            icon=_tactical_pin(color, sym, pulse=pulse),
            tooltip=f"{s['area_name']} — {st_val} ({s['supply_code']})",
            popup=folium.Popup(build_area_popup(aid, f"Supply: {st_val}", color, detail), max_width=330),
        ).add_to(fg_supply)

    # 3. Complaints & leakage tactical markers
    for c in complaints:
        aid = int(c["area_id"])
        ctype = c["complaint_type"]
        if ctype == "Flooding / Waterlogging":
            color, sym, off_idx = "#7f1d1d", "F", 1
        elif ctype == "Pipe Leakage":
            color, sym, off_idx = "#0891b2", "L", 2
        elif ctype == "Blocked Drain / Nala":
            color, sym, off_idx = "#475569", "D", 3
        else:
            color, sym, off_idx = "#ea580c", "W", 4
        lat, lon = _offset(float(c["latitude"]), float(c["longitude"]), off_idx)
        detail = (
            f"<div><b>Ticket:</b> {c['ticket_code']}</div>"
            f"<div><b>Category:</b> {ctype} ({c['severity']})</div>"
            f"<div><b>Status:</b> {c['status']}</div>"
            f"<div><b>Issue:</b> {c['title']}</div>"
        )
        folium.Marker(
            location=[lat, lon],
            icon=_tactical_pin(color, sym),
            tooltip=f"{c['area_name']} — {ctype} ({c['severity']})",
            popup=folium.Popup(build_area_popup(aid, ctype, color, detail), max_width=330),
        ).add_to(fg_complaints)

    # 4. Tanker availability pins
    for a in areas:
        aid = int(a["id"])
        if selected_aid and aid != selected_aid:
            continue
        avail_here = [t for t in tankers if not t.get("service_area_ids") or str(aid) in t["service_area_ids"].split(",")]
        if not avail_here:
            continue
        lat, lon = _offset(float(a["latitude"]), float(a["longitude"]), 5)
        min_price = min(float(t["normal_price_pkr"]) for t in avail_here)
        detail = (
            f"<div><b>Available Tankers:</b> {len(avail_here)}</div>"
            f"<div><b>From:</b> Rs. {min_price:,.0f} (illustrative demo rate)</div>"
        )
        folium.Marker(
            location=[lat, lon],
            icon=_tactical_pin("#7e22ce", "T"),
            tooltip=f"{a['name']} — {len(avail_here)} tanker(s) available",
            popup=folium.Popup(build_area_popup(aid, "Tanker Service Available", "#7e22ce", detail), max_width=320),
        ).add_to(fg_tankers)

    # 5. Drainage / Nala maintenance pins
    for d in drainage:
        aid = int(d["area_id"])
        lat, lon = _offset(float(d["latitude"]), float(d["longitude"]), 7)
        detail = (
            f"<div><b>Drain / Nala:</b> {d['nala_or_drain_name']}</div>"
            f"<div><b>Task:</b> {d['task_type']}</div>"
            f"<div><b>Status:</b> {d['status']} | Monsoon Ready: {'Yes' if d['monsoon_ready'] else 'No'}</div>"
        )
        folium.Marker(
            location=[lat, lon],
            icon=_tactical_pin("#475569", "N", pulse=(d["status"] == "NEEDS URGENT ATTENTION")),
            tooltip=f"{d['area_name']} — {d['nala_or_drain_name']} ({d['status']})",
            popup=folium.Popup(build_area_popup(aid, f"Drainage: {d['status']}", "#475569", detail), max_width=330),
        ).add_to(fg_drainage)

    # 6. Clean crisp GIS area labels directly on the satellite map
    text_shadow = "0 1px 3px #000, 0 0 6px #000" if selected_style in {"satellite_hybrid", "dark"} else "0 1px 2px #fff, 0 0 4px #fff"
    text_color = "#f8fafc" if selected_style in {"satellite_hybrid", "dark"} else "#0f172a"
    for a in areas:
        if selected_aid and int(a["id"]) != selected_aid:
            continue
        folium.Marker(
            location=[float(a["latitude"]) - 0.0028, float(a["longitude"])],
            icon=folium.DivIcon(
                html=(
                    f'<div style="font-family:Segoe UI,Arial,sans-serif;font-size:10.5px;font-weight:700;'
                    f'color:{text_color};text-shadow:{text_shadow};white-space:nowrap;pointer-events:none;">'
                    f'{a["name"]}</div>'
                ),
                icon_size=(120, 16),
                icon_anchor=(60, 8),
            ),
        ).add_to(fg_labels)

    for fg in [fg_flood, fg_supply, fg_complaints, fg_tankers, fg_drainage, fg_labels]:
        fg.add_to(m)

    folium.LayerControl(position="topright", collapsed=True).add_to(m)

    st_folium(m, width=None, height=620, returned_objects=[])

    # Clean tactical legend strip
    st.markdown("**GIS Tactical Map Legend:** *(Pin letter: `✓` Confirmed, `!` Disputed, `?` Pending, `S` Scheduled, `W` Shortage, `L` Leakage, `F` Flood, `T` Tanker, `N` Nala/Drain)*")
    cols = st.columns(3)
    for i, (hex_c, _cname, text) in enumerate(LEGEND_ITEMS):
        with cols[i % 3]:
            st.markdown(
                f'<span style="display:inline-block;width:12px;height:12px;border-radius:3px;'
                f'background:{hex_c};border:1px solid #fff;box-shadow:0 0 2px rgba(0,0,0,0.4);margin-right:6px;"></span>'
                f'<span style="font-size:0.84rem;">{text}</span>',
                unsafe_allow_html=True,
            )
