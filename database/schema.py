"""Database schema initialization (SQLAlchemy Table metadata for SQLite & PostgreSQL)."""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)

from database.db import get_engine

metadata = MetaData()

areas = Table(
    "areas",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("city", String(100), nullable=False, default="Karachi"),
    Column("name", String(150), nullable=False),
    Column("district", String(120), nullable=False, default="Karachi"),
    Column("latitude", Float, nullable=False),
    Column("longitude", Float, nullable=False),
    Column("coord_note", String(255), nullable=False, default="Approximate area centroid"),
    Column("population_estimate", Integer, nullable=True),
    Column("flood_baseline_risk", String(30), nullable=False, default="Moderate"),
    Column("is_rural", Boolean, nullable=False, default=False),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("created_at", String(40), nullable=False),
    UniqueConstraint("city", "name", name="uq_area_city_name"),
)

neighborhoods = Table(
    "neighborhoods",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(150), nullable=False),
    Column("latitude", Float, nullable=True),
    Column("longitude", Float, nullable=True),
    Column("is_active", Boolean, nullable=False, default=True),
    UniqueConstraint("area_id", "name", name="uq_neighborhood_area_name"),
)

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(80), nullable=False, unique=True),
    Column("email", String(180), nullable=False, unique=True),
    Column("full_name", String(150), nullable=False),
    Column("password_hash", String(256), nullable=False),
    Column("salt", String(64), nullable=False),
    Column("role", String(40), nullable=False),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="SET NULL"), nullable=True),
    Column("neighborhood_id", Integer, ForeignKey("neighborhoods.id", ondelete="SET NULL"), nullable=True),
    Column("phone", String(40), nullable=True),
    Column("organization", String(180), nullable=True),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("is_approved", Boolean, nullable=False, default=True),
    Column("created_at", String(40), nullable=False),
)

