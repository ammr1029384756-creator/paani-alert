"""Water supply tracking, resident verification, conflict/dispute detection & investigations."""
from __future__ import annotations

import uuid
from typing import Any

from config.settings import (
    DEFAULT_CONFIRM_RATIO_THRESHOLD,
    DEFAULT_DISPUTE_RATIO_THRESHOLD,
    DEFAULT_MIN_RESPONSES_FOR_VERIFICATION,
    ROLE_GOV,
    ROLE_RESIDENT,
)
from database.db import execute, execute_insert, fetch_all, fetch_one
from services.auth import create_notification, log_audit, notify_admin, now_iso


def _get_threshold_float(key: str, default: float) -> float:
    row = fetch_one("SELECT value FROM system_settings WHERE key = :k", {"k": key})
    try:
        return float(row["value"]) if row else default
    except (ValueError, TypeError):
        return default


def _get_threshold_int(key: str, default: int) -> int:
    row = fetch_one("SELECT value FROM system_settings WHERE key = :k", {"k": key})
    try:
        return int(float(row["value"])) if row else default
    except (ValueError, TypeError):
        return default


def get_areas(active_only: bool = True) -> list[dict[str, Any]]:
    if active_only:
        return fetch_all("SELECT * FROM areas WHERE is_active = :a ORDER BY name", {"a": True})
    return fetch_all("SELECT * FROM areas ORDER BY city, name")


def get_neighborhoods(area_id: int | None = None) -> list[dict[str, Any]]:
    if area_id is not None:
        return fetch_all(
            "SELECT * FROM neighborhoods WHERE area_id = :aid AND is_active = :a ORDER BY name",
            {"aid": area_id, "a": True},
        )
    return fetch_all("SELECT * FROM neighborhoods WHERE is_active = :a ORDER BY name", {"a": True})


def schedule_water_supply(
    user: dict[str, Any],
    area_id: int,
    neighborhood_id: int | None,
    source: str,
    scheduled_date: str,
    scheduled_time: str,
    duration_hours: float,
    expected_coverage: str,
    expected_gallons: int | None,
    notes: str = "",
) -> int:
    code = f"SUP-{uuid.uuid4().hex[:6].upper()}"
    ts = now_iso()
    sid = execute_insert(
        """INSERT INTO water_supplies
           (supply_code, area_id, neighborhood_id, source, scheduled_date, scheduled_time,
            actual_date, actual_time, duration_hours, expected_coverage, expected_gallons,
            authority_user_id, authority_name, status, notes, is_demo, created_at, updated_at)
           VALUES (:code, :aid, :hid, :src, :sd, :st, NULL, NULL, :dur, :cov, :gal,
                   :uid, :aname, 'SCHEDULED', :notes, :demo, :t, :t)""",
        {
            "code": code,
            "aid": area_id,
            "hid": neighborhood_id,
            "src": source,
            "sd": scheduled_date,
            "st": scheduled_time,
            "dur": duration_hours,
            "cov": expected_coverage,
            "gal": expected_gallons,
            "uid": user["id"],
            "aname": user.get("organization") or "Karachi Water & Sewerage Corporation (KW&SC)",
            "notes": notes,
            "demo": False,
            "t": ts,
        },
    )
    assert sid is not None
    area = fetch_one("SELECT name FROM areas WHERE id = :id", {"id": area_id})
    create_notification(
        title=f"Scheduled Supply: {area['name'] if area else 'Karachi'}",
        message=f"KW&SC scheduled water supply {code} on {scheduled_date} at {scheduled_time} ({source}).",
        category="SCHEDULE",
        target_role=ROLE_RESIDENT,
        target_area_id=area_id,
        related_entity_type="water_supplies",
        related_entity_id=sid,
    )
    notify_admin(
        title=f"Supply Scheduled: {code} ({area['name'] if area else 'Karachi'})",
        message=f"{user['username']} scheduled {source} on {scheduled_date} at {scheduled_time}.",
        category="SCHEDULE",
        target_area_id=area_id,
        related_entity_type="water_supplies",
        related_entity_id=sid,
    )
    log_audit(user, "SUPPLY_SCHEDULED", "water_supplies", sid, f"Scheduled {code} for area_id={area_id}")
    return sid


