"""Drainage, nala maintenance, and monsoon preparedness service."""
from __future__ import annotations

from typing import Any

from database.db import execute, execute_insert, fetch_all
from services.auth import log_audit, notify_admin, now_iso


def get_drainage_tasks(area_id: int | None = None) -> list[dict[str, Any]]:
    if area_id is not None:
        return fetch_all(
            """SELECT d.*, a.name AS area_name, a.district, a.latitude, a.longitude
               FROM drainage_tasks d JOIN areas a ON a.id = d.area_id
               WHERE d.area_id = :aid ORDER BY d.id DESC""",
            {"aid": area_id},
        )
    return fetch_all(
        """SELECT d.*, a.name AS area_name, a.district, a.latitude, a.longitude
           FROM drainage_tasks d JOIN areas a ON a.id = d.area_id
           ORDER BY d.id DESC"""
    )


def add_drainage_task(
    user: dict[str, Any],
    area_id: int,
    nala_name: str,
    task_type: str,
    priority: str,
    scheduled_date: str,
    assigned_team: str,
    notes: str = "",
) -> int:
    ts = now_iso()
    did = execute_insert(
        """INSERT INTO drainage_tasks
           (area_id, nala_or_drain_name, task_type, status, priority, scheduled_date, completed_date,
            assigned_team, monsoon_ready, notes, is_demo, created_at, updated_at)
           VALUES (:aid, :dn, :tt, 'SCHEDULED', :pr, :sd, NULL, :at, :mr, :notes, :demo, :t, :t)""",
        {
            "aid": area_id, "dn": nala_name.strip(), "tt": task_type.strip(),
            "pr": priority, "sd": scheduled_date, "at": assigned_team.strip(),
            "mr": False, "notes": notes.strip(), "demo": False, "t": ts,
        },
    )
    assert did is not None
    notify_admin(
        title=f"Drainage Task Created: {nala_name}",
        message=f"{user['username']} added '{task_type}' (Priority: {priority}).",
        category="DRAINAGE",
        target_area_id=area_id,
        related_entity_type="drainage_tasks",
        related_entity_id=did,
    )
    log_audit(user, "DRAINAGE_TASK_ADDED", "drainage_tasks", did, f"{nala_name} ({task_type})")
    return did


def update_drainage_task(user: dict[str, Any], task_id: int, status: str, monsoon_ready: bool, notes: str = "") -> None:
    completed_date = now_iso()[:10] if status == "COMPLETED" else None
    execute(
        """UPDATE drainage_tasks
           SET status = :st, monsoon_ready = :mr, completed_date = COALESCE(:cd, completed_date),
               notes = :notes, updated_at = :t
           WHERE id = :id""",
        {"st": status, "mr": monsoon_ready, "cd": completed_date, "notes": notes, "t": now_iso(), "id": task_id},
    )
    log_audit(user, "DRAINAGE_TASK_UPDATED", "drainage_tasks", task_id, f"status={status}, monsoon_ready={monsoon_ready}")


def get_monsoon_checklist() -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT m.*, a.name AS area_name FROM monsoon_checklist m
           JOIN areas a ON a.id = m.area_id ORDER BY m.is_completed ASC, m.id DESC"""
    )


def toggle_monsoon_item(user: dict[str, Any], item_id: int, is_completed: bool) -> None:
    execute(
        "UPDATE monsoon_checklist SET is_completed = :c, updated_by = :u, updated_at = :t WHERE id = :id",
        {"c": is_completed, "u": user["username"], "t": now_iso(), "id": item_id},
    )
    log_audit(user, "MONSOON_ITEM_TOGGLED", "monsoon_checklist", item_id, f"completed={is_completed}")


def add_monsoon_item(user: dict[str, Any], area_id: int, item_name: str, category: str, responsible_unit: str) -> int:
    mid = execute_insert(
        """INSERT INTO monsoon_checklist (area_id, item_name, category, is_completed, responsible_unit, updated_by, updated_at)
           VALUES (:aid, :item, :cat, :done, :ru, :u, :t)""",
        {"aid": area_id, "item": item_name.strip(), "cat": category, "done": False, "ru": responsible_unit.strip(), "u": user["username"], "t": now_iso()},
    )
    assert mid is not None
    log_audit(user, "MONSOON_ITEM_ADDED", "monsoon_checklist", mid, item_name)
    return mid
