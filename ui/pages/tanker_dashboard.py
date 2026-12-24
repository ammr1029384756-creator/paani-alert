"""Water Tanker Owners Dashboard."""
from __future__ import annotations

from typing import Any

import streamlit as st

from services.payment_service import get_tanker_payout_summary
from services.supply_service import get_areas
from services.tanker_service import (
    add_tanker,
    get_bookings,
    get_provider_by_owner,
    get_provider_tankers,
    update_booking_status,
    update_tanker_availability_price,
    upsert_provider_profile,
)
from ui.components import show_demo_banner
from ui.theme import kpi_card, render_hero, status_badge


def render_tanker_dashboard(user: dict[str, Any]) -> None:
    render_hero(
        "Water Tanker Owner Dashboard",
        f"Provider Portal for {user['full_name']} — Manage Fleet, Availability, Pricing & Deliveries",
    )
    show_demo_banner()

    provider = get_provider_by_owner(int(user["id"]))
    if not provider:
        st.warning("Complete your tanker business registration to add vehicles and accept bookings.")
        with st.form("provider_reg_form"):
            bname = st.text_input("Business Name", value=user.get("organization") or "")
            phone = st.text_input("Business Phone", value=user.get("phone") or "")
            regno = st.text_input("Registration / License Number (optional)")
            if st.form_submit_button("Register Business", type="primary") and bname.strip():
                upsert_provider_profile(user, bname, phone, regno)
                st.success("Business registered!")
                st.rerun()
        return

    tankers = get_provider_tankers(int(provider["id"]))
    bookings = get_bookings(provider_id=int(provider["id"]))
    req_cnt = sum(1 for b in bookings if b["status"] == "REQUESTED")
    deliv_cnt = sum(1 for b in bookings if b["status"] == "DELIVERED")
    avail_cnt = sum(1 for t in tankers if t["is_available"])

    payout = get_tanker_payout_summary(int(provider["id"]))
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Fleet Vehicles", len(tankers))
    with k2:
        kpi_card("Available Now", avail_cnt, "ok")
    with k3:
        kpi_card("Pending Requests", req_cnt, "warn" if req_cnt else "ok")
    with k4:
        kpi_card("Completed Deliveries", deliv_cnt, "ok")

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        kpi_card("Resident Share Paid", f"Rs. {payout['resident_paid']:,.0f}", "ok")
    with p2:
        kpi_card("Resident Share Unpaid", f"Rs. {payout['resident_unpaid']:,.0f}", "warn" if payout["resident_unpaid"] else "ok")
    with p3:
        kpi_card("Gov Direct Paid to You", f"Rs. {payout['gov_paid_to_tanker']:,.0f}", "ok")
    with p4:
        kpi_card("Gov Direct Pending", f"Rs. {payout['gov_pending']:,.0f}", "alert" if payout["gov_pending"] else "ok")
    st.caption("💰 Direct Subsidy Model (Illustrative): Resident pays their share; government/KW&SC pays the subsidy share directly to your tanker business.")

    tabs = st.tabs(["📥 Booking Requests & History", "🚚 My Tanker Fleet", "➕ Add Tanker", "🏢 Business Profile"])

    with tabs[0]:
        st.markdown("### Incoming Booking Requests & Active Deliveries")
        if not bookings:
            st.info("No bookings assigned to your business yet.")
        else:
            for b in bookings:
                with st.container(border=True):
                    c1, c2 = st.columns([2.6, 1.4])
                    with c1:
                        st.markdown(f"**{b['booking_code']}** — {b['tanker_label']} &nbsp; {status_badge(b['status'])}", unsafe_allow_html=True)
                        st.caption(
                            f"Customer: **{b.get('customer_name') or 'Resident'}** ({b.get('customer_phone') or 'N/A'}) | "
                            f"Location: {b['area_name']} ({b.get('neighborhood_name') or 'General'}) — {b['delivery_address']}"
                        )
                        st.markdown(
                            f"Date: **{b.get('preferred_date')}** | Qty: **{b['requested_gallons']:,} gal** | "
                            f"Normal: Rs. {b['normal_price_pkr']:,.0f} | "
                            f"Customer Share: **Rs. {b['customer_price_pkr']:,.0f}** ({b.get('customer_payment_status') or 'UNPAID'}) | "
                            f"Gov Direct Subsidy: **Rs. {b['subsidy_applied_pkr']:,.0f}** ({b.get('gov_settlement_status') or 'N/A'})"
                        )
                        if b.get("gov_settlement_ref"):
                            st.caption(f"Gov Treasury Voucher Ref: `{b['gov_settlement_ref']}` (Settled: {b.get('gov_settled_at') or '—'})")
                    with c2:
                        pnote = st.text_input("Driver / Status Note", value=b.get("provider_notes") or "", key=f"pn_{b['id']}")
                        if b["status"] == "REQUESTED":
                            b1, b2 = st.columns(2)
                            with b1:
                                if st.button("Accept", key=f"acc_{b['id']}", type="primary", use_container_width=True):
                                    update_booking_status(user, int(b["id"]), "ACCEPTED", pnote or "Booking accepted.")
                                    st.rerun()
                            with b2:
                                if st.button("Reject", key=f"rej_{b['id']}", use_container_width=True):
                                    update_booking_status(user, int(b["id"]), "REJECTED", pnote or "Unable to fulfill.")
                                    st.rerun()
                        elif b["status"] == "ACCEPTED":
                            if st.button("Mark Dispatched", key=f"dsp_{b['id']}", type="primary", use_container_width=True):
                                update_booking_status(user, int(b["id"]), "DISPATCHED", pnote or "Tanker dispatched.")
                                st.rerun()
                        elif b["status"] == "DISPATCHED":
                            if st.button("Mark Delivered", key=f"dlv_{b['id']}", type="primary", use_container_width=True):
                                update_booking_status(user, int(b["id"]), "DELIVERED", pnote or "Water delivered.")
                                st.rerun()

    with tabs[1]:
        st.markdown("### 🚚 Manage Availability & Pricing")
        if not tankers:
            st.info("No tankers added yet. Use the **Add Tanker** tab.")
        else:
            for t in tankers:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([2.2, 1.2, 1.0])
                    with c1:
                        st.markdown(f"**{t['tanker_label']}** (`{t['vehicle_number']}`) — {t['capacity_gallons']:,} gal")
                        st.caption(f"Driver: {t.get('driver_name') or 'TBD'} ({t.get('driver_phone') or 'N/A'})")
                    with c2:
                        new_price = st.number_input("Normal Price (PKR)", min_value=500.0, value=float(t["normal_price_pkr"]), step=100.0, key=f"tp_{t['id']}")
                        avail = st.checkbox("Available for booking", value=bool(t["is_available"]), key=f"ta_{t['id']}")
                    with c3:
                        st.write("")
                        if st.button("Save Changes", key=f"ts_{t['id']}", use_container_width=True):
                            update_tanker_availability_price(user, int(t["id"]), avail, float(new_price))
                            st.success("Updated!")
                            st.rerun()

    with tabs[2]:
        st.markdown("### ➕ Register a New Tanker Vehicle")
        areas = get_areas(active_only=True)
        area_map = {a["name"]: int(a["id"]) for a in areas}
        with st.form("add_tanker_form"):
            c1, c2 = st.columns(2)
            with c1:
                veh = st.text_input("Vehicle Registration Number", placeholder="e.g. JT-4521")
                lbl = st.text_input("Tanker Label", placeholder="e.g. 2,000 Gallon Residential Sweet Water")
                cap = st.selectbox("Capacity (Gallons)", [1000, 1500, 2000, 3000, 5000])
            with c2:
                price = st.number_input("Normal Delivery Price (PKR)", min_value=500.0, value=5000.0, step=100.0)
                dname = st.text_input("Driver Name")
                dphone = st.text_input("Driver Phone")
            sel_areas = st.multiselect("Service Areas in Karachi", list(area_map.keys()), default=list(area_map.keys())[:4])
            notes = st.text_area("Notes (water source, hose length, etc.)", height=60)
            if st.form_submit_button("Add Tanker to Fleet", type="primary"):
                if not veh.strip() or not lbl.strip():
                    st.error("Vehicle number and tanker label are required.")
                else:
                    add_tanker(
                        user, int(provider["id"]), veh, lbl, int(cap), float(price),
                        [area_map[a] for a in sel_areas], dname, dphone, notes,
                    )
                    st.success("Tanker added to marketplace!")
                    st.rerun()

    with tabs[3]:
        st.markdown("### 🏢 Business Profile")
        st.markdown(f"Verification Status: {'✅ Verified by Super Admin' if provider['is_verified'] else '⏳ Pending Admin Verification'}")
        with st.form("upd_prov_form"):
            bname = st.text_input("Business Name", value=provider["business_name"])
            phone = st.text_input("Phone", value=provider.get("phone") or "")
            regno = st.text_input("Registration / License No.", value=provider.get("registration_no") or "")
            if st.form_submit_button("Update Profile", type="primary"):
                upsert_provider_profile(user, bname, phone, regno)
                st.success("Profile updated.")
                st.rerun()
