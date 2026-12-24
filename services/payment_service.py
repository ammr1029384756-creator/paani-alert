"""Payments, Paid Feature Plans & Government Direct-to-Tanker Subsidy Settlement Service.

All payment executions in this module are clearly labeled SANDBOX / SIMULATED
for local demonstration — no real bank, JazzCash, EasyPaisa, card, or treasury funds are charged.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from config.settings import ROLE_GOV
from database.db import execute, execute_insert, fetch_all, fetch_one
from services.auth import create_notification, log_audit, notify_admin, now_iso

PAYMENT_METHODS_SANDBOX = [
    "JazzCash (Simulated Sandbox)",
    "EasyPaisa (Simulated Sandbox)",
    "Debit / Credit Card (Simulated Sandbox)",
    "Bank Transfer (Simulated Sandbox)",
]

PLANS: dict[str, dict[str, Any]] = {
    "FREE": {
        "name": "Free Civic Plan",
        "price_pkr": 0.0,
        "billing": "Forever Free",
        "badge": "BASIC",
        "features": [
            "View KW&SC water supply schedules",
            "Independent resident verification (YES/NO/PARTIAL/NOT SURE)",
            "Report shortages, leaks, flooding & blocked drains",
            "Standard Karachi GIS map & live Open-Meteo weather",
            "Optional tanker marketplace & subsidy eligibility",
            "Standard AI Paani Assistant guidance",
        ],
    },
    "PRO": {
        "name": "PAANI ALERT Pro",
        "price_pkr": 500.0,
        "billing": "per month (illustrative)",
        "badge": "POPULAR",
        "features": [
            "Everything in Free Civic Plan",
            "Priority Disputed Supply & Heavy Rain Alerts",
            "Priority Tanker Dispatch Tag on Bookings",
            "Unlimited AI Vision Photo Hazard Analysis",
            "7-Day ML Flood & Water Demand Export Reports (CSV)",
            "Dedicated Complaint Escalation Tracking",
        ],
    },
    "ENTERPRISE": {
        "name": "Fleet / Authority Enterprise",
        "price_pkr": 2500.0,
        "billing": "per month (illustrative)",
        "badge": "ENTERPRISE",
        "features": [
            "Everything in PAANI ALERT Pro",
            "Featured Verified Tanker Provider Listing Badge",
            "Automated Gov 50% Subsidy Reconciliation Ledger",
            "Multi-Area Operational Analytics & Bulk CSV Exports",
            "Priority Support & Custom Area Onboarding",
        ],
    },
}


def get_user_subscription(user_id: int) -> dict[str, Any]:
    row = fetch_one("SELECT * FROM subscriptions WHERE user_id = :uid", {"uid": user_id})
    if not row:
        return {
            "user_id": user_id,
            "plan_code": "FREE",
            "price_pkr": 0.0,
            "status": "ACTIVE",
            "started_at": None,
            "expires_at": None,
            "payment_ref": None,
        }
    return row


def is_paid_user(user_id: int) -> bool:
    sub = get_user_subscription(user_id)
    return sub["plan_code"] in {"PRO", "ENTERPRISE"} and sub["status"] == "ACTIVE"


def purchase_subscription(
    user: dict[str, Any], plan_code: str, method: str
) -> tuple[bool, str, str | None]:
    if plan_code not in PLANS or plan_code == "FREE":
        return False, "Select a valid paid plan (PRO or ENTERPRISE).", None

    plan = PLANS[plan_code]
    price = float(plan["price_pkr"])
    receipt = f"PAY-{uuid.uuid4().hex[:8].upper()}"
    ts = now_iso()
    exp = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")

    pid = execute_insert(
        """INSERT INTO payments
           (receipt_code, payment_category, payer_type, payer_user_id, payee_provider_id, booking_id,
            amount_pkr, method, status, is_simulated, description, created_at)
           VALUES (:rc, 'SUBSCRIPTION', 'USER', :uid, NULL, NULL, :amt, :m, 'COMPLETED', :sim, :desc, :t)""",
        {
            "rc": receipt, "uid": user["id"], "amt": price, "m": method, "sim": True,
            "desc": f"Simulated subscription upgrade to {plan['name']} (30 days).", "t": ts,
        },
    )

    existing = fetch_one("SELECT id FROM subscriptions WHERE user_id = :uid", {"uid": user["id"]})
    if existing:
        execute(
            """UPDATE subscriptions
               SET plan_code = :pc, price_pkr = :pr, status = 'ACTIVE',
                   started_at = :t, expires_at = :exp, payment_ref = :ref, updated_at = :t
               WHERE user_id = :uid""",
            {"pc": plan_code, "pr": price, "t": ts, "exp": exp, "ref": receipt, "uid": user["id"]},
        )
    else:
        execute_insert(
            """INSERT INTO subscriptions (user_id, plan_code, price_pkr, status, started_at, expires_at, payment_ref, updated_at)
               VALUES (:uid, :pc, :pr, 'ACTIVE', :t, :exp, :ref, :t)""",
            {"uid": user["id"], "pc": plan_code, "pr": price, "t": ts, "exp": exp, "ref": receipt},
        )

    create_notification(
        title=f"Subscription Active: {plan['name']}",
        message=f"Simulated receipt {receipt} — Rs. {price:,.0f} via {method}. Valid until {exp[:10]}.",
        category="PAYMENT",
        target_user_id=int(user["id"]),
        related_entity_type="payments",
        related_entity_id=pid,
    )
    notify_admin(
        title=f"Paid Plan Upgrade: {user['username']} → {plan_code}",
        message=f"Receipt {receipt} | Rs. {price:,.0f} ({method}, simulated sandbox).",
        category="PAYMENT",
        related_entity_type="payments",
        related_entity_id=pid,
    )
    log_audit(user, "SUBSCRIPTION_PURCHASED", "subscriptions", user["id"], f"{plan_code} Rs.{price:.0f} ({receipt})")
    return True, f"Activated **{plan['name']}**! Receipt: `{receipt}` (Simulated Sandbox — no real money charged).", receipt


def pay_booking_customer_share(
    user: dict[str, Any], booking_id: int, method: str
) -> tuple[bool, str]:
    bkg = fetch_one("SELECT * FROM tanker_bookings WHERE id = :id", {"id": booking_id})
    if not bkg:
        return False, "Booking not found."
    if bkg.get("customer_payment_status") == "PAID":
        return False, "Customer share for this booking is already paid."

    amt = float(bkg["customer_price_pkr"])
    receipt = f"CUST-{uuid.uuid4().hex[:6].upper()}"
    ts = now_iso()

    pid = execute_insert(
        """INSERT INTO payments
           (receipt_code, payment_category, payer_type, payer_user_id, payee_provider_id, booking_id,
            amount_pkr, method, status, is_simulated, description, created_at)
           VALUES (:rc, 'TANKER_CUSTOMER', 'USER', :uid, :ppid, :bid, :amt, :m, 'COMPLETED', :sim, :desc, :t)""",
        {
            "rc": receipt, "uid": user["id"], "ppid": bkg["provider_id"], "bid": booking_id,
            "amt": amt, "m": method, "sim": True,
            "desc": f"Resident share paid for booking {bkg['booking_code']} (simulated).", "t": ts,
        },
    )
    execute(
        """UPDATE tanker_bookings
           SET customer_payment_status = 'PAID', customer_payment_method = :m,
               customer_payment_ref = :rc, updated_at = :t
           WHERE id = :id""",
        {"m": method, "rc": receipt, "t": ts, "id": booking_id},
    )
    prov = fetch_one("SELECT owner_user_id, business_name FROM tanker_providers WHERE id = :id", {"id": bkg["provider_id"]})
    if prov and prov.get("owner_user_id"):
        create_notification(
            title=f"Customer Share Paid: {bkg['booking_code']}",
            message=f"Resident paid Rs. {amt:,.0f} ({receipt}). Gov subsidy share: Rs. {bkg['subsidy_applied_pkr']:,.0f}.",
            category="PAYMENT",
            target_user_id=int(prov["owner_user_id"]),
            related_entity_type="tanker_bookings",
            related_entity_id=booking_id,
        )
    notify_admin(
        title=f"Tanker Customer Payment: {bkg['booking_code']}",
        message=f"Rs. {amt:,.0f} paid via {method} (simulated). Ref: {receipt}.",
        category="PAYMENT",
        related_entity_type="payments",
        related_entity_id=pid,
    )
    log_audit(user, "BOOKING_CUSTOMER_PAID", "tanker_bookings", booking_id, f"Rs.{amt:.0f} ({receipt})")
    return True, f"Customer share Rs. {amt:,.0f} recorded as PAID (Ref: `{receipt}`, simulated sandbox)."


def settle_gov_subsidy_to_tanker(
    actor: dict[str, Any], booking_id: int, new_status: str, voucher_ref: str = ""
) -> tuple[bool, str]:
    """KW&SC / Super Admin approves or pays the government subsidy share DIRECTLY to the tanker owner."""
    if new_status not in {"PENDING GOV PAYMENT", "APPROVED", "PAID TO TANKER", "DISPUTED"}:
        return False, "Invalid settlement status."
    bkg = fetch_one("SELECT * FROM tanker_bookings WHERE id = :id", {"id": booking_id})
    if not bkg:
        return False, "Booking not found."
    sub_amt = float(bkg["subsidy_applied_pkr"])
    if sub_amt <= 0:
        return False, "This booking has no government subsidy applied."

    ts = now_iso()
    ref = voucher_ref.strip() or f"GOV-{uuid.uuid4().hex[:6].upper()}"
    execute(
        """UPDATE tanker_bookings
           SET gov_settlement_status = :st, gov_settlement_ref = :ref,
               gov_settled_by = :by, gov_settled_at = :t, updated_at = :t
           WHERE id = :id""",
        {"st": new_status, "ref": ref, "by": actor["username"], "t": ts, "id": booking_id},
    )

    prov = fetch_one("SELECT owner_user_id, business_name FROM tanker_providers WHERE id = :id", {"id": bkg["provider_id"]})
    if new_status == "PAID TO TANKER":
        existing_pay = fetch_one(
            "SELECT id FROM payments WHERE booking_id = :bid AND payment_category = 'GOV_SUBSIDY_PAYOUT'",
            {"bid": booking_id},
        )
        if not existing_pay:
            execute_insert(
                """INSERT INTO payments
                   (receipt_code, payment_category, payer_type, payer_user_id, payee_provider_id, booking_id,
                    amount_pkr, method, status, is_simulated, description, created_at)
                   VALUES (:rc, 'GOV_SUBSIDY_PAYOUT', 'GOVERNMENT_KWSC', :uid, :ppid, :bid,
                           :amt, 'Gov Direct-to-Tanker Transfer (Demo)', 'COMPLETED', :sim, :desc, :t)""",
                {
                    "rc": ref, "uid": actor["id"], "ppid": bkg["provider_id"], "bid": booking_id,
                    "amt": sub_amt, "sim": True,
                    "desc": f"Direct government subsidy payout to {prov['business_name'] if prov else 'Tanker Provider'} for {bkg['booking_code']} (simulated).",
                    "t": ts,
                },
            )

    if prov and prov.get("owner_user_id"):
        create_notification(
            title=f"Gov Subsidy {new_status}: {bkg['booking_code']}",
            message=f"Direct subsidy share Rs. {sub_amt:,.0f} is now '{new_status}' (Voucher Ref: {ref}).",
            category="SUBSIDY_PAYOUT",
            target_user_id=int(prov["owner_user_id"]),
            related_entity_type="tanker_bookings",
            related_entity_id=booking_id,
        )
    notify_admin(
        title=f"Gov Subsidy Payout {new_status}: {bkg['booking_code']}",
        message=f"Rs. {sub_amt:,.0f} → {prov['business_name'] if prov else 'Provider'} | Ref: {ref} | By: {actor['username']}",
        category="SUBSIDY_PAYOUT",
        related_entity_type="tanker_bookings",
        related_entity_id=booking_id,
    )
    create_notification(
        title=f"Subsidy Settlement {new_status}: {bkg['booking_code']}",
        message=f"Rs. {sub_amt:,.0f} updated by {actor['username']} (Ref: {ref}).",
        category="SUBSIDY_PAYOUT",
        target_role=ROLE_GOV,
        related_entity_type="tanker_bookings",
        related_entity_id=booking_id,
    )
    log_audit(actor, "GOV_SUBSIDY_SETTLED", "tanker_bookings", booking_id, f"{new_status} Rs.{sub_amt:.0f} ref={ref}")
    return True, f"Direct government subsidy (Rs. {sub_amt:,.0f}) marked **{new_status}** (Ref: `{ref}`)."


def get_all_payments(limit: int = 300) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT p.*, u.username AS payer_username, u.full_name AS payer_name,
                  tp.business_name AS payee_business, b.booking_code
           FROM payments p
           LEFT JOIN users u ON u.id = p.payer_user_id
           LEFT JOIN tanker_providers tp ON tp.id = p.payee_provider_id
           LEFT JOIN tanker_bookings b ON b.id = p.booking_id
           ORDER BY p.id DESC
           LIMIT :lim""",
        {"lim": limit},
    )