def record_actual_supply(
    user: dict[str, Any],
    supply_id: int,
    actual_date: str,
    actual_time: str,
    duration_hours: float,
    expected_coverage: str,
    expected_gallons: int | None,
    notes: str = "",
) -> None:
    """Record authority-reported actual supply. Never auto-marks as RESIDENT CONFIRMED."""
    sup = fetch_one("SELECT * FROM water_supplies WHERE id = :id", {"id": supply_id})
    if not sup:
        return
    execute(
        """UPDATE water_supplies
           SET actual_date = :ad, actual_time = :at, duration_hours = :dur,
               expected_coverage = :cov, expected_gallons = :gal,
               status = 'PENDING VERIFICATION', notes = :notes, updated_at = :t
           WHERE id = :id""",
        {
            "ad": actual_date,
            "at": actual_time,
            "dur": duration_hours,
            "cov": expected_coverage,
            "gal": expected_gallons,
            "notes": notes,
            "t": now_iso(),
            "id": supply_id,
        },
    )
    area = fetch_one("SELECT name FROM areas WHERE id = :id", {"id": sup["area_id"]})
    create_notification(
        title=f"Verify Water Supply: {area['name'] if area else 'Area'}",
        message=(
            f"Authority reported water supply {sup['supply_code']} on {actual_date} at {actual_time}. "
            "This is NOT yet verified. Did water arrive in your area?"
        ),
        category="VERIFICATION",
        target_role=ROLE_RESIDENT,
        target_area_id=sup["area_id"],
        related_entity_type="water_supplies",
        related_entity_id=supply_id,
    )
    notify_admin(
        title=f"Actual Supply Reported: {sup['supply_code']}",
        message=f"{user['username']} reported actual supply in {area['name'] if area else 'Area'} on {actual_date} (awaiting verification).",
        category="VERIFICATION",
        target_area_id=sup["area_id"],
        related_entity_type="water_supplies",
        related_entity_id=supply_id,
    )
    log_audit(
        user,
        "ACTUAL_SUPPLY_REPORTED",
        "water_supplies",
        supply_id,
        f"Reported actual supply {sup['supply_code']} on {actual_date} — set to PENDING VERIFICATION (never auto-verified)",
    )


def update_supply_status_manual(user: dict[str, Any], supply_id: int, new_status: str, notes: str = "") -> None:
    """Officials can update schedule status, but cannot falsely set RESIDENT CONFIRMED."""
    if new_status == "RESIDENT CONFIRMED":
        raise ValueError("RESIDENT CONFIRMED status can only be set by verified resident responses.")
    execute(
        "UPDATE water_supplies SET status = :st, notes = COALESCE(:notes, notes), updated_at = :t WHERE id = :id",
        {"st": new_status, "notes": notes or None, "t": now_iso(), "id": supply_id},
    )
    log_audit(user, "SUPPLY_STATUS_UPDATED", "water_supplies", supply_id, f"Status updated to {new_status}")


def get_verification_stats(supply_id: int) -> dict[str, Any]:
    rows = fetch_all(
        "SELECT response, COUNT(*) AS cnt FROM supply_verifications WHERE supply_id = :sid GROUP BY response",
        {"sid": supply_id},
    )
    counts = {"YES": 0, "NO": 0, "PARTIAL": 0, "NOT SURE": 0}
    for r in rows:
        counts[r["response"]] = int(r["cnt"])
    total_votes = sum(counts.values())

    sup = fetch_one("SELECT area_id FROM water_supplies WHERE id = :sid", {"sid": supply_id})
    registered = 0
    if sup:
        rr = fetch_one(
            "SELECT COUNT(*) AS c FROM users WHERE role = 'resident' AND area_id = :aid AND is_active = :a",
            {"aid": sup["area_id"], "a": True},
        )
        registered = int(rr["c"]) if rr else 0

    pending = max(registered - total_votes, 0)
    return {
        **counts,
        "TOTAL": total_votes,
        "REGISTERED_IN_AREA": registered,
        "PENDING": pending,
        "CONFLICT": (counts["YES"] > 0 and counts["NO"] > 0),
    }


