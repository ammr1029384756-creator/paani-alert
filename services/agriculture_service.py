"""Agriculture & rural water management service."""
from __future__ import annotations

from typing import Any

from database.db import execute, execute_insert, fetch_all
from services.auth import log_audit, notify_admin, now_iso


def get_agri_locations(owner_user_id: int | None = None) -> list[dict[str, Any]]:
    if owner_user_id is not None:
        return fetch_all(
            "SELECT * FROM agriculture_locations WHERE owner_user_id = :uid AND is_active = :a ORDER BY id DESC",
            {"uid": owner_user_id, "a": True},
        )
    return fetch_all("SELECT * FROM agriculture_locations WHERE is_active = :a ORDER BY id DESC", {"a": True})


def add_agri_location(
    user: dict[str, Any],
    village_name: str,
    district: str,
    province: str,
    canal_or_source: str,
    area_acres: float,
    primary_crop: str,
    latitude: float | None = None,
    longitude: float | None = None,
) -> int:
    lid = execute_insert(
        """INSERT INTO agriculture_locations
           (owner_user_id, village_name, district, province, canal_or_source, area_acres,
            primary_crop, latitude, longitude, is_active, created_at)
           VALUES (:uid, :vn, :dist, :prov, :src, :acres, :crop, :lat, :lon, :act, :t)""",
        {
            "uid": user["id"],
            "vn": village_name.strip(),
            "dist": district.strip(),
            "prov": province.strip(),
            "src": canal_or_source.strip(),
            "acres": area_acres,
            "crop": primary_crop.strip(),
            "lat": latitude,
            "lon": longitude,
            "act": True,
            "t": now_iso(),
        },
    )
    assert lid is not None
    log_audit(user, "AGRI_LOCATION_ADDED", "agriculture_locations", lid, f"{village_name} ({primary_crop})")
    return lid


def get_irrigation_schedules(owner_user_id: int | None = None) -> list[dict[str, Any]]:
    if owner_user_id is not None:
        return fetch_all(
            """SELECT s.*, l.village_name, l.district, l.primary_crop, l.canal_or_source
               FROM irrigation_schedules s
               JOIN agriculture_locations l ON l.id = s.location_id
               WHERE l.owner_user_id = :uid
               ORDER BY s.scheduled_date DESC, s.id DESC""",
            {"uid": owner_user_id},
        )
    return fetch_all(
        """SELECT s.*, l.village_name, l.district, l.primary_crop, l.canal_or_source
           FROM irrigation_schedules s
           JOIN agriculture_locations l ON l.id = s.location_id
           ORDER BY s.scheduled_date DESC, s.id DESC"""
    )


def add_irrigation_schedule(
    user: dict[str, Any],
    location_id: int,
    scheduled_date: str,
    duration_hours: float,
    water_allocated_m3: float,
    notes: str = "",
) -> int:
    sid = execute_insert(
        """INSERT INTO irrigation_schedules
           (location_id, scheduled_date, duration_hours, water_allocated_m3, status, shortage_reported, notes, is_demo, created_at)
           VALUES (:lid, :sd, :dur, :m3, 'SCHEDULED', :sr, :notes, :demo, :t)""",
        {"lid": location_id, "sd": scheduled_date, "dur": duration_hours, "m3": water_allocated_m3, "sr": False, "notes": notes, "demo": False, "t": now_iso()},
    )
    assert sid is not None
    log_audit(user, "IRRIGATION_SCHEDULED", "irrigation_schedules", sid, f"loc={location_id}, {scheduled_date}")
    return sid


def report_irrigation_shortage(user: dict[str, Any], schedule_id: int, notes: str = "") -> None:
    execute(
        "UPDATE irrigation_schedules SET status = 'SHORTAGE REPORTED', shortage_reported = :sr, notes = :n WHERE id = :id",
        {"sr": True, "n": notes or "Shortage reported by farmer/rural manager.", "id": schedule_id},
    )
    log_audit(user, "IRRIGATION_SHORTAGE_REPORTED", "irrigation_schedules", schedule_id, notes)


def get_irrigation_requests(user_id: int | None = None) -> list[dict[str, Any]]:
    if user_id is not None:
        return fetch_all(
            """SELECT r.*, l.village_name, l.primary_crop, l.area_acres
               FROM irrigation_requests r
               JOIN agriculture_locations l ON l.id = r.location_id
               WHERE r.user_id = :uid
               ORDER BY r.id DESC""",
            {"uid": user_id},
        )
    return fetch_all(
        """SELECT r.*, l.village_name, l.primary_crop, l.area_acres
           FROM irrigation_requests r
           JOIN agriculture_locations l ON l.id = r.location_id
           ORDER BY r.id DESC"""
    )


def submit_irrigation_request(
    user: dict[str, Any],
    location_id: int,
    request_type: str,
    crop_stage: str,
    soil_moisture_note: str,
    urgency: str,
    ai_recommendation: str,
) -> int:
    ts = now_iso()
    rid = execute_insert(
        """INSERT INTO irrigation_requests
           (location_id, user_id, request_type, crop_stage, soil_moisture_note, urgency, ai_recommendation, status, created_at, updated_at)
           VALUES (:lid, :uid, :rt, :cs, :sm, :urg, :ai, 'PENDING', :t, :t)""",
        {
            "lid": location_id,
            "uid": user["id"],
            "rt": request_type,
            "cs": crop_stage,
            "sm": soil_moisture_note,
            "urg": urgency,
            "ai": ai_recommendation,
            "t": ts,
        },
    )
    assert rid is not None
    notify_admin(
        title=f"Irrigation Request ({urgency}): {request_type}",
        message=f"{user['username']} submitted request at stage '{crop_stage}'.",
        category="IRRIGATION",
        related_entity_type="irrigation_requests",
        related_entity_id=rid,
    )
    log_audit(user, "IRRIGATION_REQUEST_CREATED", "irrigation_requests", rid, f"{request_type} ({urgency})")
    return rid
