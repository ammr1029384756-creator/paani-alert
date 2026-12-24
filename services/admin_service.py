"""Super Administrator service: users, locations, providers, settings, audit logs."""
from __future__ import annotations

from typing import Any

from database.db import execute, execute_insert, fetch_all, fetch_one
from services.auth import create_notification, hash_password, log_audit, now_iso


def get_all_users() -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT u.id, u.username, u.email, u.full_name, u.role, u.phone, u.organization,
                  u.is_active, u.is_approved, u.created_at, a.name AS area_name, n.name AS neighborhood_name
           FROM users u
           LEFT JOIN areas a ON a.id = u.area_id
           LEFT JOIN neighborhoods n ON n.id = u.neighborhood_id
           ORDER BY u.id ASC"""
    )


def get_all_users_detailed() -> list[dict[str, Any]]:
    """Every account with full details and live activity counts across all modules."""
    return fetch_all(
        """SELECT u.id, u.username, u.email, u.full_name, u.role, u.phone, u.organization,
                  u.is_active, u.is_approved, u.created_at,
                  a.name AS area_name, n.name AS neighborhood_name,
                  (SELECT COUNT(*) FROM complaints c WHERE c.user_id = u.id) AS complaints_count,
                  (SELECT COUNT(*) FROM supply_verifications sv WHERE sv.user_id = u.id) AS verifications_count,
                  (SELECT COUNT(*) FROM tanker_bookings b WHERE b.resident_user_id = u.id) AS bookings_count,
                  (SELECT COUNT(*) FROM tanker_providers tp WHERE tp.owner_user_id = u.id) AS provider_profiles,
                  (SELECT COUNT(*) FROM agriculture_locations al WHERE al.owner_user_id = u.id) AS agri_locations_count
           FROM users u
           LEFT JOIN areas a ON a.id = u.area_id
           LEFT JOIN neighborhoods n ON n.id = u.neighborhood_id
           ORDER BY u.id ASC"""
    )


def admin_create_user(
    actor: dict[str, Any],
    username: str,
    email: str,
    full_name: str,
    password: str,
    role: str,
    area_id: int | None = None,
    neighborhood_id: int | None = None,
    phone: str = "",
    organization: str = "",
) -> tuple[bool, str]:
    """Allow Super Admin to create an account for ANY role (including government & super_admin)."""
    uname = username.strip().lower()
    mail = email.strip().lower()
    if len(uname) < 3 or len(password) < 8 or not full_name.strip() or "@" not in mail:
        return False, "Provide valid username (3+ chars), email, full name, and password (8+ chars)."
    if fetch_one("SELECT id FROM users WHERE LOWER(username) = :u OR LOWER(email) = :e", {"u": uname, "e": mail}):
        return False, "Username or email already exists."

    pw_hash, salt = hash_password(password)
    uid = execute_insert(
        """INSERT INTO users (username, email, full_name, password_hash, salt, role, area_id, neighborhood_id,
                              phone, organization, is_active, is_approved, created_at)
           VALUES (:u, :e, :fn, :ph, :s, :r, :aid, :hid, :p, :org, :act, :app, :t)""",
        {
            "u": uname, "e": mail, "fn": full_name.strip(), "ph": pw_hash, "s": salt, "r": role,
            "aid": area_id, "hid": neighborhood_id, "p": phone.strip() or None,
            "org": organization.strip() or None, "act": True, "app": True, "t": now_iso(),
        },
    )
    if role == "tanker_owner" and uid is not None:
        execute_insert(
            """INSERT INTO tanker_providers (owner_user_id, business_name, phone, registration_no, is_verified, is_active, created_at)
               VALUES (:uid, :bn, :p, NULL, :v, :a, :t)""",
            {"uid": uid, "bn": organization.strip() or f"{full_name.strip()} Water Tankers", "p": phone.strip() or None, "v": True, "a": True, "t": now_iso()},
        )
    log_audit(actor, "USER_CREATED_BY_ADMIN", "users", uid, f"Created {uname} with role={role}")
    return True, f"Account '{uname}' ({role}) created successfully."


def admin_reset_password(actor: dict[str, Any], target_user_id: int, new_password: str) -> tuple[bool, str]:
    if len(new_password) < 8:
        return False, "New password must be at least 8 characters long."
    pw_hash, salt = hash_password(new_password)
    execute(
        "UPDATE users SET password_hash = :ph, salt = :s WHERE id = :id",
        {"ph": pw_hash, "s": salt, "id": target_user_id},
    )
    log_audit(actor, "USER_PASSWORD_RESET", "users", target_user_id, "Password reset by Super Admin")
    return True, "Password updated successfully."


def get_all_notifications(
    category: str | None = None,
    unread_only: bool = False,
    limit: int = 300,
) -> list[dict[str, Any]]:
    """Return EVERY notification across all users, roles, and Karachi areas."""
    clauses = ["1=1"]
    params: dict[str, Any] = {"lim": limit}
    if category and category != "ALL":
        clauses.append("n.category = :cat")
        params["cat"] = category
    if unread_only:
        clauses.append("n.is_read = :r")
        params["r"] = False
    return fetch_all(
        f"""SELECT n.*, u.username AS target_username, u.full_name AS target_full_name,
                   a.name AS target_area_name
            FROM notifications n
            LEFT JOIN users u ON u.id = n.target_user_id
            LEFT JOIN areas a ON a.id = n.target_area_id
            WHERE {' AND '.join(clauses)}
            ORDER BY n.id DESC
            LIMIT :lim""",
        params,
    )


def mark_notification_read(actor: dict[str, Any], notif_id: int, is_read: bool = True) -> None:
    execute("UPDATE notifications SET is_read = :r WHERE id = :id", {"r": is_read, "id": notif_id})
    log_audit(actor, "NOTIFICATION_READ_TOGGLED", "notifications", notif_id, f"is_read={is_read}")


def mark_all_notifications_read(actor: dict[str, Any]) -> None:
    execute("UPDATE notifications SET is_read = :r WHERE is_read = :old", {"r": True, "old": False})
    log_audit(actor, "ALL_NOTIFICATIONS_MARKED_READ", "notifications", "ALL", "Cleared unread queue")


def broadcast_notification(
    actor: dict[str, Any],
    title: str,
    message: str,
    category: str = "SYSTEM_ALERT",
    target_role: str | None = None,
    target_area_id: int | None = None,
) -> None:
    create_notification(
        title=title.strip(),
        message=message.strip(),
        category=category,
        target_user_id=None,
        target_role=target_role,
        target_area_id=target_area_id,
        related_entity_type="broadcast",
        related_entity_id=None,
    )
    log_audit(
        actor,
        "BROADCAST_NOTIFICATION_SENT",
        "notifications",
        target_role or "ALL_ROLES",
        f"title={title.strip()} | area_id={target_area_id}",
    )


def get_all_tankers_detailed() -> list[dict[str, Any]]:
    """Every tanker in the system with provider info, resolved service area names, and booking count."""
    areas = fetch_all("SELECT id, name FROM areas")
    area_name_map = {str(a["id"]): a["name"] for a in areas}
    rows = fetch_all(
        """SELECT t.*, tp.business_name, tp.phone AS provider_phone, tp.registration_no,
                  tp.is_verified AS provider_verified, tp.is_active AS provider_active,
                  u.username AS owner_username,
                  (SELECT COUNT(*) FROM tanker_bookings b WHERE b.tanker_id = t.id) AS total_bookings
           FROM tankers t
           JOIN tanker_providers tp ON tp.id = t.provider_id
           LEFT JOIN users u ON u.id = tp.owner_user_id
           ORDER BY t.id DESC"""
    )
    for r in rows:
        raw_ids = [x.strip() for x in (r.get("service_area_ids") or "").split(",") if x.strip()]
        if not raw_ids or len(raw_ids) >= len(area_name_map):
            r["service_areas_label"] = "All Karachi Areas"
        else:
            r["service_areas_label"] = ", ".join(area_name_map.get(i, i) for i in raw_ids)
    return rows


def get_all_verification_votes(limit: int = 300) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT sv.id, sv.response, sv.comment, sv.created_at,
                  ws.supply_code, ws.status AS supply_status,
                  a.name AS area_name, n.name AS neighborhood_name,
                  u.username, u.full_name, u.phone
           FROM supply_verifications sv
           JOIN water_supplies ws ON ws.id = sv.supply_id
           JOIN areas a ON a.id = ws.area_id
           LEFT JOIN neighborhoods n ON n.id = ws.neighborhood_id
           JOIN users u ON u.id = sv.user_id
           ORDER BY sv.id DESC
           LIMIT :lim""",
        {"lim": limit},
    )


