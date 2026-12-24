"""Authentication, password hashing (PBKDF2-HMAC-SHA256), RBAC, and audit logging."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
from datetime import datetime, timezone
from typing import Any

from config.settings import ROLE_ADMIN, ROLE_AGRI, ROLE_GOV, ROLE_RESIDENT, ROLE_TANKER
from database.db import execute_insert, fetch_all, fetch_one


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt_hex = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return dk.hex(), salt_hex


def verify_password(password: str, stored_hash: str, salt_hex: str) -> bool:
    candidate, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(candidate, stored_hash)


def log_audit(
    user: dict[str, Any] | None,
    action: str,
    entity_type: str = "",
    entity_id: Any = "",
    details: str = "",
) -> None:
    execute_insert(
        """INSERT INTO audit_logs (user_id, username, role, action, entity_type, entity_id, details, created_at)
           VALUES (:uid, :uname, :role, :action, :etype, :eid, :details, :t)""",
        {
            "uid": user.get("id") if user else None,
            "uname": user.get("username") if user else "anonymous",
            "role": user.get("role") if user else "anonymous",
            "action": action,
            "etype": entity_type,
            "eid": str(entity_id) if entity_id is not None else "",
            "details": details,
            "t": now_iso(),
        },
    )


def create_notification(
    title: str,
    message: str,
    category: str = "GENERAL",
    target_user_id: int | None = None,
    target_role: str | None = None,
    target_area_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> None:
    execute_insert(
        """INSERT INTO notifications
           (target_user_id, target_role, target_area_id, title, message, category,
            related_entity_type, related_entity_id, is_read, created_at)
           VALUES (:uid, :role, :aid, :title, :msg, :cat, :ret, :reid, :read, :t)""",
        {
            "uid": target_user_id,
            "role": target_role,
            "aid": target_area_id,
            "title": title,
            "msg": message,
            "cat": category,
            "ret": related_entity_type,
            "reid": related_entity_id,
            "read": False,
            "t": now_iso(),
        },
    )


def notify_admin(
    title: str,
    message: str,
    category: str = "SYSTEM_EVENT",
    target_area_id: int | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
) -> None:
    """Ensure Super Admin receives a live notification for every major platform event."""
    create_notification(
        title=title,
        message=message,
        category=category,
        target_user_id=None,
        target_role=ROLE_ADMIN,
        target_area_id=target_area_id,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )


def validate_registration(username: str, email: str, password: str, full_name: str) -> str | None:
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,32}", username.strip()):
        return "Username must be 3–32 characters (letters, digits, _, ., -)."
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        return "Please enter a valid email address."
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not full_name.strip():
        return "Full name is required."
    return None


def count_approved_admins() -> int:
    row = fetch_one(
        "SELECT COUNT(*) AS c FROM users WHERE role = :r AND is_active = :a AND is_approved = :p",
        {"r": ROLE_ADMIN, "a": True, "p": True},
    )
    return int(row["c"]) if row else 0


def register_user(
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
    allowed_roles = {ROLE_RESIDENT, ROLE_TANKER, ROLE_AGRI, ROLE_GOV, ROLE_ADMIN}
    if role not in allowed_roles:
        return False, "Invalid role selected."

    err = validate_registration(username, email, password, full_name)
    if err:
        return False, err

    setting = fetch_one("SELECT value FROM system_settings WHERE key = 'allow_public_registration'")
    if setting and setting["value"].lower() != "true":
        return False, "Public registration is currently disabled by administrator."

    uname = username.strip().lower()
    mail = email.strip().lower()
    if fetch_one("SELECT id FROM users WHERE LOWER(username) = :u OR LOWER(email) = :e", {"u": uname, "e": mail}):
        return False, "An account with that username or email already exists."

    # Enforce approval gate: if an active approved Admin already exists,
    # any new Super Admin (or KW&SC Government) registration MUST wait for approval.
    existing_admins = count_approved_admins()
    needs_approval = False
    if role == ROLE_ADMIN and existing_admins > 0:
        needs_approval = True
    elif role == ROLE_GOV and existing_admins > 0:
        needs_approval = True

    pw_hash, salt = hash_password(password)
    uid = execute_insert(
        """INSERT INTO users (username, email, full_name, password_hash, salt, role, area_id, neighborhood_id,
                              phone, organization, is_active, is_approved, created_at)
           VALUES (:u, :e, :fn, :ph, :s, :r, :aid, :hid, :p, :org, :act, :app, :t)""",
        {
            "u": uname,
            "e": mail,
            "fn": full_name.strip(),
            "ph": pw_hash,
            "s": salt,
            "r": role,
            "aid": area_id,
            "hid": neighborhood_id,
            "p": phone.strip() or None,
            "org": organization.strip() or None,
            "act": True,
            "app": (not needs_approval),
            "t": now_iso(),
        },
    )

    # Auto-create tanker provider profile for tanker owners
    if role == ROLE_TANKER and uid is not None:
        execute_insert(
            """INSERT INTO tanker_providers (owner_user_id, business_name, phone, registration_no, is_verified, is_active, created_at)
               VALUES (:uid, :bn, :p, :reg, :ver, :act, :t)""",
            {
                "uid": uid,
                "bn": organization.strip() or f"{full_name.strip()} Water Tankers",
                "p": phone.strip() or None,
                "reg": None,
                "ver": False,
                "act": True,
                "t": now_iso(),
            },
        )

    if needs_approval:
        notify_admin(
            title=f"APPROVAL REQUIRED: {role.upper()} Request ({uname})",
            message=(
                f"{full_name.strip()} ({mail}) requested '{role}' access. "
                "Account is BLOCKED from login until you approve it in Admin Approvals."
            ),
            category="ADMIN_APPROVAL",
            target_area_id=area_id,
            related_entity_type="users",
            related_entity_id=uid,
        )
        log_audit(
            {"id": uid, "username": uname, "role": role},
            "APPROVAL_REQUEST_SUBMITTED",
            "users",
            uid,
            f"Requested {role} access — blocked pending existing Super Admin approval",
        )
        return True, (
            f"Request submitted for **{role}** role. Because an existing Super Administrator already exists, "
            "your account is **LOCKED (Pending Approval)** and you cannot sign in until an existing Admin approves it."
        )

    notify_admin(
        title=f"New Account Registered: {uname}",
        message=f"{full_name.strip()} registered as '{role}' ({mail}).",
        category="USER_EVENT",
        target_area_id=area_id,
        related_entity_type="users",
        related_entity_id=uid,
    )
    log_audit(
        {"id": uid, "username": uname, "role": role},
        "USER_REGISTERED",
        "users",
        uid,
        f"New {role} registered",
    )
    return True, "Account created successfully. You can now sign in."


def authenticate_user(username_or_email: str, password: str) -> tuple[dict[str, Any] | None, str]:
    ident = username_or_email.strip().lower()
    if not ident or not password:
        return None, "Please enter both username/email and password."

    user = fetch_one(
        """SELECT u.*, a.name AS area_name, n.name AS neighborhood_name
           FROM users u
           LEFT JOIN areas a ON a.id = u.area_id
           LEFT JOIN neighborhoods n ON n.id = u.neighborhood_id
           WHERE LOWER(u.username) = :i OR LOWER(u.email) = :i""",
        {"i": ident},
    )
    if not user:
        return None, "Invalid credentials."
    if not user["is_active"]:
        return None, "This account has been deactivated. Contact the administrator."
    if not user["is_approved"]:
        return None, (
            f"Access denied: your '{user['role']}' account request is pending approval "
            "from the existing Super Administrator. You cannot sign in until approved."
        )
    if not verify_password(password, user["password_hash"], user["salt"]):
        return None, "Invalid credentials."

    safe_user = {k: v for k, v in user.items() if k not in {"password_hash", "salt"}}
    log_audit(safe_user, "USER_LOGIN", "users", safe_user["id"], "Successful sign-in")
    return safe_user, "OK"


def has_role(user: dict[str, Any] | None, allowed_roles: list[str] | set[str]) -> bool:
    if not user:
        return False
    return user.get("role") in allowed_roles or user.get("role") == ROLE_ADMIN


def get_user_notifications(user: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT * FROM notifications
           WHERE (target_user_id = :uid)
              OR (target_role = :role AND (target_area_id IS NULL OR target_area_id = :aid))
              OR (target_user_id IS NULL AND target_role IS NULL AND (target_area_id IS NULL OR target_area_id = :aid))
           ORDER BY id DESC
           LIMIT :lim""",
        {"uid": user["id"], "role": user["role"], "aid": user.get("area_id"), "lim": limit},
    )
