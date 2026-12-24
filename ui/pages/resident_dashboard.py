"""General Public / Residents Dashboard."""
from __future__ import annotations

from typing import Any

import streamlit as st

from config.settings import (
    COMPLAINT_TYPES,
    VERIFICATION_LABELS,
    VERIFICATION_OPTIONS,
)
from services.ai_service import analyze_issue_image
from services.auth import get_user_notifications
from services.complaint_service import get_complaints, save_uploaded_photo, submit_complaint
from services.supply_service import (
    get_supplies_with_stats,
    get_user_verified_supply_ids,
    submit_resident_verification,
)
from ui.components import area_neighborhood_picker, show_demo_banner, verification_mini_bar
from ui.pages.shared_modules import render_tanker_marketplace
from ui.theme import kpi_card, render_hero, status_badge


def render_resident_dashboard(user: dict[str, Any]) -> None:
    area_label = user.get("area_name") or "Karachi"
    render_hero(
        "Resident Water & Alerts Dashboard",
        f"Welcome, {user['full_name']} | Registered Area: {area_label} ({user.get('neighborhood_name') or 'General'})",
    )
    show_demo_banner()

    user_area_id = user.get("area_id")
    all_supplies = get_supplies_with_stats()
    area_supplies = [s for s in all_supplies if not user_area_id or int(s["area_id"]) == int(user_area_id)]
    verified_ids = get_user_verified_supply_ids(int(user["id"]))
    awaiting_my_vote = [
        s for s in area_supplies
        if s["status"] in {"PENDING VERIFICATION", "AUTHORITY REPORTED", "PARTIALLY CONFIRMED", "DISPUTED"}
        and int(s["id"]) not in verified_ids
    ]
    my_cmps = get_complaints(user_id=int(user["id"]))
    notifs = get_user_notifications(user, limit=15)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Area Supply Records", len(area_supplies))
    with k2:
        kpi_card("Awaiting Your Verification", len(awaiting_my_vote), "warn" if awaiting_my_vote else "ok")
    with k3:
        kpi_card("My Submitted Reports", len(my_cmps))
    with k4:
        kpi_card("Local Alerts", len(notifs))

    tabs = st.tabs([
        "✅ Verify Water Supply",
        "🗓️ Area Supply Schedule",
        "📸 Report Shortage / Leak / Flood",
        "📋 My Complaints",
        "🔔 Local Alerts",
        "🚚 Optional Tanker Request",
    ])

    # Tab 1: Resident verification
    with tabs[0]:
        st.markdown("### Did water arrive in your area?")
        st.caption(
            "Authority-reported deliveries are **never automatically verified**. "
            "Silence remains **PENDING**, and your independent response helps detect disputed supplies."
        )
        show_all = st.checkbox("Show all Karachi supply events awaiting verification (not just my area)", value=False)
        candidates = all_supplies if show_all else area_supplies
        votable = [
            s for s in candidates
            if s["status"] in {"PENDING VERIFICATION", "AUTHORITY REPORTED", "PARTIALLY CONFIRMED", "DISPUTED", "RESIDENT CONFIRMED"}
        ]
        if not votable:
            st.info("No reported water supply events available for verification right now.")
        else:
            for s in votable:
                already = int(s["id"]) in verified_ids
                with st.container(border=True):
                    st.markdown(
                        f"**{s['supply_code']}** — {s['area_name']} ({s.get('neighborhood_name') or 'All'}) &nbsp; {status_badge(s['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"Source: {s['source']} | Reported Actual Date: **{s.get('actual_date') or 'N/A'}** {s.get('actual_time') or ''} | "
                        f"Scheduled: {s['scheduled_date']}"
                    )
                    verification_mini_bar(s["stats"])
                    if already:
                        st.success("✓ You have already submitted your verification for this supply event (duplicate responses blocked).")
                    else:
                        with st.form(f"verify_form_{s['id']}"):
                            choice = st.radio(
                                "Did water arrive in your area?",
                                VERIFICATION_OPTIONS,
                                format_func=lambda x: VERIFICATION_LABELS[x],
                                horizontal=True,
                                key=f"vr_{s['id']}",
                            )
                            cmt = st.text_input("Optional observation (pressure, timing, block/street)", key=f"vc_{s['id']}")
                            if st.form_submit_button("Submit Verification", type="primary"):
                                ok, msg = submit_resident_verification(user, int(s["id"]), choice, cmt)
                                if ok:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)

    # Tab 2: Area supply schedule
    with tabs[1]:
        st.markdown("### 🗓️ Water Supply Schedules & Actual Records")
        aid_f, _hid_f, _an, _hn = area_neighborhood_picker("res_sched_flt", include_all_option=True, default_area_id=user_area_id)
        rows = get_supplies_with_stats(area_id=aid_f)
        if not rows:
            st.info("No supply records found for the selected area.")
        else:
            for s in rows:
                with st.container(border=True):
                    st.markdown(
                        f"**{s['supply_code']}** — {s['area_name']} / {s.get('neighborhood_name') or 'All'} &nbsp; {status_badge(s['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.caption(
                        f"**Scheduled:** {s['scheduled_date']} {s.get('scheduled_time') or ''} &nbsp;|&nbsp; "
                        f"**Actual Reported:** {s.get('actual_date') or 'Not yet supplied'} {s.get('actual_time') or ''} &nbsp;|&nbsp; "
                        f"Source: {s['source']}"
                    )
                    if s.get("notes"):
                        st.caption(s["notes"])

    # Tab 3: Report shortage / leakage / flooding with photo + Gemini Vision
    with tabs[2]:
        st.markdown("### 📸 Report Water Shortage, Leakage, Flooding or Blocked Drain")
        aid, hid, aname, _hname = area_neighborhood_picker("res_cmp", default_area_id=user_area_id)
        with st.form("resident_complaint_form"):
            c1, c2 = st.columns(2)
            with c1:
                ctype = st.selectbox("Issue Category", COMPLAINT_TYPES)
                title = st.text_input("Short Title", placeholder="e.g. Pipe burst near Block H park")
            with c2:
                severity = st.selectbox("Severity", ["Low", "Medium", "High", "Critical"], index=1)
                photo = st.file_uploader("Upload Photograph (optional, jpg/png/webp)", type=["jpg", "jpeg", "png", "webp"])
            desc = st.text_area("Detailed Description", placeholder="Describe duration, water wastage, flooding depth, or affected blocks...")
            run_ai = st.checkbox("Run AI Vision analysis on uploaded photograph (Gemini Vision / local fallback)", value=True)
            submit_c = st.form_submit_button("Submit Report", type="primary")

        if submit_c:
            if not title.strip() or not desc.strip() or aid is None:
                st.error("Please fill out area, title, and description.")
            else:
                photo_path, raw_bytes, err = save_uploaded_photo(photo)
                if err:
                    st.error(err)
                else:
                    ai_summary = None
                    if raw_bytes and run_ai:
                        with st.spinner("Analyzing photo..."):
                            ai_summary, ai_mode = analyze_issue_image(raw_bytes, ctype, desc)
                            ai_summary = f"[{ai_mode}] {ai_summary}"
                    cid, code, flagged = submit_complaint(
                        user=user, area_id=aid, neighborhood_id=hid,
                        complaint_type=ctype, severity=severity,
                        title=title, description=desc,
                        photo_path=photo_path, ai_vision_summary=ai_summary,
                    )
                    st.success(f"Report submitted! Tracking Code: **{code}**")
                    if flagged:
                        st.warning("This report was automatically flagged for manual review by the Super Administrator (duplicate or brief text heuristic).")
                    if ai_summary:
                        st.info(f"🤖 **AI Photo Assessment:** {ai_summary}")
                    if ctype == "Water Shortage":
                        st.session_state["last_shortage_complaint_id"] = cid
                        st.session_state["show_optional_tanker_prompt"] = True

        # Optional tanker prompt after shortage complaint
        if st.session_state.get("show_optional_tanker_prompt"):
            with st.container(border=True):
                st.markdown("#### 🚚 Optional: Need an Emergency Water Tanker?")
                st.write(
                    "Your shortage report has been filed with KW&SC monitoring. "
                    "If you would like, you can optionally browse available tankers & illustrative subsidized rates. "
                    "You can also **skip this option** and keep using PAANI ALERT normally."
                )
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("View Tanker Marketplace (Optional)", type="primary", use_container_width=True):
                        st.session_state["pending_nav_page"] = "Tanker Marketplace"
                        st.session_state["show_optional_tanker_prompt"] = False
                        st.rerun()
                with b2:
                    if st.button("Skip for Now", use_container_width=True):
                        st.session_state["show_optional_tanker_prompt"] = False
                        st.rerun()

    # Tab 4: My complaints
    with tabs[3]:
        st.markdown("### 📋 My Submitted Reports & Status Tracking")
        if not my_cmps:
            st.info("You have not submitted any complaints yet.")
        else:
            for c in my_cmps:
                with st.container(border=True):
                    st.markdown(f"**{c['ticket_code']}** — {c['title']} &nbsp; {status_badge(c['status'])}", unsafe_allow_html=True)
                    st.caption(f"{c['area_name']} ({c.get('neighborhood_name') or 'General'}) | {c['complaint_type']} | Severity: {c['severity']} | Filed: {c['created_at']}")
                    st.write(c["description"])
                    if c.get("ai_vision_summary"):
                        st.info(f"🤖 AI Vision Note: {c['ai_vision_summary']}")
                    if c.get("assigned_notes"):
                        st.caption(f"Authority update: {c['assigned_notes']}")

    # Tab 5: Local alerts
    with tabs[4]:
        st.markdown("### 🔔 Local Alerts & Notifications")
        if not notifs:
            st.info("No active alerts for your account/area right now.")
        else:
            for n in notifs:
                with st.container(border=True):
                    st.markdown(f"**{n['title']}** &nbsp; {status_badge(n['category'])}", unsafe_allow_html=True)
                    st.write(n["message"])
                    st.caption(f"Timestamp: {n['created_at']}")

    # Tab 6: Inline optional tanker marketplace
    with tabs[5]:
        render_tanker_marketplace(user, linked_complaint_id=st.session_state.get("last_shortage_complaint_id"))
