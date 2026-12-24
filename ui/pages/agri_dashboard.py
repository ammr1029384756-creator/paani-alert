"""Agriculture & Rural Water Management Dashboard."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import streamlit as st

from config.settings import ROLE_ADMIN, ROLE_GOV
from services.agriculture_service import (
    add_agri_location,
    add_irrigation_schedule,
    get_agri_locations,
    get_irrigation_requests,
    get_irrigation_schedules,
    report_irrigation_shortage,
    submit_irrigation_request,
)
from services.ai_service import generate_irrigation_recommendation
from services.weather_service import fetch_karachi_weather
from ui.components import show_demo_banner
from ui.theme import kpi_card, render_hero, status_badge


def render_agri_dashboard(user: dict[str, Any]) -> None:
    render_hero(
        "Agriculture & Rural Water Management",
        "Track Village Irrigation Schedules, Report Canal Shortages & Access AI-Based Irrigation Recommendations",
    )
    show_demo_banner()

    is_manager = user["role"] in {ROLE_ADMIN, ROLE_GOV}
    owner_filter = None if is_manager else int(user["id"])

    locations = get_agri_locations(owner_user_id=owner_filter)
    schedules = get_irrigation_schedules(owner_user_id=owner_filter)
    requests_list = get_irrigation_requests(user_id=owner_filter)

    shortages = sum(1 for s in schedules if s["shortage_reported"])
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Registered Villages / Farms", len(locations))
    with k2:
        kpi_card("Irrigation Schedules", len(schedules))
    with k3:
        kpi_card("Reported Shortages", shortages, "alert" if shortages else "ok")
    with k4:
        kpi_card("Irrigation Requests", len(requests_list))

    tabs = st.tabs([
        "📅 Irrigation Schedules & Distribution",
        "🌾 Register Village / Farm",
        "🤖 AI Irrigation Request & Advisor",
    ])

    with tabs[0]:
        st.markdown("### 📅 Irrigation Schedule Monitor")
        if locations:
            with st.expander("➕ Add Irrigation Schedule Entry"):
                loc_map = {f"{l['village_name']} ({l['district']} — {l['primary_crop']})": int(l["id"]) for l in locations}
                with st.form("add_irr_sched"):
                    c1, c2 = st.columns(2)
                    with c1:
                        lk = st.selectbox("Location", list(loc_map.keys()))
                        sd = st.date_input("Scheduled Date", value=date.today() + timedelta(days=1))
                    with c2:
                        dur = st.number_input("Duration (hours)", min_value=1.0, max_value=48.0, value=6.0)
                        vol = st.number_input("Allocated Water (m³)", min_value=10.0, value=450.0, step=50.0)
                    notes = st.text_input("Channel / Turn Notes")
                    if st.form_submit_button("Save Schedule", type="primary"):
                        add_irrigation_schedule(user, loc_map[lk], str(sd), float(dur), float(vol), notes)
                        st.success("Irrigation schedule added.")
                        st.rerun()

        if not schedules:
            st.info("No irrigation schedules recorded yet.")
        else:
            for s in schedules:
                with st.container(border=True):
                    c1, c2 = st.columns([3, 1.3])
                    with c1:
                        st.markdown(f"**{s['village_name']}** ({s['district']}) — {s['primary_crop']} &nbsp; {status_badge(s['status'])}", unsafe_allow_html=True)
                        st.caption(
                            f"Source: {s.get('canal_or_source') or 'N/A'} | Date: **{s['scheduled_date']}** | "
                            f"Duration: {s['duration_hours']} hrs | Allocation: {s['water_allocated_m3']:.0f} m³"
                        )
                        if s.get("notes"):
                            st.caption(s["notes"])
                    with c2:
                        if not s["shortage_reported"]:
                            if st.button("Report Shortage", key=f"irr_sh_{s['id']}", use_container_width=True):
                                report_irrigation_shortage(user, int(s["id"]), "Insufficient water flow reported during turn.")
                                st.warning("Shortage flagged.")
                                st.rerun()

    with tabs[1]:
        st.markdown("### 🌾 Register Village / Agricultural Location")
        with st.form("add_agri_loc_form"):
            c1, c2 = st.columns(2)
            with c1:
                vname = st.text_input("Village / Chak Name", placeholder="e.g. Goth Ali Murad")
                district = st.text_input("District", value="Malir")
                prov = st.selectbox("Province", ["Sindh", "Punjab", "Balochistan", "Khyber Pakhtunkhwa", "Gilgit-Baltistan", "AJK"])
            with c2:
                source = st.text_input("Canal / Distributary / Source", placeholder="e.g. Kotri Barrage Distributary")
                acres = st.number_input("Area (Acres)", min_value=0.5, value=10.0, step=0.5)
                crop = st.text_input("Primary Crop", placeholder="e.g. Wheat, Rice, Cotton, Vegetables")
            if st.form_submit_button("Register Location", type="primary"):
                if not vname.strip() or not crop.strip():
                    st.error("Village name and primary crop are required.")
                else:
                    add_agri_location(user, vname, district, prov, source, float(acres), crop)
                    st.success("Agricultural location registered.")
                    st.rerun()

    with tabs[2]:
        st.markdown("### 🤖 Submit Irrigation Request & Get AI Water-Efficiency Guidance")
        if not locations:
            st.warning("Register at least one village/farm first.")
        else:
            wx = fetch_karachi_weather()
            rain_sum = 0.0
            if wx["ok"] and wx.get("daily", {}).get("precipitation_sum"):
                rain_sum = float(sum(x or 0 for x in wx["daily"]["precipitation_sum"][:3]))
                st.caption(f"Live 3-day regional rainfall forecast (Open-Meteo): **{rain_sum:.1f} mm**")

            loc_map = {f"{l['village_name']} ({l['primary_crop']}, {l['area_acres']} ac)": l for l in locations}
            with st.form("irr_req_form"):
                lk = st.selectbox("Select Farm / Village", list(loc_map.keys()))
                c1, c2 = st.columns(2)
                with c1:
                    rtype = st.selectbox("Request Type", ["Supplemental Irrigation", "Scheduled Turn Adjustment", "Emergency Drought Support", "Canal Seepage Repair"])
                    cstage = st.selectbox("Crop Stage", ["Germination", "Vegetative", "Flowering", "Grain Filling / Fruiting", "Maturity"])
                with c2:
                    urgency = st.selectbox("Urgency", ["Low", "Medium", "High", "Critical"], index=1)
                soil = st.text_area("Soil Moisture & Field Observation", placeholder="Describe soil dryness, water stress, or canal tail-end flow...")
                if st.form_submit_button("Submit Request & Generate AI Recommendation", type="primary"):
                    loc = loc_map[lk]
                    with st.spinner("Generating AI irrigation guidance..."):
                        rec = generate_irrigation_recommendation(
                            loc["primary_crop"], cstage, float(loc["area_acres"]), soil, rain_sum
                        )
                    submit_irrigation_request(user, int(loc["id"]), rtype, cstage, soil, urgency, rec)
                    st.success("Irrigation request submitted!")
                    st.info(f"**AI Irrigation Recommendation:**\n\n{rec}")

        st.divider()
        st.markdown("### Recent Irrigation Requests")
        for r in requests_list:
            with st.container(border=True):
                st.markdown(f"**{r['village_name']}** — {r['request_type']} ({r['primary_crop']}) &nbsp; {status_badge(r['status'])}", unsafe_allow_html=True)
                st.caption(f"Stage: {r.get('crop_stage')} | Urgency: {r['urgency']} | Submitted: {r['created_at']}")
                if r.get("ai_recommendation"):
                    st.markdown(r["ai_recommendation"])
