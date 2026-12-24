"""Authentication page: Login, Public Registration, and Demo Account Reference."""
from __future__ import annotations

import streamlit as st

from config.settings import (
    APP_NAME,
    APP_TAGLINE,
    MUNICIPAL_AUTHORITY,
    ROLE_ADMIN,
    ROLE_AGRI,
    ROLE_GOV,
    ROLE_LABELS,
    ROLE_RESIDENT,
    ROLE_TANKER,
)
from database.db import fetch_one
from services.auth import authenticate_user, count_approved_admins, register_user
from ui.components import area_neighborhood_picker, show_demo_banner
from ui.theme import kpi_card, render_hero


def render_auth_page() -> None:
    render_hero(
        f"{APP_NAME} — {APP_TAGLINE}",
        f"AI-Powered Water Supply, Rainfall, Flood Intelligence & Resource Management System | Karachi Municipal Authority: {MUNICIPAL_AUTHORITY}",
    )
    show_demo_banner()

    # Quick live snapshot metrics
    total_areas = (fetch_one("SELECT COUNT(*) AS c FROM areas WHERE is_active = :a", {"a": True}) or {}).get("c", 0)
    disputed = (fetch_one("SELECT COUNT(*) AS c FROM water_supplies WHERE status = 'DISPUTED'") or {}).get("c", 0)
    open_cmps = (fetch_one("SELECT COUNT(*) AS c FROM complaints WHERE status IN ('OPEN','UNDER REVIEW','IN PROGRESS')") or {}).get("c", 0)
    avail_tnk = (fetch_one("SELECT COUNT(*) AS c FROM tankers WHERE is_available = :a", {"a": True}) or {}).get("c", 0)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Karachi Areas Tracked", total_areas)
    with k2:
        kpi_card("Disputed Supplies", disputed, "alert" if disputed else "ok")
    with k3:
        kpi_card("Active Reports / Issues", open_cmps, "warn")
    with k4:
        kpi_card("Tankers Available (Demo)", avail_tnk, "ok")

    col_left, col_right = st.columns([1.25, 1.0], gap="large")
    with col_left:
        tab_login, tab_reg = st.tabs(["🔐 Sign In", "📝 Register Account"])
        with tab_login:
            with st.form("login_form"):
                ident = st.text_input("Username or Email", placeholder="e.g. resident1 or kwsc_officer")
                pwd = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)
            if submitted:
                user, msg = authenticate_user(ident, pwd)
                if user:
                    st.session_state["user"] = user
                    st.session_state["nav_page"] = None
                    st.rerun()
                else:
                    st.error(msg)

        with tab_reg:
            admin_count = count_approved_admins()
            if admin_count == 0:
                st.success(
                    "🟢 **First-Time Setup:** Abhi koi Super Administrator nahi bana. "
                    "Pehla banda jo **Super Administrator** select karke register karega wo **foran approved Admin** ban jayega. "
                    "Uske baad har naye Admin/KW&SC request ko pehle Admin ki approval chahiye hogi."
                )
            else:
                st.caption(
                    "Residents, Water Tanker Owners, and Agriculture users can register separate accounts immediately. "
                    "**Super Administrator** and **KW&SC Authority** requests require **approval from the existing Super Administrator** before login is allowed."
                )
            role_choice = st.selectbox(
                "Account Role",
                [ROLE_RESIDENT, ROLE_TANKER, ROLE_AGRI, ROLE_GOV, ROLE_ADMIN],
                format_func=lambda r: ROLE_LABELS[r],
                key="reg_role",
            )
            if role_choice == ROLE_ADMIN and admin_count == 0:
                st.info("👑 You will become the **First Super Administrator (Full Access)** immediately after registering.")
            elif role_choice in {ROLE_ADMIN, ROLE_GOV} and admin_count > 0:
                st.warning(
                    f"🔒 **Approval Required:** Registering as **{ROLE_LABELS[role_choice]}** does NOT grant access right away. "
                    "Your account will remain **locked (Pending Approval)** until the existing Super Administrator approves it."
                )
            aid, hid, _aname, _hname = area_neighborhood_picker("reg", include_all_option=False)
            with st.form("register_form"):
                c1, c2 = st.columns(2)
                with c1:
                    full_name = st.text_input("Full Name")
                    username = st.text_input("Username")
                    phone = st.text_input("Phone (optional)")
                with c2:
                    email = st.text_input("Email Address")
                    password = st.text_input("Password (min 8 chars)", type="password")
                    org = st.text_input("Business / Farm / Org Name (optional)")
                reg_submit = st.form_submit_button("Create Account", type="primary", use_container_width=True)
            if reg_submit:
                ok, msg = register_user(
                    username=username,
                    email=email,
                    full_name=full_name,
                    password=password,
                    role=role_choice,
                    area_id=aid,
                    neighborhood_id=hid,
                    phone=phone,
                    organization=org,
                )
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

    with col_right:
        st.markdown("### 🏛️ Platform Capabilities")
        st.markdown(
            """
            - **KW&SC Water Supply Tracking:** Clear separation between *scheduled* and *actual* supply.
            - **Independent Resident Verification:** YES / NO / PARTIAL / NOT SURE voting with automatic **DISPUTED** conflict detection.
            - **Interactive Karachi Map:** 9 color-coded marker categories with rich area popups.
            - **AI-Powered Tanker Marketplace:** Transparent normal vs. illustrative subsidized pricing (optional after complaints).
            - **Live Weather & Flood Intelligence:** Real-time Open-Meteo rainfall forecasts + Scikit-learn ML flood risk & demand prediction.
            - **AI Paani Assistant & Vision:** Google Gemini chat & photo analysis (with local fallback mode).
            - **Agriculture & Rural Irrigation:** Village scheduling, shortage alerts & AI irrigation guidance.
            """
        )
        with st.expander("🧪 Demo Login Credentials (Local Testing Only)"):
            st.markdown(
                """
                - **First Super Administrator:** Create your own via **`Register Account` → `Super Administrator`** (first time auto-approved; after that, approval policy applies).

                | Role | Username | Password |
                |---|---|---|
                | **KW&SC Authority** | `kwsc_officer` | `Kwsc@123` |
                | **Resident (North Nazimabad)** | `resident1` | `Resident@123` |
                | **Resident (Gulshan-e-Iqbal)** | `resident4` | `Resident@123` |
                | **Water Tanker Owner** | `tanker1` | `Tanker@123` |
                | **Agriculture / Rural** | `farmer1` | `Farmer@123` |
                """
            )
            st.caption("Never use default demo passwords in a public production deployment.")
