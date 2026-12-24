"""Super Administrator Dashboard — Users, Locations, Subsidies, Suspicious Reports, Settings & Audit Logs."""
from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from config.settings import ROLE_ADMIN, ROLE_AGRI, ROLE_GOV, ROLE_LABELS, ROLE_RESIDENT, ROLE_TANKER
from services.admin_service import (
    add_area,
    add_neighborhood,
    admin_create_user,
    admin_reset_password,
    approve_pending_user,
    get_all_providers,
    get_all_users,
    get_audit_logs,
    get_pending_approval_users,
    get_system_settings,
    reject_pending_user,
    toggle_area_active,
    update_provider_status,
    update_system_setting,
    update_user_role_status,
)
from services.complaint_service import get_complaints, update_complaint_status
from services.supply_service import get_areas
from services.tanker_service import create_subsidy_config, get_subsidy_configs, toggle_subsidy
from ui.components import show_demo_banner
from ui.theme import kpi_card, render_hero, status_badge


def render_admin_dashboard(user: dict[str, Any]) -> None:
    render_hero(
        "Super Administrator Control Center",
        "Manage Users & Roles, Karachi Locations, Tanker Providers, Subsidy Policies, Suspicious Reports & Audit Logs",
    )
    show_demo_banner()
    if st.button("🌐 Open Main Command Center (ALL Notifications, Accounts, Tankers, Votes & Live GIS Map)", type="primary"):
        st.session_state["pending_nav_page"] = "Main Command Center (All Access)"
        st.rerun()

    users_list = get_all_users()
    areas = get_areas(active_only=False)
    suspicious = get_complaints(suspicious_only=True)
    providers = get_all_providers()
    subsidies = get_subsidy_configs()

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Registered Users", len(users_list))
    with k2:
        kpi_card("Configured Locations", len(areas))
    with k3:
        kpi_card("Tanker Providers", len(providers))
    with k4:
        kpi_card("Active Subsidies", sum(1 for s in subsidies if s["is_active"]), "ok")
    with k5:
        kpi_card("Suspicious Reports", len(suspicious), "alert" if suspicious else "ok")

    tabs = st.tabs([
        "💰 Subsidy Configuration",
        "👥 Users & Roles",
        "📍 Locations & Areas",
        "🚨 Suspicious Reports",
        "🚚 Tanker Providers",
        "⚙️ System Settings",
        "📜 Audit Logs",
    ])

    # Tab 1: Complete Subsidy Configuration Engine
    with tabs[0]:
        st.markdown("### 💰 Government Subsidy Policy Configuration")
        st.caption(
            "Configure transparent tanker subsidy rules by area, tanker capacity, fixed/percentage discount, "
            "maximum PKR cap, monthly user quota, eligible roles, and effective dates. "
            "Values shown in demo mode are **illustrative only**, not actual approved government tariffs."
        )
        with st.expander("➕ Create New Subsidy Rule", expanded=True):
            area_opts = {"All Karachi Areas": None}
            for a in areas:
                area_opts[a["name"]] = int(a["id"])
            with st.form("create_subsidy_form"):
                c1, c2 = st.columns(2)
                with c1:
                    sname = st.text_input("Subsidy Program Name", placeholder="e.g. Summer Relief Residential Subsidy (Demo)")
                    s_area = st.selectbox("Target Area", list(area_opts.keys()))
                    s_type = st.selectbox("Subsidy Calculation Type", ["FIXED", "PERCENT"])
                    s_val = st.number_input("Subsidy Value (PKR if FIXED, % if PERCENT)", min_value=0.0, value=1500.0, step=100.0)
                    s_max = st.number_input("Maximum Subsidy Cap (PKR)", min_value=0.0, value=1500.0, step=100.0)
                with c2:
                    min_c = st.number_input("Min Tanker Capacity (gal)", min_value=100, value=1000, step=500)
                    max_c = st.number_input("Max Tanker Capacity (gal)", min_value=500, value=3000, step=500)
                    quota = st.number_input("Monthly Quota per User (bookings)", min_value=1, value=2, step=1)
                    roles = st.multiselect("Eligible Roles", [ROLE_RESIDENT, ROLE_AGRI], default=[ROLE_RESIDENT])
                    ef_from = st.date_input("Effective From", value=date.today())
                    ef_to = st.text_input("Effective To (YYYY-MM-DD, optional)", value="")
                notes = st.text_area("Transparency Notes / Policy Reference", value="Illustrative rate configuration for demonstration.")
                if st.form_submit_button("Create Subsidy Rule", type="primary"):
                    if not sname.strip():
                        st.error("Program name is required.")
                    else:
                        create_subsidy_config(
                            user=user, name=sname, area_id=area_opts[s_area],
                            min_cap=int(min_c), max_cap=int(max_c),
                            subsidy_type=s_type, subsidy_value=float(s_val),
                            max_subsidy_pkr=float(s_max), monthly_quota=int(quota),
                            eligible_roles=",".join(roles), notes=notes,
                            effective_from=str(ef_from), effective_to=ef_to.strip() or None,
                        )
                        st.success("Subsidy rule created!")
                        st.rerun()

        st.markdown("#### Existing Subsidy Rules")
        for s in subsidies:
            with st.container(border=True):
                c1, c2 = st.columns([3.2, 1.0])
                with c1:
                    st.markdown(f"**{s['name']}** &nbsp; {status_badge('ACTIVE' if s['is_active'] else 'INACTIVE')}", unsafe_allow_html=True)
                    val_disp = f"Rs. {s['subsidy_value']:,.0f}" if s["subsidy_type"] == "FIXED" else f"{s['subsidy_value']:.1f}%"
                    st.caption(
                        f"Area: {s.get('area_name') or 'All Karachi'} | Capacity: {s['min_capacity_gallons']:,}–{s['max_capacity_gallons']:,} gal | "
                        f"Discount: **{val_disp}** (cap Rs. {s['max_subsidy_pkr']:,.0f}) | Quota: {s['monthly_quota_per_user']}/mo | Roles: `{s['eligible_roles']}`"
                    )
                    if s.get("notes"):
                        st.caption(s["notes"])
                with c2:
                    lbl = "Deactivate" if s["is_active"] else "Activate"
                    if st.button(lbl, key=f"sub_tog_{s['id']}", use_container_width=True):
                        toggle_subsidy(user, int(s["id"]), not bool(s["is_active"]))
                        st.rerun()

    # Tab 2: Users & Roles (with Pending Admin Approvals + Create User for ANY Role + Password Reset)
    with tabs[1]:
        pending_reqs = get_pending_approval_users()
        if pending_reqs:
            st.error(f"🛡️ **{len(pending_reqs)} Pending Admin / KW&SC Approval Request(s)**")
            for pa in pending_reqs:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3.0, 0.9, 0.9])
                    with c1:
                        st.markdown(f"**{pa['full_name']}** (`{pa['username']}` — {pa['email']}) → **{ROLE_LABELS.get(pa['role'], pa['role'])}**")
                        st.caption(f"Phone: {pa.get('phone') or '—'} | Org: {pa.get('organization') or '—'} | Requested: {pa['created_at']}")
                    with c2:
                        if st.button("✅ Approve", key=f"ad_app_{pa['id']}", type="primary", use_container_width=True):
                            ok, msg = approve_pending_user(user, int(pa["id"]))
                            st.success(msg) if ok else st.error(msg)
                            st.rerun()
                    with c3:
                        if st.button("❌ Reject", key=f"ad_rej_{pa['id']}", use_container_width=True):
                            ok, msg = reject_pending_user(user, int(pa["id"]))
                            st.warning(msg) if ok else st.error(msg)
                            st.rerun()
            st.divider()

        st.markdown("### 👥 Manage Users & Role-Based Access")
        all_roles = [ROLE_RESIDENT, ROLE_GOV, ROLE_TANKER, ROLE_AGRI, ROLE_ADMIN]

        with st.expander("➕ Create New Account (Any Role including KW&SC & Super Admin)"):
            area_map_u = {"None / All Areas": None}
            for a in areas:
                area_map_u[a["name"]] = int(a["id"])
            with st.form("admin_create_user_form"):
                c1, c2 = st.columns(2)
                with c1:
                    nu_name = st.text_input("Full Name", key="anu_fn")
                    nu_user = st.text_input("Username", key="anu_un")
                    nu_email = st.text_input("Email", key="anu_em")
                    nu_pwd = st.text_input("Initial Password (min 8 chars)", type="password", key="anu_pw")
                with c2:
                    nu_role = st.selectbox("Role", all_roles, format_func=lambda r: ROLE_LABELS[r], key="anu_rl")
                    nu_area = st.selectbox("Assigned Area", list(area_map_u.keys()), key="anu_ar")
                    nu_phone = st.text_input("Phone (optional)", key="anu_ph")
                    nu_org = st.text_input("Organization / Business (optional)", key="anu_og")
                if st.form_submit_button("Create Account", type="primary"):
                    ok, msg = admin_create_user(
                        user, nu_user, nu_email, nu_name, nu_pwd, nu_role,
                        area_id=area_map_u[nu_area], phone=nu_phone, organization=nu_org,
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        for u in users_list:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([2.2, 1.4, 1.0, 0.9])
                with c1:
                    st.markdown(f"**{u['full_name']}** (`{u['username']}`) — {u['email']}")
                    st.caption(f"Area: {u.get('area_name') or 'N/A'} | Phone: {u.get('phone') or 'N/A'} | Org: {u.get('organization') or 'N/A'}")
                with c2:
                    nr = st.selectbox("Role", all_roles, index=all_roles.index(u["role"]), format_func=lambda r: ROLE_LABELS[r], key=f"ur_{u['id']}")
                with c3:
                    act = st.checkbox("Active", value=bool(u["is_active"]), key=f"ua_{u['id']}")
                    app = st.checkbox("Approved", value=bool(u["is_approved"]), key=f"up_{u['id']}")
                with c4:
                    st.write("")
                    if st.button("Save", key=f"us_{u['id']}", use_container_width=True):
                        update_user_role_status(user, int(u["id"]), nr, act, app)
                        st.success("Saved.")
                        st.rerun()
                with st.expander(f"🔑 Reset Password for `{u['username']}`"):
                    rp = st.text_input("New Password (8+ chars)", type="password", key=f"rp_{u['id']}")
                    if st.button("Update Password", key=f"rpbtn_{u['id']}"):
                        ok, msg = admin_reset_password(user, int(u["id"]), rp)
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)

    # Tab 3: Locations & Areas
    with tabs[2]:
        st.markdown("### 📍 Manage Karachi & Expansion Locations")
        with st.expander("➕ Add New Area / City"):
            with st.form("add_area_form"):
                c1, c2 = st.columns(2)
                with c1:
                    city = st.text_input("City", value="Karachi")
                    aname = st.text_input("Area / Town Name")
                    dist = st.text_input("District")
                    pop = st.number_input("Population Estimate", min_value=1000, value=150000, step=10000)
                with c2:
                    lat = st.number_input("Approximate Latitude", value=24.8607, format="%.4f")
                    lon = st.number_input("Approximate Longitude", value=67.0011, format="%.4f")
                    frisk = st.selectbox("Baseline Flood Risk", ["Low", "Moderate", "High", "Critical"], index=1)
                    rural = st.checkbox("Rural / Agricultural area", value=False)
                if st.form_submit_button("Add Location", type="primary") and aname.strip():
                    add_area(user, city, aname, dist or city, float(lat), float(lon), int(pop), frisk, rural)
                    st.success(f"Added {aname}!")
                    st.rerun()

        with st.expander("➕ Add Neighborhood to Existing Area"):
            area_map = {f"{a['name']} ({a['city']})": int(a["id"]) for a in areas}
            with st.form("add_hood_form"):
                sel_a = st.selectbox("Parent Area", list(area_map.keys()))
                hname = st.text_input("Neighborhood / Block / Sector Name")
                if st.form_submit_button("Add Neighborhood") and hname.strip():
                    add_neighborhood(user, area_map[sel_a], hname)
                    st.success("Neighborhood added.")
                    st.rerun()

        df_areas = pd.DataFrame([
            {
                "City": a["city"], "Area": a["name"], "District": a["district"],
                "Lat": a["latitude"], "Lon": a["longitude"],
                "Flood Risk": a["flood_baseline_risk"], "Active": bool(a["is_active"]),
            }
            for a in areas
        ])
        st.dataframe(df_areas, use_container_width=True, hide_index=True)

        sel_tog = st.selectbox("Toggle Area Active Status", [f"{a['id']}: {a['name']} ({'Active' if a['is_active'] else 'Inactive'})" for a in areas])
        if st.button("Toggle Selected Area Status"):
            aid_t = int(sel_tog.split(":")[0])
            cur = next(a for a in areas if int(a["id"]) == aid_t)
            toggle_area_active(user, aid_t, not bool(cur["is_active"]))
            st.rerun()

    # Tab 4: Suspicious reports
    with tabs[3]:
        st.markdown("### 🚨 Suspicious & Flagged Reports Review Queue")
        if not suspicious:
            st.success("No suspicious reports currently flagged.")
        else:
            for c in suspicious:
                with st.container(border=True):
                    st.markdown(f"**{c['ticket_code']}** — {c['title']} &nbsp; {status_badge(c['status'])}", unsafe_allow_html=True)
                    st.warning(f"Flag reason: {c.get('suspicious_reason') or 'Manual review requested'}")
                    st.write(c["description"])
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Clear Flag & Reopen", key=f"clr_{c['id']}", type="primary", use_container_width=True):
                            update_complaint_status(user, int(c["id"]), "OPEN", "Reviewed & cleared by Super Admin.", clear_suspicious=True)
                            st.rerun()
                    with b2:
                        if st.button("Reject Report", key=f"rjs_{c['id']}", use_container_width=True):
                            update_complaint_status(user, int(c["id"]), "REJECTED", "Rejected during suspicious report review.", clear_suspicious=False)
                            st.rerun()

    # Tab 5: Tanker providers
    with tabs[4]:
        st.markdown("### 🚚 Manage Tanker Providers")
        for p in providers:
            with st.container(border=True):
                c1, c2, c3 = st.columns([2.6, 1.3, 1.0])
                with c1:
                    st.markdown(f"**{p['business_name']}** ({p.get('registration_no') or 'No Reg'})")
                    st.caption(f"Owner: {p.get('full_name') or p.get('username')} | Phone: {p.get('phone') or 'N/A'} | Tankers: {p['tanker_count']}")
                with c2:
                    ver = st.checkbox("Verified Provider", value=bool(p["is_verified"]), key=f"pv_{p['id']}")
                    act = st.checkbox("Active", value=bool(p["is_active"]), key=f"pa_{p['id']}")
                with c3:
                    st.write("")
                    if st.button("Update", key=f"ps_{p['id']}", use_container_width=True):
                        update_provider_status(user, int(p["id"]), ver, act)
                        st.rerun()

    # Tab 6: System settings (verification thresholds etc.)
    with tabs[5]:
        st.markdown("### ⚙️ Configurable Application & Verification Thresholds")
        for s in get_system_settings():
            with st.container(border=True):
                c1, c2, c3 = st.columns([2.3, 1.6, 0.8])
                with c1:
                    st.markdown(f"**`{s['key']}`**")
                    st.caption(s.get("description") or "")
                with c2:
                    nv = st.text_input("Value", value=s["value"], key=f"set_{s['key']}", label_visibility="collapsed")
                with c3:
                    if st.button("Save", key=f"setbtn_{s['key']}", use_container_width=True):
                        update_system_setting(user, s["key"], nv)
                        st.success("Updated!")
                        st.rerun()

    # Tab 7: Audit logs
    with tabs[6]:
        st.markdown("### 📜 Security & Operational Audit Logs")
        logs = get_audit_logs(200)
        if logs:
            st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
        else:
            st.info("No audit logs recorded yet.")
