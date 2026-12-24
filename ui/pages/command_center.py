"""Main All-Access Command Center — Single Super Admin Account with EVERY Detail, Notification, Account, Tanker & Export."""
from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from config.settings import MUNICIPAL_AUTHORITY, ROLE_ADMIN, ROLE_AGRI, ROLE_GOV, ROLE_LABELS, ROLE_RESIDENT, ROLE_TANKER
from services.admin_service import (
    approve_pending_user,
    broadcast_notification,
    get_all_flood_risk_logs,
    get_all_notifications,
    get_all_providers,
    get_all_tankers_detailed,
    get_all_users_detailed,
    get_all_verification_votes,
    get_audit_logs,
    get_pending_approval_users,
    mark_all_notifications_read,
    mark_notification_read,
    reject_pending_user,
)
from services.agriculture_service import get_agri_locations, get_irrigation_requests, get_irrigation_schedules
from services.complaint_service import get_complaints
from services.drainage_service import get_drainage_tasks, get_monsoon_checklist
from services.payment_service import (
    get_all_payments,
    get_all_subscriptions,
    get_tanker_payout_summary,
    settle_gov_subsidy_to_tanker,
)
from services.supply_service import get_areas, get_investigation_tasks, get_supplies_with_stats
from services.tanker_service import get_bookings, get_subsidy_configs, update_booking_status, update_tanker_availability_price
from services.weather_service import fetch_karachi_weather
from ui.components import show_demo_banner
from ui.map_view import render_karachi_map
from ui.theme import kpi_card, render_hero, status_badge


def _go(page_name: str) -> None:
    st.session_state["pending_nav_page"] = page_name
    st.rerun()


def _csv_download(label: str, rows: list[dict[str, Any]], filename: str, key: str) -> None:
    if not rows:
        return
    df = pd.DataFrame(rows)
    st.download_button(
        label=f"⬇️ {label} (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
        key=key,
    )


