"""Plans, Paid Features & Simulated Payment Ledger Page."""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from services.payment_service import (
    PAYMENT_METHODS_SANDBOX,
    PLANS,
    get_user_payments,
    get_user_subscription,
    purchase_subscription,
)
from ui.theme import kpi_card, render_hero, status_badge


def render_billing_page(user: dict[str, Any]) -> None:
    render_hero(
        "Plans, Paid Features & Payment Receipts",
        "Upgrade for Priority Alerts, Priority Tanker Dispatch, Unlimited AI Vision & Subsidy Reconciliation Reports",
    )
    st.info(
        "💳 **Simulated Sandbox Payment Mode:** All checkout actions (JazzCash, EasyPaisa, Card, Bank Transfer) "
        "are **demonstration / sandbox transactions**. No real money is charged. Ready for live payment gateway API keys later."
    )

    sub = get_user_subscription(int(user["id"]))
    cur_plan_code = sub["plan_code"]
    cur_plan = PLANS.get(cur_plan_code, PLANS["FREE"])

    k1, k2, k3 = st.columns(3)
    with k1:
        kpi_card("Current Plan", cur_plan["name"], "ok" if cur_plan_code != "FREE" else "")
    with k2:
        kpi_card("Plan Status", sub["status"], "ok")
    with k3:
        exp_txt = (sub.get("expires_at") or "No Expiry")[:10]
        kpi_card("Valid Until", exp_txt)

    st.markdown("### 💎 Choose Your PAANI ALERT Plan (Illustrative Pricing)")
    cols = st.columns(3)
    for col, (code, info) in zip(cols, PLANS.items()):
        with col:
            with st.container(border=True):
                is_current = (code == cur_plan_code)
                tag = "CURRENT PLAN" if is_current else info["badge"]
                st.markdown(f"### {info['name']}")
                st.markdown(status_badge(tag), unsafe_allow_html=True)
                price_disp = "Rs. 0" if info["price_pkr"] == 0 else f"Rs. {info['price_pkr']:,.0f}"
                st.markdown(f"<span style='font-size:1.7rem;font-weight:800;color:#0b3c5d;'>{price_disp}</span> <span style='color:#64748b;'>{info['billing']}</span>", unsafe_allow_html=True)
                st.divider()
                for feat in info["features"]:
                    st.markdown(f"✓ {feat}")
                st.write("")
                if is_current:
                    st.button("Active Plan", disabled=True, key=f"plan_act_{code}", use_container_width=True)
                elif code != "FREE":
                    if st.button(f"Select {info['name']}", type="primary", key=f"plan_sel_{code}", use_container_width=True):
                        st.session_state["checkout_plan"] = code

    chosen = st.session_state.get("checkout_plan")
    if chosen and chosen in PLANS and chosen != "FREE":
        pinfo = PLANS[chosen]
        st.divider()
        st.markdown(f"### 🧾 Simulated Checkout — {pinfo['name']} (Rs. {pinfo['price_pkr']:,.0f}/month)")
        with st.form("subscription_checkout_form"):
            method = st.selectbox("Select Payment Method (Sandbox)", PAYMENT_METHODS_SANDBOX)
            confirm = st.checkbox("I understand this is a simulated demo transaction (no real card/wallet charged).", value=True)
            c1, c2 = st.columns([2, 1])
            with c1:
                pay_btn = st.form_submit_button(f"Activate {pinfo['name']} (Rs. {pinfo['price_pkr']:,.0f})", type="primary", use_container_width=True)
            with c2:
                cancel_btn = st.form_submit_button("Cancel", use_container_width=True)
        if cancel_btn:
            st.session_state["checkout_plan"] = None
            st.rerun()
        if pay_btn:
            if not confirm:
                st.error("Please confirm the simulated sandbox notice.")
            else:
                ok, msg, _rc = purchase_subscription(user, chosen, method)
                if ok:
                    st.success(msg)
                    st.session_state["checkout_plan"] = None
                    st.rerun()
                else:
                    st.error(msg)

    st.divider()
    st.markdown("### 🧾 My Payment Receipts & Transactions")
    my_pays = get_user_payments(int(user["id"]))
    if not my_pays:
        st.info("No payment transactions recorded for your account yet.")
    else:
        st.dataframe(
            pd.DataFrame([{
                "Receipt": p["receipt_code"],
                "Category": p["payment_category"],
                "Amount (PKR)": p["amount_pkr"],
                "Method": p["method"],
                "Status": p["status"],
                "Booking": p.get("booking_code") or "—",
                "Simulated": "Yes" if p["is_simulated"] else "No",
                "Date": p["created_at"],
            } for p in my_pays]),
            use_container_width=True,
            hide_index=True,
        )
