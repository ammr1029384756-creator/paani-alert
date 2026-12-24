"""PAANI ALERT — Main Streamlit Entrypoint."""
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
from database.schema import init_schema
from database.seed import seed_database
from services.admin_service import get_all_notifications
from services.auth import log_audit
from services.payment_service import get_user_subscription
from ui.map_view import render_karachi_map
from ui.pages.admin_dashboard import render_admin_dashboard
from ui.pages.agri_dashboard import render_agri_dashboard
from ui.pages.auth_page import render_auth_page
from ui.pages.billing_page import render_billing_page
from ui.pages.command_center import render_command_center
from ui.pages.gov_dashboard import render_gov_dashboard
from ui.pages.resident_dashboard import render_resident_dashboard
from ui.pages.shared_modules import render_ai_assistant, render_tanker_marketplace, render_weather_flood_ml
from ui.pages.tanker_dashboard import render_tanker_dashboard
from ui.theme import inject_theme

st.set_page_config(
    page_title=f"{APP_NAME} — {APP_TAGLINE}",
    page_icon="💧",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def _bootstrap_db() -> bool:
    init_schema()
    seed_database()
    return True


def _allowed_pages_for_role(role: str) -> list[str]:
    if role == ROLE_ADMIN:
        return [
            "Main Command Center (All Access)",
            "Interactive Karachi Map",
            "Admin Control Center",
            "KW&SC Authority Dashboard",
            "Resident Dashboard",
            "Tanker Owner Dashboard",
            "Agriculture & Rural",
            "Tanker Marketplace",
            "Weather, Flood ML & Demand",
            "AI Paani Assistant",
            "Plans & Paid Features",
        ]
    if role == ROLE_GOV:
        return [
            "KW&SC Authority Dashboard",
            "Interactive Karachi Map",
            "Weather, Flood ML & Demand",
            "AI Paani Assistant",
            "Plans & Paid Features",
        ]
    if role == ROLE_RESIDENT:
        return [
            "Resident Dashboard",
            "Interactive Karachi Map",
            "Tanker Marketplace",
            "Weather, Flood ML & Demand",
            "AI Paani Assistant",
            "Plans & Paid Features",
        ]
    if role == ROLE_TANKER:
        return [
            "Tanker Owner Dashboard",
            "Interactive Karachi Map",
            "AI Paani Assistant",
            "Plans & Paid Features",
        ]
    if role == ROLE_AGRI:
        return [
            "Agriculture & Rural",
            "Interactive Karachi Map",
            "Tanker Marketplace",
            "Weather, Flood ML & Demand",
            "AI Paani Assistant",
            "Plans & Paid Features",
        ]
    return ["Interactive Karachi Map", "AI Paani Assistant", "Plans & Paid Features"]


def main() -> None:
    _bootstrap_db()
    inject_theme()

    user = st.session_state.get("user")
    if not user:
        render_auth_page()
        return

    pages = _allowed_pages_for_role(user["role"])

    # Honor programmatic navigation BEFORE st.radio renders so quick-jump buttons always work
    pending_nav = st.session_state.pop("pending_nav_page", None)
    if pending_nav in pages:
        st.session_state["sidebar_nav"] = pending_nav
        st.session_state["nav_page"] = pending_nav
    elif st.session_state.get("sidebar_nav") not in pages:
        st.session_state["sidebar_nav"] = pages[0]

    with st.sidebar:
        st.markdown(f"## 💧 {APP_NAME}")
        st.caption(APP_TAGLINE)
        st.divider()
        st.markdown(f"**{user['full_name']}**")
        st.caption(f"Role: {ROLE_LABELS.get(user['role'], user['role'])}")
        if user.get("area_name"):
            st.caption(f"Area: {user['area_name']}")
        if user["role"] == ROLE_ADMIN:
            unread_cnt = sum(1 for n in get_all_notifications(unread_only=True, limit=200))
            st.caption(f"🔔 System Unread Alerts: **{unread_cnt}**")
        user_sub = get_user_subscription(int(user["id"]))
        st.caption(f"💎 Plan: **{user_sub['plan_code']}**")
        st.divider()

        selected_page = st.radio("Navigation", pages, key="sidebar_nav")
        st.session_state["nav_page"] = selected_page

        st.divider()
        st.caption(f"Municipal Authority:\n{MUNICIPAL_AUTHORITY}")
        if st.button("🚪 Sign Out", use_container_width=True):
            log_audit(user, "USER_LOGOUT", "users", user["id"], "Signed out")
            for k in ["user", "nav_page", "pending_nav_page", "sidebar_nav", "booking_tanker_id", "chat_messages"]:
                st.session_state.pop(k, None)
            st.rerun()

    # Route with explicit RBAC enforcement
    if selected_page == "Main Command Center (All Access)" and user["role"] == ROLE_ADMIN:
        render_command_center(user)
    elif selected_page == "Admin Control Center" and user["role"] == ROLE_ADMIN:
        render_admin_dashboard(user)
    elif selected_page == "KW&SC Authority Dashboard" and user["role"] in {ROLE_GOV, ROLE_ADMIN}:
        render_gov_dashboard(user)
    elif selected_page == "Resident Dashboard" and user["role"] in {ROLE_RESIDENT, ROLE_ADMIN}:
        render_resident_dashboard(user)
    elif selected_page == "Tanker Owner Dashboard" and user["role"] in {ROLE_TANKER, ROLE_ADMIN}:
        render_tanker_dashboard(user)
    elif selected_page == "Agriculture & Rural" and user["role"] in {ROLE_AGRI, ROLE_ADMIN}:
        render_agri_dashboard(user)
    elif selected_page == "Interactive Karachi Map":
        render_karachi_map()
    elif selected_page == "Tanker Marketplace":
        render_tanker_marketplace(user, linked_complaint_id=st.session_state.get("last_shortage_complaint_id"))
    elif selected_page == "Weather, Flood ML & Demand":
        render_weather_flood_ml(user)
    elif selected_page == "AI Paani Assistant":
        render_ai_assistant(user)
    elif selected_page == "Plans & Paid Features":
        render_billing_page(user)
    else:
        st.error("Access denied: your role is not authorized to view this module.")


if __name__ == "__main__":
    main()