def get_all_flood_risk_logs(limit: int = 200) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT f.*, a.name AS area_name
           FROM flood_risk_logs f
           JOIN areas a ON a.id = f.area_id
           ORDER BY f.id DESC
           LIMIT :lim""",
        {"lim": limit},
    )


def get_pending_approval_users() -> list[dict[str, Any]]:
    """Return accounts waiting for existing Super Admin approval (e.g., new Admin / KW&SC requests)."""
    return fetch_all(
        """SELECT u.id, u.username, u.email, u.full_name, u.role, u.phone, u.organization,
                  u.is_active, u.is_approved, u.created_at, a.name AS area_name
           FROM users u
           LEFT JOIN areas a ON a.id = u.area_id
           WHERE u.is_approved = :app AND u.is_active = :act
           ORDER BY u.id DESC""",
        {"app": False, "act": True},
    )


def approve_pending_user(actor: dict[str, Any], target_user_id: int) -> tuple[bool, str]:
    target = fetch_one("SELECT id, username, role FROM users WHERE id = :id", {"id": target_user_id})
    if not target:
        return False, "User not found."
    execute(
        "UPDATE users SET is_approved = :app, is_active = :act WHERE id = :id",
        {"app": True, "act": True, "id": target_user_id},
    )
    create_notification(
        title=f"Account Approved: {target['role'].upper()}",
        message=f"Your request for '{target['role']}' access was approved by {actor['username']}. You can now sign in.",
        category="ADMIN_APPROVAL",
        target_user_id=target_user_id,
        related_entity_type="users",
        related_entity_id=target_user_id,
    )
    log_audit(actor, "ADMIN_REQUEST_APPROVED", "users", target_user_id, f"Approved {target['username']} as {target['role']}")
    return True, f"Approved '{target['username']}' as **{target['role']}**."


def reject_pending_user(actor: dict[str, Any], target_user_id: int) -> tuple[bool, str]:
    target = fetch_one("SELECT id, username, role FROM users WHERE id = :id", {"id": target_user_id})
    if not target:
        return False, "User not found."
    execute(
        "UPDATE users SET is_approved = :app, is_active = :act WHERE id = :id",
        {"app": False, "act": False, "id": target_user_id},
    )
    log_audit(actor, "ADMIN_REQUEST_REJECTED", "users", target_user_id, f"Rejected {target['username']} request for {target['role']}")
    return True, f"Rejected '{target['username']}' request."


def update_user_role_status(user: dict[str, Any], target_user_id: int, role: str, is_active: bool, is_approved: bool) -> None:
    execute(
        "UPDATE users SET role = :r, is_active = :act, is_approved = :app WHERE id = :id",
        {"r": role, "act": is_active, "app": is_approved, "id": target_user_id},
    )
    log_audit(user, "USER_ADMIN_UPDATED", "users", target_user_id, f"role={role}, active={is_active}, approved={is_approved}")


def add_area(
    user: dict[str, Any],
    city: str,
    name: str,
    district: str,
    lat: float,
    lon: float,
    pop_est: int,
    flood_risk: str,
    is_rural: bool = False,
) -> int:
    aid = execute_insert(
        """INSERT INTO areas (city, name, district, latitude, longitude, coord_note, population_estimate,
                              flood_baseline_risk, is_rural, is_active, created_at)
           VALUES (:city, :name, :dist, :lat, :lon, 'Admin-configured approximate centroid', :pop, :fr, :rural, :act, :t)""",
        {"city": city.strip(), "name": name.strip(), "dist": district.strip(), "lat": lat, "lon": lon, "pop": pop_est, "fr": flood_risk, "rural": is_rural, "act": True, "t": now_iso()},
    )
    assert aid is not None
    log_audit(user, "AREA_ADDED", "areas", aid, f"{name}, {city}")
    return aid


def toggle_area_active(user: dict[str, Any], area_id: int, is_active: bool) -> None:
    execute("UPDATE areas SET is_active = :a WHERE id = :id", {"a": is_active, "id": area_id})
    log_audit(user, "AREA_TOGGLED", "areas", area_id, f"is_active={is_active}")


def add_neighborhood(user: dict[str, Any], area_id: int, name: str) -> int:
    hid = execute_insert(
        "INSERT INTO neighborhoods (area_id, name, is_active) VALUES (:aid, :name, :a)",
        {"aid": area_id, "name": name.strip(), "a": True},
    )
    assert hid is not None
    log_audit(user, "NEIGHBORHOOD_ADDED", "neighborhoods", hid, f"{name} (area_id={area_id})")
    return hid


def get_all_providers() -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT tp.*, u.username, u.full_name,
                  (SELECT COUNT(*) FROM tankers t WHERE t.provider_id = tp.id) AS tanker_count
           FROM tanker_providers tp
           LEFT JOIN users u ON u.id = tp.owner_user_id
           ORDER BY tp.id DESC"""
    )


def update_provider_status(user: dict[str, Any], provider_id: int, is_verified: bool, is_active: bool) -> None:
    execute(
        "UPDATE tanker_providers SET is_verified = :v, is_active = :a WHERE id = :id",
        {"v": is_verified, "a": is_active, "id": provider_id},
    )
    log_audit(user, "PROVIDER_ADMIN_UPDATED", "tanker_providers", provider_id, f"verified={is_verified}, active={is_active}")


def get_system_settings() -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM system_settings ORDER BY key ASC")


def update_system_setting(user: dict[str, Any], key: str, value: str) -> None:
    execute(
        "UPDATE system_settings SET value = :v, updated_by = :u, updated_at = :t WHERE key = :k",
        {"v": value, "u": user["username"], "t": now_iso(), "k": key},
    )
    log_audit(user, "SETTING_UPDATED", "system_settings", key, f"value={value}")


def get_audit_logs(limit: int = 200) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM audit_logs ORDER BY id DESC LIMIT :lim", {"lim": limit})