def get_user_payments(user_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT p.*, b.booking_code, tp.business_name AS payee_business
           FROM payments p
           LEFT JOIN tanker_bookings b ON b.id = p.booking_id
           LEFT JOIN tanker_providers tp ON tp.id = p.payee_provider_id
           WHERE p.payer_user_id = :uid
           ORDER BY p.id DESC""",
        {"uid": user_id},
    )


def get_all_subscriptions() -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT s.*, u.username, u.full_name, u.role
           FROM subscriptions s
           JOIN users u ON u.id = s.user_id
           ORDER BY s.updated_at DESC"""
    )


def get_tanker_payout_summary(provider_id: int | None = None) -> dict[str, float]:
    clause = "WHERE provider_id = :pid" if provider_id is not None else ""
    params = {"pid": provider_id} if provider_id is not None else {}
    rows = fetch_all(
        f"""SELECT customer_price_pkr, customer_payment_status, subsidy_applied_pkr, gov_settlement_status
            FROM tanker_bookings {clause}""",
        params,
    )
    return {
        "resident_paid": sum(float(r["customer_price_pkr"]) for r in rows if r.get("customer_payment_status") == "PAID"),
        "resident_unpaid": sum(float(r["customer_price_pkr"]) for r in rows if r.get("customer_payment_status") != "PAID"),
        "gov_paid_to_tanker": sum(float(r["subsidy_applied_pkr"]) for r in rows if r.get("gov_settlement_status") == "PAID TO TANKER"),
        "gov_pending": sum(float(r["subsidy_applied_pkr"]) for r in rows if r.get("gov_settlement_status") in {"PENDING GOV PAYMENT", "APPROVED"}),
    }