water_supplies = Table(
    "water_supplies",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("supply_code", String(40), nullable=False, unique=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("neighborhood_id", Integer, ForeignKey("neighborhoods.id", ondelete="SET NULL"), nullable=True),
    Column("source", String(120), nullable=False),
    Column("scheduled_date", String(20), nullable=False),
    Column("scheduled_time", String(20), nullable=True),
    Column("actual_date", String(20), nullable=True),
    Column("actual_time", String(20), nullable=True),
    Column("duration_hours", Float, nullable=True),
    Column("expected_coverage", String(200), nullable=True),
    Column("expected_gallons", Integer, nullable=True),
    Column("authority_user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("authority_name", String(150), nullable=False, default="KW&SC"),
    Column("status", String(40), nullable=False, default="SCHEDULED"),
    Column("notes", Text, nullable=True),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

supply_verifications = Table(
    "supply_verifications",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("supply_id", Integer, ForeignKey("water_supplies.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("response", String(20), nullable=False),
    Column("comment", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
    UniqueConstraint("supply_id", "user_id", name="uq_supply_user_verification"),
)

investigation_tasks = Table(
    "investigation_tasks",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("supply_id", Integer, ForeignKey("water_supplies.id", ondelete="CASCADE"), nullable=False),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("title", String(200), nullable=False),
    Column("reason", Text, nullable=False),
    Column("priority", String(30), nullable=False, default="HIGH"),
    Column("status", String(30), nullable=False, default="OPEN"),
    Column("assigned_to", String(120), nullable=True),
    Column("alternative_arrangement", Text, nullable=True),
    Column("resolution_notes", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

complaints = Table(
    "complaints",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ticket_code", String(40), nullable=False, unique=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("neighborhood_id", Integer, ForeignKey("neighborhoods.id", ondelete="SET NULL"), nullable=True),
    Column("complaint_type", String(80), nullable=False),
    Column("severity", String(30), nullable=False, default="Medium"),
    Column("title", String(200), nullable=False),
    Column("description", Text, nullable=False),
    Column("photo_path", String(300), nullable=True),
    Column("ai_vision_summary", Text, nullable=True),
    Column("status", String(40), nullable=False, default="OPEN"),
    Column("suspicious_flag", Boolean, nullable=False, default=False),
    Column("suspicious_reason", Text, nullable=True),
    Column("assigned_notes", Text, nullable=True),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

tanker_providers = Table(
    "tanker_providers",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("owner_user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("business_name", String(180), nullable=False),
    Column("phone", String(40), nullable=True),
    Column("registration_no", String(80), nullable=True),
    Column("is_verified", Boolean, nullable=False, default=False),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("created_at", String(40), nullable=False),
)

tankers = Table(
    "tankers",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("provider_id", Integer, ForeignKey("tanker_providers.id", ondelete="CASCADE"), nullable=False),
    Column("vehicle_number", String(40), nullable=False),
    Column("tanker_label", String(150), nullable=False),
    Column("capacity_gallons", Integer, nullable=False),
    Column("normal_price_pkr", Float, nullable=False),
    Column("service_area_ids", Text, nullable=False, default=""),
    Column("is_available", Boolean, nullable=False, default=True),
    Column("driver_name", String(120), nullable=True),
    Column("driver_phone", String(40), nullable=True),
    Column("notes", Text, nullable=True),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

subsidy_configs = Table(
    "subsidy_configs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(180), nullable=False),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="SET NULL"), nullable=True),
    Column("min_capacity_gallons", Integer, nullable=False, default=500),
    Column("max_capacity_gallons", Integer, nullable=False, default=10000),
    Column("subsidy_type", String(20), nullable=False, default="FIXED"),
    Column("subsidy_value", Float, nullable=False, default=1500.0),
    Column("max_subsidy_pkr", Float, nullable=False, default=2000.0),
    Column("monthly_quota_per_user", Integer, nullable=False, default=2),
    Column("eligible_roles", String(120), nullable=False, default="resident,agriculture"),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("notes", Text, nullable=True),
    Column("effective_from", String(20), nullable=True),
    Column("effective_to", String(20), nullable=True),
    Column("created_by", String(100), nullable=True),
    Column("created_at", String(40), nullable=False),
)

tanker_bookings = Table(
    "tanker_bookings",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("booking_code", String(40), nullable=False, unique=True),
    Column("tanker_id", Integer, ForeignKey("tankers.id", ondelete="CASCADE"), nullable=False),
    Column("provider_id", Integer, ForeignKey("tanker_providers.id", ondelete="CASCADE"), nullable=False),
    Column("resident_user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("neighborhood_id", Integer, ForeignKey("neighborhoods.id", ondelete="SET NULL"), nullable=True),
    Column("delivery_address", String(255), nullable=False),
    Column("requested_gallons", Integer, nullable=False),
    Column("normal_price_pkr", Float, nullable=False),
    Column("subsidy_applied_pkr", Float, nullable=False, default=0.0),
    Column("customer_price_pkr", Float, nullable=False),
    Column("subsidy_config_id", Integer, ForeignKey("subsidy_configs.id", ondelete="SET NULL"), nullable=True),
    Column("complaint_id", Integer, ForeignKey("complaints.id", ondelete="SET NULL"), nullable=True),
    Column("status", String(30), nullable=False, default="REQUESTED"),
    Column("preferred_date", String(20), nullable=True),
    Column("notes", Text, nullable=True),
    Column("provider_notes", Text, nullable=True),
    Column("customer_payment_status", String(30), nullable=False, default="UNPAID"),
    Column("customer_payment_method", String(40), nullable=True),
    Column("customer_payment_ref", String(60), nullable=True),
    Column("gov_settlement_status", String(40), nullable=False, default="NOT APPLICABLE"),
    Column("gov_settlement_ref", String(60), nullable=True),
    Column("gov_settled_by", String(80), nullable=True),
    Column("gov_settled_at", String(40), nullable=True),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

subscriptions = Table(
    "subscriptions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
    Column("plan_code", String(30), nullable=False, default="FREE"),
    Column("price_pkr", Float, nullable=False, default=0.0),
    Column("status", String(20), nullable=False, default="ACTIVE"),
    Column("started_at", String(40), nullable=False),
    Column("expires_at", String(40), nullable=True),
    Column("payment_ref", String(60), nullable=True),
    Column("updated_at", String(40), nullable=False),
)

payments = Table(
    "payments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("receipt_code", String(40), nullable=False, unique=True),
    Column("payment_category", String(40), nullable=False),  # SUBSCRIPTION | TANKER_CUSTOMER | GOV_SUBSIDY_PAYOUT
    Column("payer_type", String(30), nullable=False),        # USER | GOVERNMENT_KWSC
    Column("payer_user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("payee_provider_id", Integer, ForeignKey("tanker_providers.id", ondelete="SET NULL"), nullable=True),
    Column("booking_id", Integer, ForeignKey("tanker_bookings.id", ondelete="SET NULL"), nullable=True),
    Column("amount_pkr", Float, nullable=False),
    Column("method", String(40), nullable=False),            # JazzCash (Sandbox) | EasyPaisa (Sandbox) | Card (Sandbox) | Gov Treasury Transfer (Demo)
    Column("status", String(30), nullable=False, default="COMPLETED"),
    Column("is_simulated", Boolean, nullable=False, default=True),
    Column("description", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
)

drainage_tasks = Table(
    "drainage_tasks",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("nala_or_drain_name", String(180), nullable=False),
    Column("task_type", String(100), nullable=False),
    Column("status", String(40), nullable=False, default="SCHEDULED"),
    Column("priority", String(30), nullable=False, default="Medium"),
    Column("scheduled_date", String(20), nullable=True),
    Column("completed_date", String(20), nullable=True),
    Column("assigned_team", String(150), nullable=True),
    Column("monsoon_ready", Boolean, nullable=False, default=False),
    Column("notes", Text, nullable=True),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

monsoon_checklist = Table(
    "monsoon_checklist",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("item_name", String(200), nullable=False),
    Column("category", String(80), nullable=False),
    Column("is_completed", Boolean, nullable=False, default=False),
    Column("responsible_unit", String(150), nullable=True),
    Column("updated_by", String(100), nullable=True),
    Column("updated_at", String(40), nullable=False),
)

flood_risk_logs = Table(
    "flood_risk_logs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
    Column("rainfall_mm_24h", Float, nullable=False),
    Column("drainage_score", Float, nullable=False),
    Column("elevation_risk", Float, nullable=False),
    Column("predicted_risk_level", String(30), nullable=False),
    Column("risk_probability", Float, nullable=False),
    Column("model_version", String(60), nullable=False),
    Column("notes", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
)

agriculture_locations = Table(
    "agriculture_locations",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("owner_user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("village_name", String(150), nullable=False),
    Column("district", String(120), nullable=False),
    Column("province", String(80), nullable=False, default="Sindh"),
    Column("canal_or_source", String(150), nullable=True),
    Column("area_acres", Float, nullable=False, default=10.0),
    Column("primary_crop", String(100), nullable=False),
    Column("latitude", Float, nullable=True),
    Column("longitude", Float, nullable=True),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("created_at", String(40), nullable=False),
)

irrigation_schedules = Table(
    "irrigation_schedules",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("location_id", Integer, ForeignKey("agriculture_locations.id", ondelete="CASCADE"), nullable=False),
    Column("scheduled_date", String(20), nullable=False),
    Column("duration_hours", Float, nullable=False),
    Column("water_allocated_m3", Float, nullable=False),
    Column("status", String(40), nullable=False, default="SCHEDULED"),
    Column("shortage_reported", Boolean, nullable=False, default=False),
    Column("notes", Text, nullable=True),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
)

irrigation_requests = Table(
    "irrigation_requests",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("location_id", Integer, ForeignKey("agriculture_locations.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    Column("request_type", String(80), nullable=False),
    Column("crop_stage", String(80), nullable=True),
    Column("soil_moisture_note", Text, nullable=True),
    Column("urgency", String(30), nullable=False, default="Medium"),
    Column("ai_recommendation", Text, nullable=True),
    Column("status", String(40), nullable=False, default="PENDING"),
    Column("created_at", String(40), nullable=False),
    Column("updated_at", String(40), nullable=False),
)

notifications = Table(
    "notifications",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("target_user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    Column("target_role", String(40), nullable=True),
    Column("target_area_id", Integer, ForeignKey("areas.id", ondelete="CASCADE"), nullable=True),
    Column("title", String(200), nullable=False),
    Column("message", Text, nullable=False),
    Column("category", String(50), nullable=False, default="GENERAL"),
    Column("related_entity_type", String(60), nullable=True),
    Column("related_entity_id", Integer, nullable=True),
    Column("is_read", Boolean, nullable=False, default=False),
    Column("created_at", String(40), nullable=False),
)

system_settings = Table(
    "system_settings",
    metadata,
    Column("key", String(100), primary_key=True),
    Column("value", Text, nullable=False),
    Column("description", Text, nullable=True),
    Column("updated_by", String(100), nullable=True),
    Column("updated_at", String(40), nullable=False),
)

audit_logs = Table(
    "audit_logs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=True),
    Column("username", String(80), nullable=True),
    Column("role", String(40), nullable=True),
    Column("action", String(120), nullable=False),
    Column("entity_type", String(80), nullable=True),
    Column("entity_id", String(60), nullable=True),
    Column("details", Text, nullable=True),
    Column("created_at", String(40), nullable=False),
)


def init_schema() -> None:
    from sqlalchemy import inspect, text

    engine = get_engine()
    metadata.create_all(engine)

    # Safe incremental migration for existing local SQLite/PostgreSQL databases
    insp = inspect(engine)
    if "tanker_bookings" in insp.get_table_names():
        existing_cols = {c["name"] for c in insp.get_columns("tanker_bookings")}
        alter_map = {
            "customer_payment_status": "VARCHAR(30) DEFAULT 'UNPAID' NOT NULL",
            "customer_payment_method": "VARCHAR(40)",
            "customer_payment_ref": "VARCHAR(60)",
            "gov_settlement_status": "VARCHAR(40) DEFAULT 'NOT APPLICABLE' NOT NULL",
            "gov_settlement_ref": "VARCHAR(60)",
            "gov_settled_by": "VARCHAR(80)",
            "gov_settled_at": "VARCHAR(40)",
        }
        with engine.begin() as conn:
            for col_name, col_def in alter_map.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE tanker_bookings ADD COLUMN {col_name} {col_def}"))
            # Ensure existing subsidized demo bookings show pending gov settlement
            conn.execute(
                text(
                    "UPDATE tanker_bookings SET gov_settlement_status = 'PENDING GOV PAYMENT' "
                    "WHERE subsidy_applied_pkr > 0 AND (gov_settlement_status IS NULL OR gov_settlement_status = 'NOT APPLICABLE')"
                )
            )