def evaluate_and_update_supply_status(supply_id: int, actor: dict[str, Any] | None = None) -> str:
    """
    Core verification rules:
    - Silence is never confirmation.
    - A single resident cannot confirm an entire neighborhood.
    - Configurable thresholds from system_settings.
    - Conflicting / high NO share automatically marks DISPUTED + creates investigation task + alert.
    """
    sup = fetch_one("SELECT * FROM water_supplies WHERE id = :id", {"id": supply_id})
    if not sup:
        return "UNKNOWN"
    if sup["status"] == "SCHEDULED" or sup["status"] == "CANCELLED":
        return sup["status"]

    stats = get_verification_stats(supply_id)
    min_resp = _get_threshold_int("min_responses_for_verification", DEFAULT_MIN_RESPONSES_FOR_VERIFICATION)
    confirm_ratio = _get_threshold_float("confirm_ratio_threshold", DEFAULT_CONFIRM_RATIO_THRESHOLD)
    dispute_ratio = _get_threshold_float("dispute_ratio_threshold", DEFAULT_DISPUTE_RATIO_THRESHOLD)

    decisive = stats["YES"] + stats["NO"] + stats["PARTIAL"]
    new_status = "PENDING VERIFICATION"

    if decisive == 0:
        new_status = "PENDING VERIFICATION"
    else:
        no_share = stats["NO"] / decisive
        yes_share = stats["YES"] / decisive
        partial_share = stats["PARTIAL"] / decisive

        if (decisive >= 2 and no_share >= dispute_ratio) or (stats["NO"] >= 2 and stats["NO"] >= stats["YES"]):
            new_status = "DISPUTED"
        elif decisive >= min_resp and yes_share >= confirm_ratio:
            new_status = "RESIDENT CONFIRMED"
        elif decisive >= min_resp and (yes_share + partial_share) >= confirm_ratio and partial_share > 0:
            new_status = "PARTIALLY CONFIRMED"
        else:
            new_status = "PENDING VERIFICATION"

    prev_status = sup["status"]
    if new_status != prev_status:
        execute(
            "UPDATE water_supplies SET status = :st, updated_at = :t WHERE id = :id",
            {"st": new_status, "t": now_iso(), "id": supply_id},
        )
        log_audit(
            actor,
            "SUPPLY_VERIFICATION_EVALUATED",
            "water_supplies",
            supply_id,
            f"Status changed {prev_status} -> {new_status} (YES={stats['YES']}, NO={stats['NO']}, PARTIAL={stats['PARTIAL']}, NOT_SURE={stats['NOT SURE']})",
        )

    if new_status == "DISPUTED":
        existing_task = fetch_one(
            "SELECT id FROM investigation_tasks WHERE supply_id = :sid", {"sid": supply_id}
        )
        if not existing_task:
            area = fetch_one("SELECT name FROM areas WHERE id = :id", {"id": sup["area_id"]})
            aname = area["name"] if area else "Unknown Area"
            tid = execute_insert(
                """INSERT INTO investigation_tasks
                   (supply_id, area_id, title, reason, priority, status, assigned_to, alternative_arrangement, resolution_notes, created_at, updated_at)
                   VALUES (:sid, :aid, :title, :reason, 'HIGH', 'OPEN', 'KW&SC Field Inspection Team', :alt, NULL, :t, :t)""",
                {
                    "sid": supply_id,
                    "aid": sup["area_id"],
                    "title": f"Investigate disputed supply {sup['supply_code']} in {aname}",
                    "reason": (
                        f"Disputed resident responses detected: YES={stats['YES']}, NO={stats['NO']}, "
                        f"PARTIAL={stats['PARTIAL']}, PENDING={stats['PENDING']}."
                    ),
                    "alt": (
                        "Consider dispatching subsidized emergency water tankers to affected blocks "
                        "and verifying feeder line pressure / valve timing."
                    ),
                    "t": now_iso(),
                },
            )
            create_notification(
                title=f"DISPUTED Supply Alert: {aname}",
                message=(
                    f"Supply {sup['supply_code']} has conflicting resident reports "
                    f"(NO={stats['NO']}, YES={stats['YES']}, PARTIAL={stats['PARTIAL']}). "
                    f"Investigation task #{tid} created automatically."
                ),
                category="DISPUTE",
                target_role=ROLE_GOV,
                target_area_id=sup["area_id"],
                related_entity_type="water_supplies",
                related_entity_id=supply_id,
            )
            notify_admin(
                title=f"DISPUTED Supply Alert: {aname}",
                message=f"Supply {sup['supply_code']} flagged DISPUTED (NO={stats['NO']}, YES={stats['YES']}). Task #{tid} opened.",
                category="DISPUTE",
                target_area_id=sup["area_id"],
                related_entity_type="water_supplies",
                related_entity_id=supply_id,
            )
    return new_status


