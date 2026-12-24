"""AI-powered Water Tanker Marketplace & transparent Government Subsidy Engine."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from database.db import execute, execute_insert, fetch_all, fetch_one
from services.auth import create_notification, log_audit, notify_admin, now_iso


def get_provider_by_owner(user_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM tanker_providers WHERE owner_user_id = :uid", {"uid": user_id})


def upsert_provider_profile(user: dict[str, Any], business_name: str, phone: str, registration_no: str) -> int:
    existing = get_provider_by_owner(user["id"])
    if existing:
        execute(
            """UPDATE tanker_providers
               SET business_name = :bn, phone = :p, registration_no = :reg
               WHERE id = :id""",
            {"bn": business_name.strip(), "p": phone.strip(), "reg": registration_no.strip(), "id": existing["id"]},
        )
        log_audit(user, "PROVIDER_UPDATED", "tanker_providers", existing["id"], business_name)
        return int(existing["id"])
    pid = execute_insert(
        """INSERT INTO tanker_providers (owner_user_id, business_name, phone, registration_no, is_verified, is_active, created_at)
           VALUES (:uid, :bn, :p, :reg, :ver, :act, :t)""",
        {"uid": user["id"], "bn": business_name.strip(), "p": phone.strip(), "reg": registration_no.strip(), "ver": False, "act": True, "t": now_iso()},
    )
    assert pid is not None
    log_audit(user, "PROVIDER_REGISTERED", "tanker_providers", pid, business_name)
    return pid


def add_tanker(
    user: dict[str, Any],
    provider_id: int,
    vehicle_number: str,
    tanker_label: str,
    capacity_gallons: int,
    normal_price_pkr: float,
    service_area_ids: list[int],
    driver_name: str,
    driver_phone: str,
    notes: str = "",
) -> int:
    ts = now_iso()
    sa = ",".join(str(i) for i in service_area_ids)
    tid = execute_insert(
        """INSERT INTO tankers
           (provider_id, vehicle_number, tanker_label, capacity_gallons, normal_price_pkr,
            service_area_ids, is_available, driver_name, driver_phone, notes, is_demo, created_at, updated_at)
           VALUES (:pid, :vn, :lbl, :cap, :price, :sa, :av, :dn, :dp, :notes, :demo, :t, :t)""",
        {
            "pid": provider_id,
            "vn": vehicle_number.strip().upper(),
            "lbl": tanker_label.strip(),
            "cap": capacity_gallons,
            "price": normal_price_pkr,
            "sa": sa,
            "av": True,
            "dn": driver_name.strip(),
            "dp": driver_phone.strip(),
            "notes": notes.strip(),
            "demo": False,
            "t": ts,
        },
    )
    assert tid is not None
    log_audit(user, "TANKER_ADDED", "tankers", tid, f"{vehicle_number} ({capacity_gallons} gal, Rs.{normal_price_pkr})")
    return tid


def update_tanker_availability_price(
    user: dict[str, Any], tanker_id: int, is_available: bool, normal_price_pkr: float
) -> None:
    execute(
        "UPDATE tankers SET is_available = :av, normal_price_pkr = :p, updated_at = :t WHERE id = :id",
        {"av": is_available, "p": normal_price_pkr, "t": now_iso(), "id": tanker_id},
    )
    log_audit(user, "TANKER_UPDATED", "tankers", tanker_id, f"available={is_available}, price={normal_price_pkr}")


def calculate_subsidy_for_booking(
    user_role: str,
    user_id: int | None,
    area_id: int,
    capacity_gallons: int,
    normal_price_pkr: float,
) -> tuple[float, int | None, str]:
    """Calculate the best applicable active subsidy while enforcing quota & eligibility rules."""
    configs = fetch_all(
        """SELECT * FROM subsidy_configs
           WHERE is_active = :a
             AND (area_id IS NULL OR area_id = :aid)
             AND min_capacity_gallons <= :cap
             AND max_capacity_gallons >= :cap
           ORDER BY area_id DESC, id DESC""",
        {"a": True, "aid": area_id, "cap": capacity_gallons},
    )
    current_month = datetime.now(timezone.utc).strftime("%Y-%m")
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    best_amount = 0.0
    best_id: int | None = None
    best_note = "No active subsidy applicable."

    for cfg in configs:
        roles = [r.strip() for r in (cfg.get("eligible_roles") or "").split(",") if r.strip()]
        if roles and user_role not in roles:
            continue
        if cfg.get("effective_from") and today_str < cfg["effective_from"]:
            continue
        if cfg.get("effective_to") and today_str > cfg["effective_to"]:
            continue

        # Check monthly quota for user
        quota = int(cfg.get("monthly_quota_per_user") or 0)
        if user_id is not None and quota > 0:
            used = fetch_one(
                """SELECT COUNT(*) AS c FROM tanker_bookings
                   WHERE resident_user_id = :uid AND subsidy_config_id = :scid
                     AND status NOT IN ('CANCELLED', 'REJECTED')
                     AND SUBSTR(created_at, 1, 7) = :m""",
                {"uid": user_id, "scid": cfg["id"], "m": current_month},
            )
            if used and int(used["c"]) >= quota:
                best_note = f"Monthly subsidy quota ({quota}/month) reached for '{cfg['name']}'."
                continue

        if cfg["subsidy_type"] == "PERCENT":
            amt = round(normal_price_pkr * (float(cfg["subsidy_value"]) / 100.0), 2)
        else:
            amt = float(cfg["subsidy_value"])
        max_cap = float(cfg.get("max_subsidy_pkr") or amt)
        amt = min(amt, max_cap, normal_price_pkr)

        if amt > best_amount:
            best_amount = amt
            best_id = int(cfg["id"])
            best_note = f"Eligible for '{cfg['name']}' (Rs. {amt:,.0f} illustrative subsidy applied)"

    return best_amount, best_id, best_note


def get_available_tankers(
    area_id: int | None = None,
    min_capacity: int = 0,
    only_available: bool = True,
) -> list[dict[str, Any]]:
    clauses = ["tp.is_active = :act"]
    params: dict[str, Any] = {"act": True}
    if only_available:
        clauses.append("t.is_available = :av")
        params["av"] = True
    if min_capacity > 0:
        clauses.append("t.capacity_gallons >= :mc")
        params["mc"] = min_capacity

    rows = fetch_all(
        f"""SELECT t.*, tp.business_name, tp.phone AS business_phone, tp.is_verified, tp.owner_user_id
            FROM tankers t
            JOIN tanker_providers tp ON tp.id = t.provider_id
            WHERE {' AND '.join(clauses)}
            ORDER BY t.normal_price_pkr ASC""",
        params,
    )
    if area_id is None:
        return rows
    filtered = []
    for r in rows:
        ids = {x.strip() for x in (r.get("service_area_ids") or "").split(",") if x.strip()}
        if not ids or str(area_id) in ids:
            filtered.append(r)
    return filtered


def get_provider_tankers(provider_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT * FROM tankers WHERE provider_id = :pid ORDER BY id DESC",
        {"pid": provider_id},
    )


def create_booking(
    user: dict[str, Any],
    tanker_id: int,
    area_id: int,
    neighborhood_id: int | None,
    delivery_address: str,
    preferred_date: str,
    notes: str = "",
    complaint_id: int | None = None,
    apply_subsidy: bool = True,
) -> tuple[bool, str, str | None]:
    tanker = fetch_one(
        """SELECT t.*, tp.owner_user_id, tp.business_name
           FROM tankers t JOIN tanker_providers tp ON tp.id = t.provider_id
           WHERE t.id = :tid""",
        {"tid": tanker_id},
    )
    if not tanker:
        return False, "Selected tanker not found.", None
    if not tanker["is_available"]:
        return False, "This tanker is currently marked unavailable.", None

    normal_price = float(tanker["normal_price_pkr"])
    subsidy_amt = 0.0
    sub_id = None
    if apply_subsidy:
        subsidy_amt, sub_id, _ = calculate_subsidy_for_booking(
            user["role"], user["id"], area_id, int(tanker["capacity_gallons"]), normal_price
        )
    customer_price = max(normal_price - subsidy_amt, 0.0)
    code = f"BKG-{uuid.uuid4().hex[:6].upper()}"
    ts = now_iso()

    gov_settlement = "PENDING GOV PAYMENT" if subsidy_amt > 0 else "NOT APPLICABLE"
    bid = execute_insert(
        """INSERT INTO tanker_bookings
           (booking_code, tanker_id, provider_id, resident_user_id, area_id, neighborhood_id,
            delivery_address, requested_gallons, normal_price_pkr, subsidy_applied_pkr, customer_price_pkr,
            subsidy_config_id, complaint_id, status, preferred_date, notes, provider_notes,
            customer_payment_status, gov_settlement_status, created_at, updated_at)
           VALUES (:code, :tid, :pid, :uid, :aid, :hid, :addr, :gal, :np, :sa, :cp, :scid, :cid,
                   'REQUESTED', :pd, :notes, NULL, 'UNPAID', :gss, :t, :t)""",
        {
            "code": code,
            "tid": tanker_id,
            "pid": tanker["provider_id"],
            "uid": user["id"],
            "aid": area_id,
            "hid": neighborhood_id,
            "addr": delivery_address.strip(),
            "gal": int(tanker["capacity_gallons"]),
            "np": normal_price,
            "sa": subsidy_amt,
            "cp": customer_price,
            "scid": sub_id,
            "cid": complaint_id,
            "pd": preferred_date,
            "notes": notes.strip(),
            "gss": gov_settlement,
            "t": ts,
        },
    )
    if tanker.get("owner_user_id"):
        create_notification(
            title=f"New Tanker Booking ({code})",
            message=(
                f"{tanker['capacity_gallons']:,} gal requested for {delivery_address.strip()} on {preferred_date}. "
                f"Customer pays Rs. {customer_price:,.0f} | Gov Direct Subsidy: Rs. {subsidy_amt:,.0f}."
            ),
            category="BOOKING",
            target_user_id=int(tanker["owner_user_id"]),
            related_entity_type="tanker_bookings",
            related_entity_id=bid,
        )
    notify_admin(
        title=f"New Tanker Booking: {code}",
        message=(
            f"{user['username']} booked {tanker['tanker_label']} ({tanker['business_name']}). "
            f"Normal Rs. {normal_price:,.0f} = Resident Rs. {customer_price:,.0f} + Gov Direct Rs. {subsidy_amt:,.0f}."
        ),
        category="BOOKING",
        target_area_id=area_id,
        related_entity_type="tanker_bookings",
        related_entity_id=bid,
    )
    if subsidy_amt > 0:
        create_notification(
            title=f"Gov Direct Subsidy Pending: {code}",
            message=f"Booking {code} has Rs. {subsidy_amt:,.0f} pending direct payment to {tanker['business_name']}.",
            category="SUBSIDY_PAYOUT",
            target_role="government",
            target_area_id=area_id,
            related_entity_type="tanker_bookings",
            related_entity_id=bid,
        )
    log_audit(
        user,
        "TANKER_BOOKED",
        "tanker_bookings",
        bid,
        f"{code} normal=Rs.{normal_price:.0f}, subsidy=Rs.{subsidy_amt:.0f}, customer=Rs.{customer_price:.0f}",
    )
    return True, f"Booking {code} submitted! Customer payable: Rs. {customer_price:,.0f} (Subsidy: Rs. {subsidy_amt:,.0f}).", code


def get_bookings(
    resident_user_id: int | None = None,
    provider_id: int | None = None,
) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: dict[str, Any] = {}
    if resident_user_id is not None:
        clauses.append("b.resident_user_id = :ruid")
        params["ruid"] = resident_user_id
    if provider_id is not None:
        clauses.append("b.provider_id = :pid")
        params["pid"] = provider_id
    return fetch_all(
        f"""SELECT b.*, t.tanker_label, t.vehicle_number, tp.business_name,
                   a.name AS area_name, n.name AS neighborhood_name,
                   u.full_name AS customer_name, u.phone AS customer_phone
            FROM tanker_bookings b
            JOIN tankers t ON t.id = b.tanker_id
            JOIN tanker_providers tp ON tp.id = b.provider_id
            JOIN areas a ON a.id = b.area_id
            LEFT JOIN neighborhoods n ON n.id = b.neighborhood_id
            LEFT JOIN users u ON u.id = b.resident_user_id
            WHERE {' AND '.join(clauses)}
            ORDER BY b.id DESC""",
        params,
    )


def update_booking_status(
    user: dict[str, Any], booking_id: int, new_status: str, provider_notes: str = ""
) -> tuple[bool, str]:
    bkg = fetch_one("SELECT * FROM tanker_bookings WHERE id = :id", {"id": booking_id})
    if not bkg:
        return False, "Booking not found."
    if new_status == "CANCELLED" and bkg["status"] not in {"REQUESTED", "ACCEPTED"}:
        return False, "Only REQUESTED or ACCEPTED bookings can be cancelled."
    execute(
        "UPDATE tanker_bookings SET status = :st, provider_notes = :pn, updated_at = :t WHERE id = :id",
        {"st": new_status, "pn": provider_notes or bkg.get("provider_notes"), "t": now_iso(), "id": booking_id},
    )
    if bkg.get("resident_user_id"):
        create_notification(
            title=f"Booking {bkg['booking_code']} Updated: {new_status}",
            message=f"Status is now {new_status}. {provider_notes}".strip(),
            category="BOOKING",
            target_user_id=int(bkg["resident_user_id"]),
            related_entity_type="tanker_bookings",
            related_entity_id=booking_id,
        )
    log_audit(user, "BOOKING_STATUS_UPDATED", "tanker_bookings", booking_id, f"{bkg['status']} -> {new_status}")
    return True, f"Booking {bkg['booking_code']} marked as {new_status}."


def get_subsidy_configs(active_only: bool = False) -> list[dict[str, Any]]:
    if active_only:
        return fetch_all(
            """SELECT s.*, a.name AS area_name FROM subsidy_configs s
               LEFT JOIN areas a ON a.id = s.area_id
               WHERE s.is_active = :a ORDER BY s.id DESC""",
            {"a": True},
        )
    return fetch_all(
        """SELECT s.*, a.name AS area_name FROM subsidy_configs s
           LEFT JOIN areas a ON a.id = s.area_id ORDER BY s.id DESC"""
    )


def create_subsidy_config(
    user: dict[str, Any],
    name: str,
    area_id: int | None,
    min_cap: int,
    max_cap: int,
    subsidy_type: str,
    subsidy_value: float,
    max_subsidy_pkr: float,
    monthly_quota: int,
    eligible_roles: str,
    notes: str,
    effective_from: str,
    effective_to: str | None,
) -> int:
    sid = execute_insert(
        """INSERT INTO subsidy_configs
           (name, area_id, min_capacity_gallons, max_capacity_gallons, subsidy_type, subsidy_value,
            max_subsidy_pkr, monthly_quota_per_user, eligible_roles, is_active, notes,
            effective_from, effective_to, created_by, created_at)
           VALUES (:n, :aid, :minc, :maxc, :st, :sv, :ms, :mq, :er, :act, :notes, :ef, :et, :cb, :t)""",
        {
            "n": name.strip(),
            "aid": area_id,
            "minc": min_cap,
            "maxc": max_cap,
            "st": subsidy_type,
            "sv": subsidy_value,
            "ms": max_subsidy_pkr,
            "mq": monthly_quota,
            "er": eligible_roles,
            "act": True,
            "notes": notes.strip(),
            "ef": effective_from,
            "et": effective_to or None,
            "cb": user["username"],
            "t": now_iso(),
        },
    )
    assert sid is not None
    log_audit(user, "SUBSIDY_CREATED", "subsidy_configs", sid, f"{name}: {subsidy_type} {subsidy_value}")
    return sid


def toggle_subsidy(user: dict[str, Any], subsidy_id: int, is_active: bool) -> None:
    execute("UPDATE subsidy_configs SET is_active = :a WHERE id = :id", {"a": is_active, "id": subsidy_id})
    log_audit(user, "SUBSIDY_TOGGLED", "subsidy_configs", subsidy_id, f"is_active={is_active}")