def render_command_center(user: dict[str, Any]) -> None:
    render_hero(
        "PAANI ALERT — Master Admin Command Center (All Access)",
        f"Single Unified Account Monitoring ALL Notifications, ALL Accounts, ALL Tankers, {MUNICIPAL_AUTHORITY}, Complaints, Drainage, Flood ML & Rural Irrigation",
    )
    show_demo_banner()

    # Pull complete system-wide snapshot
    areas = get_areas(active_only=True)
    users_list = get_all_users_detailed()
    notifications = get_all_notifications(limit=300)
    supplies = get_supplies_with_stats()
    votes = get_all_verification_votes(300)
    investigations = get_investigation_tasks()
    complaints = get_complaints()
    tankers = get_all_tankers_detailed()
    bookings = get_bookings()
    providers = get_all_providers()
    subsidies = get_subsidy_configs(active_only=False)
    drainage = get_drainage_tasks()
    monsoon = get_monsoon_checklist()
    flood_logs = get_all_flood_risk_logs(200)
    agri_locs = get_agri_locations()
    irr_sched = get_irrigation_schedules()
    irr_reqs = get_irrigation_requests()
    audit_logs = get_audit_logs(200)
    all_payments = get_all_payments(300)
    all_subs = get_all_subscriptions()
    payout_sum = get_tanker_payout_summary(None)
    pending_approvals = get_pending_approval_users()

    # Prominent gate banner if someone requested Admin or KW&SC access
    if pending_approvals:
        st.error(f"🛡️ **{len(pending_approvals)} Pending Admin / KW&SC Approval Request(s)** — These users CANNOT sign in until you approve them!")
        for pa in pending_approvals:
            with st.container(border=True):
                c1, c2, c3 = st.columns([3.0, 0.9, 0.9])
                with c1:
                    st.markdown(f"**{pa['full_name']}** (`{pa['username']}` — {pa['email']}) requested **{ROLE_LABELS.get(pa['role'], pa['role'])}**")
                    st.caption(f"Area: {pa.get('area_name') or '—'} | Phone: {pa.get('phone') or '—'} | Org: {pa.get('organization') or '—'} | Requested: {pa['created_at']}")
                with c2:
                    if st.button("✅ Approve", key=f"cc_app_{pa['id']}", type="primary", use_container_width=True):
                        ok, msg = approve_pending_user(user, int(pa["id"]))
                        st.success(msg) if ok else st.error(msg)
                        st.rerun()
                with c3:
                    if st.button("❌ Reject", key=f"cc_rej_{pa['id']}", use_container_width=True):
                        ok, msg = reject_pending_user(user, int(pa["id"]))
                        st.warning(msg) if ok else st.error(msg)
                        st.rerun()

    unread_notif_cnt = sum(1 for n in notifications if not n["is_read"])
    disputed_cnt = sum(1 for s in supplies if s["status"] == "DISPUTED")
    open_cmp_cnt = sum(1 for c in complaints if c["status"] in {"OPEN", "UNDER REVIEW", "IN PROGRESS"})
    susp_cnt = sum(1 for c in complaints if c.get("suspicious_flag"))
    open_inv_cnt = sum(1 for i in investigations if i["status"] != "RESOLVED")
    active_bkg_cnt = sum(1 for b in bookings if b["status"] in {"REQUESTED", "ACCEPTED", "DISPATCHED"})
    avail_tnk_cnt = sum(1 for t in tankers if t["is_available"])
    urgent_drn_cnt = sum(1 for d in drainage if d["status"] == "NEEDS URGENT ATTENTION")
    irr_short_cnt = sum(1 for s in irr_sched if s["shortage_reported"])
    monsoon_pct = (sum(1 for m in monsoon if m["is_completed"]) / len(monsoon) * 100.0) if monsoon else 0.0

    # Quick-jump portal launcher strip
    st.markdown("### 🚪 Direct Access to Every Portal & Control Panel")
    q1, q2, q3, q4, q5 = st.columns(5)
    with q1:
        if st.button("🏛️ KW&SC Portal", use_container_width=True):
            _go("KW&SC Authority Dashboard")
    with q2:
        if st.button("👨‍👩‍👧 Resident Portal", use_container_width=True):
            _go("Resident Dashboard")
    with q3:
        if st.button("🚚 Tanker Owner Portal", use_container_width=True):
            _go("Tanker Owner Dashboard")
    with q4:
        if st.button("🌾 Agriculture Portal", use_container_width=True):
            _go("Agriculture & Rural")
    with q5:
        if st.button("⚙️ Admin Controls", use_container_width=True):
            _go("Admin Control Center")

    # Master KPIs
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        kpi_card("Unread Notifications", unread_notif_cnt, "alert" if unread_notif_cnt else "ok")
    with c2:
        kpi_card("Total Accounts", len(users_list))
    with c3:
        kpi_card("Tankers Avail / Total", f"{avail_tnk_cnt}/{len(tankers)}", "ok")
    with c4:
        kpi_card("Active Bookings", active_bkg_cnt, "warn" if active_bkg_cnt else "ok")
    with c5:
        kpi_card("Disputed Supplies", disputed_cnt, "alert" if disputed_cnt else "ok")
    with c6:
        kpi_card("Active Complaints", open_cmp_cnt, "warn" if open_cmp_cnt else "ok")

    d1, d2, d3, d4, d5, d6 = st.columns(6)
    with d1:
        kpi_card("Verification Votes", len(votes))
    with d2:
        kpi_card("Open Investigations", open_inv_cnt, "alert" if open_inv_cnt else "ok")
    with d3:
        kpi_card("Suspicious Flags", susp_cnt, "alert" if susp_cnt else "ok")
    with d4:
        kpi_card("Urgent Drain / Nala", urgent_drn_cnt, "alert" if urgent_drn_cnt else "ok")
    with d5:
        kpi_card("Monsoon Readiness", f"{monsoon_pct:.0f}%", "ok" if monsoon_pct >= 70 else "warn")
    with d6:
        kpi_card("Irrigation Shortages", irr_short_cnt, "alert" if irr_short_cnt else "ok")

    wx = fetch_karachi_weather()
    if wx["ok"]:
        cur = wx["current"]
        st.info(
            f"🌦️ **Karachi Live Weather ({wx['source']}):** "
            f"Temp `{cur.get('temperature_2m', 'N/A')} °C` | "
            f"Humidity `{cur.get('relative_humidity_2m', 'N/A')}%` | "
            f"Current Rain `{cur.get('precipitation', 0) or 0} mm` | "
            f"Wind `{cur.get('wind_speed_10m', 'N/A')} km/h`"
        )

    tabs = st.tabs([
        "🛰️ Live GIS Map",
        f"🔔 ALL Notifications ({unread_notif_cnt})",
        f"👥 ALL Accounts ({len(users_list)})",
        f"🚚 ALL Tankers & Bookings ({len(tankers)}/{len(bookings)})",
        f"💳 Payments, Paid Plans & Gov Payouts ({len(all_payments)})",
        "🚰 Supplies, Votes & Complaints",
        "🛠️ Drainage, Flood ML & Rural",
        "🏙️ Area Matrix & Analytics",
        "📜 Audit Logs & Exports",
    ])

    # Tab 1: Serious Satellite / GIS Map
    with tabs[0]:
        render_karachi_map(compact_header=True)

    # Tab 2: ALL Notifications across EVERY user, role & area + Broadcast sender
    with tabs[1]:
        st.markdown("### 🔔 Global Notification Vault (Every Alert in the System)")
        with st.expander("📢 Send Broadcast Alert / Notification (All Users, Specific Role, or Area)"):
            area_opts = {"All Karachi Areas": None}
            for a in areas:
                area_opts[a["name"]] = int(a["id"])
            role_opts = {
                "All Roles (Everyone)": None,
                ROLE_LABELS[ROLE_RESIDENT]: ROLE_RESIDENT,
                ROLE_LABELS[ROLE_GOV]: ROLE_GOV,
                ROLE_LABELS[ROLE_TANKER]: ROLE_TANKER,
                ROLE_LABELS[ROLE_AGRI]: ROLE_AGRI,
                ROLE_LABELS[ROLE_ADMIN]: ROLE_ADMIN,
            }
            with st.form("cc_broadcast_form"):
                b1, b2 = st.columns(2)
                with b1:
                    b_title = st.text_input("Notification Title", placeholder="e.g. Heavy Rain Advisory / Maintenance Notice")
                    b_cat = st.selectbox("Category", ["SYSTEM_ALERT", "MONSOON_ALERT", "SUPPLY_UPDATE", "DISPUTE", "SUBSIDY_UPDATE", "EMERGENCY"])
                with b2:
                    b_role = st.selectbox("Target Role", list(role_opts.keys()))
                    b_area = st.selectbox("Target Area", list(area_opts.keys()))
                b_msg = st.text_area("Message Body")
                if st.form_submit_button("Send Notification Now", type="primary"):
                    if not b_title.strip() or not b_msg.strip():
                        st.error("Title and message are required.")
                    else:
                        broadcast_notification(user, b_title, b_msg, b_cat, role_opts[b_role], area_opts[b_area])
                        st.success("Notification broadcasted to database and audit log!")
                        st.rerun()

        f1, f2, f3 = st.columns([1.3, 1.0, 1.2])
        with f1:
            cats = ["ALL"] + sorted({n["category"] for n in notifications if n.get("category")})
            cat_flt = st.selectbox("Filter by Category", cats, key="cc_notif_cat")
        with f2:
            unread_flt = st.checkbox("Unread Only", value=False, key="cc_notif_unread")
        with f3:
            if unread_notif_cnt and st.button("✅ Mark All Read", use_container_width=True):
                mark_all_notifications_read(user)
                st.rerun()

        shown_notifs = [
            n for n in notifications
            if (cat_flt == "ALL" or n["category"] == cat_flt)
            and (not unread_flt or not n["is_read"])
        ]
        _csv_download("Export All Notifications", shown_notifs, "paani_alert_notifications.csv", "dl_notifs")
        if not shown_notifs:
            st.info("No notifications match the current filter.")
        for n in shown_notifs[:80]:
            target_desc = (
                f"User: `{n['target_username']}`" if n.get("target_username")
                else (f"Role: `{n['target_role']}`" if n.get("target_role") else "Everyone")
            )
            area_desc = n.get("target_area_name") or "All Areas"
            with st.container(border=True):
                c_left, c_right = st.columns([3.5, 0.9])
                with c_left:
                    read_tag = "READ" if n["is_read"] else "UNREAD"
                    st.markdown(f"**{n['title']}** &nbsp; {status_badge(n['category'])} {status_badge(read_tag)}", unsafe_allow_html=True)
                    st.write(n["message"])
                    st.caption(f"Target: {target_desc} | Area: {area_desc} | Time: {n['created_at']}")
                with c_right:
                    lbl = "Mark Unread" if n["is_read"] else "Mark Read"
                    if st.button(lbl, key=f"cc_nr_{n['id']}", use_container_width=True):
                        mark_notification_read(user, int(n["id"]), not bool(n["is_read"]))
                        st.rerun()

    # Tab 3: ALL Accounts with full details & activity counts
    with tabs[2]:
        st.markdown("### 👥 ALL Accounts Directory (Full Details & Activity)")
        search_u = st.text_input("Search by username, name, email, phone, or area", key="cc_user_search")
        role_flt = st.selectbox("Filter Role", ["ALL", ROLE_ADMIN, ROLE_GOV, ROLE_RESIDENT, ROLE_TANKER, ROLE_AGRI], key="cc_user_role")
        filt_users = [
            u for u in users_list
            if (role_flt == "ALL" or u["role"] == role_flt)
            and (
                not search_u.strip()
                or search_u.lower() in f"{u['username']} {u['full_name']} {u['email']} {u.get('phone') or ''} {u.get('area_name') or ''}".lower()
            )
        ]
        df_u = pd.DataFrame([{
            "ID": u["id"],
            "Username": u["username"],
            "Full Name": u["full_name"],
            "Email": u["email"],
            "Phone": u.get("phone") or "—",
            "Role": ROLE_LABELS.get(u["role"], u["role"]),
            "Area": u.get("area_name") or "—",
            "Neighborhood": u.get("neighborhood_name") or "—",
            "Org / Business": u.get("organization") or "—",
            "Active": bool(u["is_active"]),
            "Approved": bool(u["is_approved"]),
            "Complaints": u["complaints_count"],
            "Votes": u["verifications_count"],
            "Bookings": u["bookings_count"],
            "Farms": u["agri_locations_count"],
            "Created": u["created_at"],
        } for u in filt_users])
        st.dataframe(df_u, use_container_width=True, hide_index=True, height=430)
        _csv_download("Export All Accounts", filt_users, "paani_alert_accounts.csv", "dl_users")
        st.caption("To create new accounts (any role), reset passwords, or change roles/status, click **Admin Controls** above.")

    # Tab 4: ALL Tankers, Providers, Bookings & Subsidies (with live control!)
    with tabs[3]:
        st.markdown("### 🚚 ALL Tanker Providers, Fleet Vehicles, Bookings & Subsidies")
        sub_t1, sub_t2, sub_t3, sub_t4 = st.tabs([
            f"Tanker Fleet ({len(tankers)})",
            f"All Bookings ({len(bookings)})",
            f"Providers ({len(providers)})",
            f"Subsidy Rules ({len(subsidies)})",
        ])
        with sub_t1:
            _csv_download("Export All Tankers", tankers, "paani_alert_tankers.csv", "dl_tankers")
            for t in tankers:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([2.6, 1.3, 0.9])
                    with c1:
                        ver = "✅ Verified" if t["provider_verified"] else "Pending"
                        st.markdown(f"**{t['tanker_label']}** (`{t['vehicle_number']}`) &nbsp; {status_badge('AVAILABLE' if t['is_available'] else 'UNAVAILABLE')}", unsafe_allow_html=True)
                        st.caption(
                            f"Provider: **{t['business_name']}** ({ver}) | Owner: `{t.get('owner_username') or '—'}` | "
                            f"Capacity: **{t['capacity_gallons']:,} gal** | Bookings: **{t['total_bookings']}**"
                        )
                        st.caption(f"Driver: {t.get('driver_name') or 'TBD'} ({t.get('driver_phone') or 'N/A'}) | Areas: {t['service_areas_label']}")
                    with c2:
                        np_val = st.number_input("Normal Price (PKR)", min_value=500.0, value=float(t["normal_price_pkr"]), step=100.0, key=f"cc_tp_{t['id']}")
                        av_val = st.checkbox("Available", value=bool(t["is_available"]), key=f"cc_ta_{t['id']}")
                    with c3:
                        st.write("")
                        if st.button("Update", key=f"cc_ts_{t['id']}", use_container_width=True):
                            update_tanker_availability_price(user, int(t["id"]), av_val, float(np_val))
                            st.success("Updated.")
                            st.rerun()
        with sub_t2:
            _csv_download("Export All Bookings", bookings, "paani_alert_bookings.csv", "dl_bookings")
            for b in bookings:
                with st.container(border=True):
                    c1, c2 = st.columns([2.8, 1.4])
                    with c1:
                        st.markdown(f"**{b['booking_code']}** — {b['tanker_label']} &nbsp; {status_badge(b['status'])}", unsafe_allow_html=True)
                        st.caption(
                            f"Customer: **{b.get('customer_name') or '—'}** ({b.get('customer_phone') or 'N/A'}) | "
                            f"Provider: {b['business_name']} | {b['area_name']} — {b['delivery_address']}"
                        )
                        st.markdown(
                            f"Qty: **{b['requested_gallons']:,} gal** | Normal: Rs. {b['normal_price_pkr']:,.0f} | "
                            f"Subsidy: Rs. {b['subsidy_applied_pkr']:,.0f} | **Customer Payable: Rs. {b['customer_price_pkr']:,.0f}**"
                        )
                    with c2:
                        opts_b = ["REQUESTED", "ACCEPTED", "DISPATCHED", "DELIVERED", "REJECTED", "CANCELLED"]
                        cur_i = opts_b.index(b["status"]) if b["status"] in opts_b else 0
                        nb = st.selectbox("Override Status", opts_b, index=cur_i, key=f"cc_bs_{b['id']}")
                        if st.button("Save Status", key=f"cc_bb_{b['id']}", use_container_width=True):
                            update_booking_status(user, int(b["id"]), nb, "Updated from Master Command Center")
                            st.rerun()
        with sub_t3:
            st.dataframe(pd.DataFrame(providers), use_container_width=True, hide_index=True)
        with sub_t4:
            st.dataframe(pd.DataFrame(subsidies), use_container_width=True, hide_index=True)

    # Tab 5: Payments, Paid Subscriptions & Gov Direct-to-Tanker Payouts
    with tabs[4]:
        st.markdown("### 💳 Master Financial Ledger — Resident Shares, Direct Gov Subsidy Payouts & Paid Plans")
        st.caption("All sandbox/demo payments are simulated. Government pays its subsidy share directly to tanker providers.")
        sub_rev = sum(float(p["amount_pkr"]) for p in all_payments if p["payment_category"] == "SUBSCRIPTION")
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            kpi_card("Paid Plan Revenue", f"Rs. {sub_rev:,.0f}", "ok")
        with m2:
            kpi_card("Resident Tanker Paid", f"Rs. {payout_sum['resident_paid']:,.0f}", "ok")
        with m3:
            kpi_card("Gov Paid to Tankers", f"Rs. {payout_sum['gov_paid_to_tanker']:,.0f}", "ok")
        with m4:
            kpi_card("Gov Subsidy Pending", f"Rs. {payout_sum['gov_pending']:,.0f}", "alert" if payout_sum["gov_pending"] else "ok")

        st.markdown("#### 🏦 Direct-to-Tanker Government Subsidy Settlement Queue")
        sub_bkgs = [b for b in bookings if float(b["subsidy_applied_pkr"]) > 0]
        if not sub_bkgs:
            st.info("No subsidized bookings awaiting direct government payment.")
        else:
            for b in sub_bkgs:
                with st.container(border=True):
                    c1, c2 = st.columns([2.6, 1.5])
                    with c1:
                        st.markdown(
                            f"**{b['booking_code']}** → **{b['business_name']}** &nbsp; {status_badge(b.get('gov_settlement_status') or 'PENDING GOV PAYMENT')}",
                            unsafe_allow_html=True,
                        )
                        st.caption(
                            f"Normal Rs. {b['normal_price_pkr']:,.0f} | Resident Rs. {b['customer_price_pkr']:,.0f} ({b.get('customer_payment_status') or 'UNPAID'}) | "
                            f"**Gov Direct Share: Rs. {b['subsidy_applied_pkr']:,.0f}**"
                        )
                    with c2:
                        vref = st.text_input("Voucher Ref", value=b.get("gov_settlement_ref") or "", key=f"cc_gv_ref_{b['id']}")
                        b1, b2 = st.columns(2)
                        with b1:
                            if st.button("Approve", key=f"cc_gv_app_{b['id']}", use_container_width=True):
                                settle_gov_subsidy_to_tanker(user, int(b["id"]), "APPROVED", vref)
                                st.rerun()
                        with b2:
                            if st.button("Mark Paid", key=f"cc_gv_pd_{b['id']}", type="primary", use_container_width=True):
                                settle_gov_subsidy_to_tanker(user, int(b["id"]), "PAID TO TANKER", vref)
                                st.rerun()

        st.markdown("#### 💎 Active Paid Subscriptions")
        if all_subs:
            st.dataframe(pd.DataFrame(all_subs), use_container_width=True, hide_index=True)
        else:
            st.caption("No paid plan upgrades yet.")

        st.markdown("#### 🧾 All Transactions (Subscriptions, Customer Shares & Gov Payouts)")
        if all_payments:
            st.dataframe(pd.DataFrame(all_payments), use_container_width=True, hide_index=True)
            _csv_download("Export All Payments", all_payments, "paani_alert_payments.csv", "dl_payments")
        else:
            st.caption("No payment transactions recorded yet.")

    # Tab 6: ALL Water Supplies, Individual Resident Votes, Investigations & Complaints
    with tabs[5]:
        st.markdown("### 🚰 ALL Water Supplies, Resident Votes, Investigations & Complaints")
        st_sub1, st_sub2, st_sub3, st_sub4 = st.tabs([
            f"Supplies ({len(supplies)})",
            f"Individual Votes ({len(votes)})",
            f"Investigations ({len(investigations)})",
            f"Complaints ({len(complaints)})",
        ])
        with st_sub1:
            sup_flat = [{
                "Code": s["supply_code"], "Area": s["area_name"], "Neighborhood": s.get("neighborhood_name") or "All",
                "Source": s["source"], "Scheduled": s["scheduled_date"], "Actual": s.get("actual_date") or "—",
                "Status": s["status"], "YES": s["stats"]["YES"], "NO": s["stats"]["NO"],
                "PARTIAL": s["stats"]["PARTIAL"], "PENDING": s["stats"]["PENDING"],
            } for s in supplies]
            st.dataframe(pd.DataFrame(sup_flat), use_container_width=True, hide_index=True)
            _csv_download("Export Supplies", sup_flat, "paani_alert_supplies.csv", "dl_supplies")
        with st_sub2:
            if votes:
                st.dataframe(pd.DataFrame(votes), use_container_width=True, hide_index=True)
                _csv_download("Export Votes", votes, "paani_alert_verification_votes.csv", "dl_votes")
            else:
                st.info("No resident verification votes recorded yet.")
        with st_sub3:
            if investigations:
                st.dataframe(pd.DataFrame(investigations), use_container_width=True, hide_index=True)
            else:
                st.success("No disputed investigation tasks.")
        with st_sub4:
            if complaints:
                st.dataframe(
                    pd.DataFrame([{
                        "Ticket": c["ticket_code"], "Area": c["area_name"], "Type": c["complaint_type"],
                        "Severity": c["severity"], "Title": c["title"], "Status": c["status"],
                        "Suspicious": bool(c.get("suspicious_flag")), "Reporter": c.get("reporter_name") or "—",
                        "Photo": "Yes" if c.get("photo_path") else "No", "Created": c["created_at"],
                    } for c in complaints]),
                    use_container_width=True, hide_index=True,
                )
                _csv_download("Export Complaints", complaints, "paani_alert_complaints.csv", "dl_complaints")

    # Tab 7: Drainage, Monsoon, Flood ML Logs & Rural Irrigation
    with tabs[6]:
        st.markdown("### 🛠️ Drainage, Monsoon Readiness, Flood ML Logs & Agriculture")
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"#### Drainage / Nala Tasks ({len(drainage)})")
            if drainage:
                st.dataframe(pd.DataFrame(drainage)[["nala_or_drain_name", "area_name", "task_type", "status", "priority", "monsoon_ready"]], use_container_width=True, hide_index=True)
            st.markdown(f"#### Flood Risk ML Logs ({len(flood_logs)})")
            if flood_logs:
                st.dataframe(pd.DataFrame(flood_logs)[["area_name", "rainfall_mm_24h", "drainage_score", "predicted_risk_level", "risk_probability", "created_at"]], use_container_width=True, hide_index=True)
            else:
                st.caption("No saved ML flood risk logs yet (save one from the Weather, Flood ML & Demand page).")
        with col2:
            st.markdown(f"#### Agriculture Locations ({len(agri_locs)})")
            if agri_locs:
                st.dataframe(pd.DataFrame(agri_locs)[["village_name", "district", "province", "primary_crop", "area_acres", "canal_or_source"]], use_container_width=True, hide_index=True)
            st.markdown(f"#### Irrigation Schedules ({len(irr_sched)}) & Requests ({len(irr_reqs)})")
            if irr_sched:
                st.dataframe(pd.DataFrame(irr_sched)[["village_name", "scheduled_date", "duration_hours", "water_allocated_m3", "status", "shortage_reported"]], use_container_width=True, hide_index=True)

    # Tab 8: Area Matrix & Cross-Portal Analytics
    with tabs[7]:
        st.markdown("### 🏙️ Karachi Area-by-Area Operational Matrix")
        matrix_rows = []
        for a in areas:
            aid = int(a["id"])
            a_sups = [s for s in supplies if int(s["area_id"]) == aid]
            a_cmps = [c for c in complaints if int(c["area_id"]) == aid]
            a_drns = [d for d in drainage if int(d["area_id"]) == aid]
            a_tnks = [t for t in tankers if t["is_available"] and (not t.get("service_area_ids") or str(aid) in t["service_area_ids"].split(","))]
            a_bkgs = [b for b in bookings if int(b["area_id"]) == aid]
            matrix_rows.append({
                "Area": a["name"], "District": a["district"], "Flood Risk": a["flood_baseline_risk"],
                "Supplies": len(a_sups), "Disputed": sum(1 for s in a_sups if s["status"] == "DISPUTED"),
                "Confirmed": sum(1 for s in a_sups if s["status"] == "RESIDENT CONFIRMED"),
                "Complaints": len(a_cmps), "Leaks": sum(1 for c in a_cmps if c["complaint_type"] == "Pipe Leakage"),
                "Drain Tasks": len(a_drns), "Tankers Avail.": len(a_tnks), "Bookings": len(a_bkgs),
            })
        st.dataframe(pd.DataFrame(matrix_rows), use_container_width=True, hide_index=True, height=400)
        _csv_download("Export Area Matrix", matrix_rows, "paani_alert_area_matrix.csv", "dl_matrix")

        g1, g2 = st.columns(2)
        with g1:
            if supplies:
                vc = pd.Series([s["status"] for s in supplies]).value_counts().reset_index()
                vc.columns = ["Status", "Count"]
                st.plotly_chart(px.pie(vc, names="Status", values="Count", title="Supply Status Breakdown", hole=0.45), use_container_width=True)
        with g2:
            if complaints:
                df_c = pd.DataFrame([{"Type": c["complaint_type"], "Severity": c["severity"]} for c in complaints])
                st.plotly_chart(px.histogram(df_c, x="Type", color="Severity", title="Complaints by Category & Severity", barmode="stack"), use_container_width=True)

    # Tab 9: Audit Logs & Complete Export Center
    with tabs[8]:
        st.markdown("### 📜 System Audit Trail (Latest 200 Actions)")
        if audit_logs:
            st.dataframe(pd.DataFrame(audit_logs), use_container_width=True, hide_index=True)
            _csv_download("Export Audit Logs", audit_logs, "paani_alert_audit_logs.csv", "dl_audit")
        else:
            st.info("No audit logs yet.")