def submit_resident_verification(
    user: dict[str, Any],
    supply_id: int,
    response: str,
    comment: str = "",
) -> tuple[bool, str]:
    if response not in {"YES", "NO", "PARTIAL", "NOT SURE"}:
        return False, "Invalid verification response option."

    sup = fetch_one("SELECT * FROM water_supplies WHERE id = :id", {"id": supply_id})
    if not sup:
        return False, "Water supply record not found."
    if sup["status"] == "SCHEDULED":
        return False, "This supply is still scheduled and has not been reported as delivered yet."

    dup = fetch_one(
        "SELECT id FROM supply_verifications WHERE supply_id = :sid AND user_id = :uid",
        {"sid": supply_id, "uid": user["id"]},
    )
    if dup:
        return False, "Duplicate blocked: you have already submitted verification for this supply event."

    execute_insert(
        """INSERT INTO supply_verifications (supply_id, user_id, response, comment, created_at)
           VALUES (:sid, :uid, :resp, :cmt, :t)""",
        {"sid": supply_id, "uid": user["id"], "resp": response, "cmt": comment.strip() or None, "t": now_iso()},
    )
    log_audit(
        user,
        "VERIFICATION_SUBMITTED",
        "supply_verifications",
        supply_id,
        f"Resident voted {response} for {sup['supply_code']}",
    )
    notify_admin(
        title=f"Resident Vote ({response}): {sup['supply_code']}",
        message=f"{user['username']} voted {response} for supply {sup['supply_code']}. {comment.strip()}".strip(),
        category="VERIFICATION",
        target_area_id=sup["area_id"],
        related_entity_type="water_supplies",
        related_entity_id=supply_id,
    )
    new_status = evaluate_and_update_supply_status(supply_id, actor=user)
    return True, f"Thank you! Your response ({response}) was recorded. Current supply status: {new_status}."


def get_supplies_with_stats(area_id: int | None = None, status: str | None = None) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: dict[str, Any] = {}
    if area_id is not None:
        clauses.append("ws.area_id = :aid")
        params["aid"] = area_id
    if status and status != "ALL":
        clauses.append("ws.status = :st")
        params["st"] = status
    where = " AND ".join(clauses)
    rows = fetch_all(
        f"""SELECT ws.*, a.name AS area_name, a.district, a.latitude, a.longitude,
                   n.name AS neighborhood_name
            FROM water_supplies ws
            JOIN areas a ON a.id = ws.area_id
            LEFT JOIN neighborhoods n ON n.id = ws.neighborhood_id
            WHERE {where}
            ORDER BY ws.updated_at DESC, ws.id DESC""",
        params,
    )
    for r in rows:
        r["stats"] = get_verification_stats(r["id"])
    return rows


def get_investigation_tasks(status: str | None = None) -> list[dict[str, Any]]:
    if status and status != "ALL":
        return fetch_all(
            """SELECT it.*, a.name AS area_name, ws.supply_code
               FROM investigation_tasks it
               JOIN areas a ON a.id = it.area_id
               JOIN water_supplies ws ON ws.id = it.supply_id
               WHERE it.status = :st
               ORDER BY it.id DESC""",
            {"st": status},
        )
    return fetch_all(
        """SELECT it.*, a.name AS area_name, ws.supply_code
           FROM investigation_tasks it
           JOIN areas a ON a.id = it.area_id
           JOIN water_supplies ws ON ws.id = it.supply_id
           ORDER BY it.id DESC"""
    )


def update_investigation_task(
    user: dict[str, Any],
    task_id: int,
    status: str,
    assigned_to: str,
    alternative_arrangement: str,
    resolution_notes: str,
) -> None:
    execute(
        """UPDATE investigation_tasks
           SET status = :st, assigned_to = :at, alternative_arrangement = :alt,
               resolution_notes = :rn, updated_at = :t
           WHERE id = :id""",
        {
            "st": status,
            "at": assigned_to,
            "alt": alternative_arrangement,
            "rn": resolution_notes,
            "t": now_iso(),
            "id": task_id,
        },
    )
    log_audit(user, "INVESTIGATION_UPDATED", "investigation_tasks", task_id, f"Status={status}")


def get_user_verified_supply_ids(user_id: int) -> set[int]:
    rows = fetch_all("SELECT supply_id FROM supply_verifications WHERE user_id = :uid", {"uid": user_id})
    return {int(r["supply_id"]) for r in rows}
