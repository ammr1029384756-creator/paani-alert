"""Shared functional modules: Tanker Marketplace, Weather/Flood/ML Intelligence, AI Paani Assistant."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database.db import fetch_one
from services.ai_service import ask_paani_assistant, is_gemini_configured
from services.ml_service import DEMAND_MODEL_VERSION, MODEL_VERSION, forecast_water_demand, predict_flood_risk
from services.payment_service import PAYMENT_METHODS_SANDBOX, pay_booking_customer_share
from services.supply_service import get_areas
from services.tanker_service import (
    calculate_subsidy_for_booking,
    create_booking,
    get_available_tankers,
    get_bookings,
    update_booking_status,
)
from services.weather_service import fetch_karachi_weather
from ui.components import area_neighborhood_picker, show_demo_banner
from ui.theme import kpi_card, status_badge


def render_tanker_marketplace(user: dict[str, Any], linked_complaint_id: int | None = None) -> None:
    st.subheader("🚚 AI-Powered Water Tanker Marketplace")
    show_demo_banner()
    st.info(
        "💡 **Illustrative Subsidy Note:** Any subsidy amounts shown (e.g., Normal Rs. 5,000 − Subsidy Rs. 1,500 = Customer Rs. 3,500) "
        "are illustrative demonstration values and **not** official government-approved rates."
    )
    if linked_complaint_id:
        st.warning("You were directed here optionally after a water shortage report. You may **skip tanker booking** and continue using any other feature.")

    tab_browse, tab_my = st.tabs(["🛒 Browse & Book Tankers", "📦 My Bookings & History"])

    with tab_browse:
        c1, c2 = st.columns([2, 1])
        with c1:
            aid, hid, aname, hname = area_neighborhood_picker(
                "mkt_filter", include_all_option=True, default_area_id=user.get("area_id")
            )
        with c2:
            min_cap = st.selectbox("Minimum Capacity (Gallons)", [0, 1000, 2000, 3000], key="mkt_cap")

        tankers = get_available_tankers(area_id=aid, min_capacity=min_cap, only_available=True)
        if not tankers:
            st.warning("No available tankers match the selected area and capacity filters.")
        else:
            st.markdown(f"**{len(tankers)} available tanker(s)** matching your filter:")
            eff_area_id = aid or user.get("area_id") or 1
            for t in tankers:
                normal_p = float(t["normal_price_pkr"])
                sub_amt, _sub_id, sub_note = calculate_subsidy_for_booking(
                    user["role"], user["id"], eff_area_id, int(t["capacity_gallons"]), normal_p
                )
                cust_p = max(normal_p - sub_amt, 0.0)
                with st.container(border=True):
                    col_a, col_b, col_c = st.columns([2.2, 1.5, 1.3])
                    with col_a:
                        ver = "✅ Verified Provider" if t.get("is_verified") else "Pending Verification"
                        st.markdown(f"#### {t['tanker_label']} &nbsp; {status_badge('AVAILABLE')}", unsafe_allow_html=True)
                        st.caption(f"**{t['business_name']}** ({ver}) | Vehicle: `{t['vehicle_number']}` | Capacity: **{t['capacity_gallons']:,} gallons**")
                        st.caption(f"Contact: {t.get('business_phone') or 'N/A'} | Driver: {t.get('driver_name') or 'TBD'}")
                    with col_b:
                        st.markdown(f"Normal Price: **Rs. {normal_p:,.0f}**")
                        st.markdown(f"Illustrative Subsidy: **− Rs. {sub_amt:,.0f}**")
                        st.markdown(f"<span style='font-size:1.15rem;font-weight:800;color:#0b3c5d;'>Customer Price: Rs. {cust_p:,.0f}</span>", unsafe_allow_html=True)
                        st.caption(sub_note)
                    with col_c:
                        if st.button("Select & Book", key=f"sel_tnk_{t['id']}", type="primary", use_container_width=True):
                            st.session_state["booking_tanker_id"] = int(t["id"])

            chosen_id = st.session_state.get("booking_tanker_id")
            if chosen_id:
                chosen = next((x for x in tankers if int(x["id"]) == int(chosen_id)), None)
                if chosen:
                    st.divider()
                    st.markdown(f"### 📝 Confirm Booking — {chosen['tanker_label']} (`{chosen['vehicle_number']}`)")
                    b_aid, b_hid, _ban, _bhn = area_neighborhood_picker("bkg_loc", default_area_id=eff_area_id)
                    with st.form("tanker_booking_form"):
                        addr = st.text_input("Delivery Address / Street Landmark", placeholder="House/Flat #, Block/Sector")
                        pref_date = st.date_input("Preferred Delivery Date", value=date.today() + timedelta(days=1))
                        apply_sub = st.checkbox("Apply eligible illustrative government subsidy", value=True)
                        notes = st.text_area("Additional Instructions (optional)", height=70)
                        col_ok, col_skip = st.columns([2, 1])
                        with col_ok:
                            do_book = st.form_submit_button("Confirm Tanker Request", type="primary", use_container_width=True)
                        with col_skip:
                            do_cancel = st.form_submit_button("Cancel Selection", use_container_width=True)
                    if do_cancel:
                        st.session_state["booking_tanker_id"] = None
                        st.rerun()
                    if do_book:
                        if not addr.strip() or b_aid is None:
                            st.error("Please enter a valid delivery address and area.")
                        else:
                            ok, msg, _code = create_booking(
                                user=user,
                                tanker_id=int(chosen["id"]),
                                area_id=b_aid,
                                neighborhood_id=b_hid,
                                delivery_address=addr,
                                preferred_date=str(pref_date),
                                notes=notes,
                                complaint_id=linked_complaint_id,
                                apply_subsidy=apply_sub,
                            )
                            if ok:
                                st.success(msg)
                                st.session_state["booking_tanker_id"] = None
                            else:
                                st.error(msg)

    with tab_my:
        bookings = get_bookings(resident_user_id=user["id"])
        if not bookings:
            st.info("You have not placed any water tanker bookings yet.")
        else:
            for b in bookings:
                with st.container(border=True):
                    c1, c2 = st.columns([3, 1])
                    with c1:
                        st.markdown(f"**{b['booking_code']}** — {b['tanker_label']} &nbsp; {status_badge(b['status'])}", unsafe_allow_html=True)
                        st.caption(f"{b['area_name']} ({b.get('neighborhood_name') or 'General'}) | {b['delivery_address']} | Date: {b.get('preferred_date')}")
                        st.markdown(
                            f"Normal: Rs. {b['normal_price_pkr']:,.0f} | "
                            f"Gov Direct Subsidy: **Rs. {b['subsidy_applied_pkr']:,.0f}** ({b.get('gov_settlement_status') or 'N/A'}) | "
                            f"**Customer Payable: Rs. {b['customer_price_pkr']:,.0f}** ({b.get('customer_payment_status') or 'UNPAID'})"
                        )
                        if b.get("customer_payment_ref"):
                            st.caption(f"Payment Ref: `{b['customer_payment_ref']}` ({b.get('customer_payment_method') or ''})")
                        if b.get("provider_notes"):
                            st.caption(f"Provider note: {b['provider_notes']}")
                    with c2:
                        if b.get("customer_payment_status") != "PAID" and b["status"] not in {"CANCELLED", "REJECTED"}:
                            pm = st.selectbox("Pay via (Sandbox)", PAYMENT_METHODS_SANDBOX, key=f"pm_{b['id']}", label_visibility="collapsed")
                            if st.button("💳 Pay My Share", key=f"pay_bkg_{b['id']}", type="primary", use_container_width=True):
                                ok, msg = pay_booking_customer_share(user, int(b["id"]), pm)
                                if ok:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)
                        if b["status"] in {"REQUESTED", "ACCEPTED"}:
                            if st.button("Cancel Booking", key=f"cancel_bkg_{b['id']}", use_container_width=True):
                                ok, msg = update_booking_status(user, int(b["id"]), "CANCELLED", "Cancelled by customer")
                                if ok:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)


def render_weather_flood_ml(user: dict[str, Any]) -> None:
    st.subheader("🌧️ Live Weather, Flood Risk ML & Demand Analytics")
    tab_wx, tab_flood, tab_demand = st.tabs([
        "🌦️ Live Karachi Weather & Rain Forecast",
        "🌊 ML Flood Risk Estimator",
        "📈 Water Demand Prediction",
    ])

    with tab_wx:
        wx = fetch_karachi_weather()
        if wx["ok"]:
            cur = wx["current"]
            st.success(f"Connected to **{wx['source']}** (Karachi centroid coordinates)")
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                kpi_card("Temperature", f"{cur.get('temperature_2m', 'N/A')} °C")
            with c2:
                kpi_card("Humidity", f"{cur.get('relative_humidity_2m', 'N/A')} %")
            with c3:
                rain_val = cur.get("precipitation", 0) or 0
                kpi_card("Current Rain", f"{rain_val} mm", "alert" if rain_val >= 10 else "ok")
            with c4:
                kpi_card("Wind Speed", f"{cur.get('wind_speed_10m', 'N/A')} km/h")

            daily = wx.get("daily", {})
            if daily and daily.get("time"):
                df_wx = pd.DataFrame({
                    "Date": daily["time"],
                    "Max Temp (°C)": daily.get("temperature_2m_max", []),
                    "Min Temp (°C)": daily.get("temperature_2m_min", []),
                    "Rainfall Sum (mm)": daily.get("precipitation_sum", []),
                    "Rain Probability (%)": daily.get("precipitation_probability_max", []),
                })
                fig = px.bar(
                    df_wx, x="Date", y="Rainfall Sum (mm)",
                    color="Rain Probability (%)",
                    title="7-Day Karachi Rainfall Forecast (Live Open-Meteo)",
                    color_continuous_scale="Blues",
                )
                fig.update_layout(height=340)
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(df_wx, use_container_width=True, hide_index=True)
        else:
            st.warning(f"Live weather API currently unreachable ({wx['error']}). You can still run flood-risk simulations below.")
        st.caption("Always cross-check severe weather advisories with official PMD, PDMA Sindh, and NDMA alerts.")

    with tab_flood:
        st.caption(f"Model: `{MODEL_VERSION}` — baseline ML classifier trained on structured domain risk factors.")
        areas = get_areas(active_only=True)
        area_map = {a["name"]: a for a in areas}
        c1, c2 = st.columns([1.2, 1.3])
        with c1:
            sel_area = st.selectbox("Select Karachi Area", list(area_map.keys()), key="ml_flood_area")
            rain_24h = st.slider("Expected 24-Hour Rainfall (mm)", 0, 220, 45)
            drain_score = st.slider("Drainage / Nala Clearance Score (0=Blocked, 100=Clean)", 0, 100, 45)
            base_map = {"Low": 20, "Moderate": 45, "High": 72, "Critical": 88}
            default_elev = base_map.get(area_map[sel_area]["flood_baseline_risk"], 50)
            elev_risk = st.slider("Low-Lying Elevation Risk (0=High ground, 100=Depression)", 0, 100, default_elev)
            imperv = st.slider("Impervious Urban Surface (%)", 35, 95, 78)
            save_log = st.checkbox("Log prediction to database", value=False)
            run_pred = st.button("Estimate Flood Risk", type="primary")
        with c2:
            if run_pred or "last_flood_res" not in st.session_state:
                res = predict_flood_risk(
                    rainfall_mm_24h=rain_24h,
                    drainage_score=drain_score,
                    elevation_risk=elev_risk,
                    impervious_pct=imperv,
                    area_id=int(area_map[sel_area]["id"]),
                    save_log=save_log and run_pred,
                )
                st.session_state["last_flood_res"] = res
            res = st.session_state["last_flood_res"]
            tone = "alert" if res["risk_level"] in {"High", "Critical"} else ("warn" if res["risk_level"] == "Moderate" else "ok")
            kpi_card(f"Predicted Flood Risk ({sel_area})", res["risk_level"], tone)
            kpi_card("High / Critical Probability", f"{res['high_or_critical_probability'] * 100:.1f}%", tone)

            prob_df = pd.DataFrame(
                [{"Risk Category": k, "Probability": v} for k, v in res["class_probabilities"].items()]
            )
            fig_p = px.bar(prob_df, x="Risk Category", y="Probability", title="Model Probability Distribution", color="Risk Category",
                           color_discrete_map={"Low": "#2a9d8f", "Moderate": "#e9c46a", "High": "#f77f00", "Critical": "#d62828"})
            fig_p.update_layout(height=270, showlegend=False)
            st.plotly_chart(fig_p, use_container_width=True)

            imp_df = pd.DataFrame(
                [{"Factor": k, "Importance": v} for k, v in res["feature_importance"].items()]
            ).sort_values("Importance", ascending=True)
            fig_i = px.bar(imp_df, x="Importance", y="Factor", orientation="h", title="Feature Importance")
            fig_i.update_layout(height=220)
            st.plotly_chart(fig_i, use_container_width=True)

    with tab_demand:
        st.caption(f"Model: `{DEMAND_MODEL_VERSION}` — illustrative planning estimates for demand & tanker gap analysis.")
        areas = get_areas(active_only=True)
        area_map = {a["name"]: a for a in areas}
        c1, c2, c3 = st.columns(3)
        with c1:
            d_area = st.selectbox("Area", list(area_map.keys()), key="ml_dem_area")
            pop = int(area_map[d_area].get("population_estimate") or 400000)
        with c2:
            temp = st.slider("Expected Avg Max Temp (°C)", 20, 44, 34)
        with c3:
            days_gap = st.slider("Days Since Last Main Supply", 0, 10, 3)

        df_dem = forecast_water_demand(pop, temp, days_gap, horizon_days=7)
        fig_d = go.Figure()
        fig_d.add_trace(go.Scatter(x=df_dem["Day"], y=df_dem["Estimated Demand (MGD)"], mode="lines+markers", name="Demand (MGD)", line=dict(color="#0e6ba8", width=3)))
        fig_d.update_layout(title=f"7-Day Estimated Water Demand — {d_area} (Pop. est. {pop:,})", height=320, yaxis_title="MGD (Baseline Est.)")
        st.plotly_chart(fig_d, use_container_width=True)
        st.dataframe(df_dem, use_container_width=True, hide_index=True)


def render_ai_assistant(user: dict[str, Any]) -> None:
    st.subheader("🤖 AI Paani Assistant")
    if is_gemini_configured():
        st.success("Live **Google Gemini API** is active.")
    else:
        st.info("Running in **Local Guided Mode**. Add `GEMINI_API_KEY` to `.env` (or Cloud Run Secret Manager) to enable live Google Gemini responses.")

    # Build real DB context snapshot for assistant grounding
    sup_count = (fetch_one("SELECT COUNT(*) AS c FROM water_supplies") or {}).get("c", 0)
    disp_count = (fetch_one("SELECT COUNT(*) AS c FROM water_supplies WHERE status = 'DISPUTED'") or {}).get("c", 0)
    cmp_count = (fetch_one("SELECT COUNT(*) AS c FROM complaints WHERE status IN ('OPEN','UNDER REVIEW','IN PROGRESS')") or {}).get("c", 0)
    tnk_count = (fetch_one("SELECT COUNT(*) AS c FROM tankers WHERE is_available = :a", {"a": True}) or {}).get("c", 0)
    context_summary = (
        f"User role: {user.get('role')}. User area: {user.get('area_name') or 'Karachi'}. "
        f"Municipal authority: KW&SC (not WAPDA). "
        f"Total supply records: {sup_count} (Disputed: {disp_count}). "
        f"Active complaints: {cmp_count}. Available tankers: {tnk_count}."
    )

    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Assalam-o-Alaikum! I'm your **AI Paani Assistant**. Ask me about KW&SC water supply tracking, "
                    "resident verification, leak or flood reporting, monsoon safety, tanker subsidies, or irrigation."
                ),
            }
        ]

    # Quick prompts
    qcols = st.columns(4)
    quick = [
        "How does verification work?",
        "How do tanker subsidies work?",
        "Monsoon & flood safety tips",
        "Who manages Karachi water?",
    ]
    for col, qp in zip(qcols, quick):
        with col:
            if st.button(qp, key=f"qp_{qp}", use_container_width=True):
                st.session_state["chat_messages"].append({"role": "user", "content": qp})
                reply, mode = ask_paani_assistant(qp, context_summary, st.session_state["chat_messages"])
                st.session_state["chat_messages"].append({"role": "assistant", "content": f"{reply}\n\n*_{mode}_*"})
                st.rerun()

    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    user_input = st.chat_input("Ask PAANI ALERT anything about water supply, flooding, tankers, or irrigation...")
    if user_input:
        st.session_state["chat_messages"].append({"role": "user", "content": user_input})
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                reply, mode = ask_paani_assistant(user_input, context_summary, st.session_state["chat_messages"])
                full = f"{reply}\n\n*_{mode}_*"
                st.markdown(full)
        st.session_state["chat_messages"].append({"role": "assistant", "content": full})
