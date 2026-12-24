"""Complaints, leakage, flooding, photo upload handling & suspicious report detection."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from config.settings import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_MB, UPLOAD_DIR
from database.db import execute, execute_insert, fetch_all, fetch_one
from services.auth import create_notification, log_audit, notify_admin, now_iso


def save_uploaded_photo(uploaded_file: Any) -> tuple[str | None, bytes | None, str | None]:
    """Validate and safely store an uploaded complaint photograph."""
    if uploaded_file is None:
        return None, None, None
    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return None, None, f"Unsupported file type {ext}. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}"
    raw = uploaded_file.getvalue()
    if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
        return None, None, f"File exceeds {MAX_UPLOAD_MB} MB limit."
    safe_name = f"{uuid.uuid4().hex}{ext}"
    dest = UPLOAD_DIR / safe_name
    dest.write_bytes(raw)
    return str(dest), raw, None


def _detect_suspicious(user_id: int | None, area_id: int, title: str, description: str) -> tuple[bool, str | None]:
    """Simple anti-spam / duplicate heuristic flagging suspicious reports for admin review."""
    if user_id is None:
        return False, None
    recent_same = fetch_one(
        """SELECT id, ticket_code FROM complaints
           WHERE user_id = :uid AND area_id = :aid AND LOWER(title) = LOWER(:title)
           LIMIT 1""",
        {"uid": user_id, "aid": area_id, "title": title.strip()},
    )
    if recent_same:
        return True, f"Identical title matches existing ticket {recent_same['ticket_code']} by same user."
    if len(description.strip()) < 10:
        return True, "Very brief description flagged for manual verification."
    return False, None


def submit_complaint(
    user: dict[str, Any],
    area_id: int,
    neighborhood_id: int | None,
    complaint_type: str,
    severity: str,
    title: str,
    description: str,
    photo_path: str | None = None,
    ai_vision_summary: str | None = None,
) -> tuple[int, str, bool]:
    code = f"CMP-{uuid.uuid4().hex[:6].upper()}"
    flagged, reason = _detect_suspicious(user["id"], area_id, title, description)
    status = "FLAGGED SUSPICIOUS" if flagged else "OPEN"
    ts = now_iso()
    cid = execute_insert(
        """INSERT INTO complaints
           (ticket_code, user_id, area_id, neighborhood_id, complaint_type, severity, title, description,
            photo_path, ai_vision_summary, status, suspicious_flag, suspicious_reason, assigned_notes, is_demo, created_at, updated_at)
           VALUES (:code, :uid, :aid, :hid, :ctype, :sev, :title, :desc, :pp, :ai, :st, :flag, :sr, NULL, :demo, :t, :t)""",
        {
            "code": code,
            "uid": user["id"],
            "aid": area_id,
            "hid": neighborhood_id,
            "ctype": complaint_type,
            "sev": severity,
            "title": title.strip(),
            "desc": description.strip(),
            "pp": photo_path,
            "ai": ai_vision_summary,
            "st": status,
            "flag": flagged,
            "sr": reason,
            "demo": False,
            "t": ts,
        },
    )
    assert cid is not None
    area = fetch_one("SELECT name FROM areas WHERE id = :id", {"id": area_id})
    create_notification(
        title=f"New {complaint_type} Report ({code})",
        message=f"{area['name'] if area else 'Karachi'} — Severity: {severity}. {title.strip()}",
        category="COMPLAINT",
        target_role="government",
        target_area_id=area_id,
        related_entity_type="complaints",
        related_entity_id=cid,
    )
    notify_admin(
        title=f"New {complaint_type} ({code}){' [SUSPICIOUS]' if flagged else ''}",
        message=f"{user['username']} in {area['name'] if area else 'Karachi'} ({severity}): {title.strip()}",
        category="COMPLAINT",
        target_area_id=area_id,
        related_entity_type="complaints",
        related_entity_id=cid,
    )
    log_audit(user, "COMPLAINT_SUBMITTED", "complaints", cid, f"{code} ({complaint_type}, flagged={flagged})")
    return cid, code, flagged


def get_complaints(
    area_id: int | None = None,
    complaint_type: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    suspicious_only: bool = False,
) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: dict[str, Any] = {}
    if area_id is not None:
        clauses.append("c.area_id = :aid")
        params["aid"] = area_id
    if complaint_type and complaint_type != "ALL":
        clauses.append("c.complaint_type = :ct")
        params["ct"] = complaint_type
    if status and status != "ALL":
        clauses.append("c.status = :st")
        params["st"] = status
    if user_id is not None:
        clauses.append("c.user_id = :uid")
        params["uid"] = user_id
    if suspicious_only:
        clauses.append("c.suspicious_flag = :sf")
        params["sf"] = True
    where = " AND ".join(clauses)
    return fetch_all(
        f"""SELECT c.*, a.name AS area_name, a.latitude, a.longitude,
                   n.name AS neighborhood_name, u.full_name AS reporter_name
            FROM complaints c
            JOIN areas a ON a.id = c.area_id
            LEFT JOIN neighborhoods n ON n.id = c.neighborhood_id
            LEFT JOIN users u ON u.id = c.user_id
            WHERE {where}
            ORDER BY c.id DESC""",
        params,
    )


def update_complaint_status(
    user: dict[str, Any],
    complaint_id: int,
    status: str,
    assigned_notes: str = "",
    clear_suspicious: bool = False,
) -> None:
    if clear_suspicious:
        execute(
            """UPDATE complaints
               SET status = :st, assigned_notes = :notes, suspicious_flag = :sf,
                   suspicious_reason = NULL, updated_at = :t
               WHERE id = :id""",
            {"st": status, "notes": assigned_notes, "sf": False, "t": now_iso(), "id": complaint_id},
        )
    else:
        execute(
            """UPDATE complaints
               SET status = :st, assigned_notes = :notes, updated_at = :t
               WHERE id = :id""",
            {"st": status, "notes": assigned_notes, "t": now_iso(), "id": complaint_id},
        )
    log_audit(user, "COMPLAINT_UPDATED", "complaints", complaint_id, f"Status={status}")
