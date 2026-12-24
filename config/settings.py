"""Centralized configuration for PAANI ALERT."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "PAANI ALERT"
APP_TAGLINE = "Every Drop Counts. Every Alert Matters."
MUNICIPAL_AUTHORITY = "Karachi Water & Sewerage Corporation (KW&SC)"
DEFAULT_CITY = "Karachi"

# Directories
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Database configuration (SQLite for local dev, PostgreSQL for production)
DEFAULT_SQLITE_PATH = DATA_DIR / "paani_alert.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}")

# Security settings
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-me-in-production-via-secret-manager")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# External API keys (never hardcode real secrets)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()  # Optional OpenWeatherMap key

# Open-Meteo coordinates for Karachi (no API key required)
KARACHI_LAT = 24.8607
KARACHI_LON = 67.0011

# User roles
ROLE_GOV = "government"
ROLE_RESIDENT = "resident"
ROLE_TANKER = "tanker_owner"
ROLE_AGRI = "agriculture"
ROLE_ADMIN = "super_admin"

ROLE_LABELS = {
    ROLE_GOV: "Government / KW&SC Authority",
    ROLE_RESIDENT: "General Public / Resident",
    ROLE_TANKER: "Water Tanker Owner",
    ROLE_AGRI: "Agriculture / Rural Water",
    ROLE_ADMIN: "Super Administrator",
}

WATER_SOURCES = [
    "Main government water supply",
    "Local distribution network",
    "Alternative supply",
    "Other authorized sources",
]

SUPPLY_STATUSES = [
    "SCHEDULED",
    "AUTHORITY REPORTED",
    "PENDING VERIFICATION",
    "RESIDENT CONFIRMED",
    "PARTIALLY CONFIRMED",
    "DISPUTED",
    "CANCELLED",
]

VERIFICATION_OPTIONS = [
    "YES",
    "NO",
    "PARTIAL",
    "NOT SURE",
]

VERIFICATION_LABELS = {
    "YES": "YES – Water arrived",
    "NO": "NO – Water did not arrive",
    "PARTIAL": "PARTIAL – Water arrived but was insufficient",
    "NOT SURE": "NOT SURE – Cannot confirm",
}

COMPLAINT_TYPES = [
    "Water Shortage",
    "Pipe Leakage",
    "Flooding / Waterlogging",
    "Blocked Drain / Nala",
    "Contaminated Water",
    "Low Pressure",
]

COMPLAINT_STATUSES = [
    "OPEN",
    "UNDER REVIEW",
    "IN PROGRESS",
    "RESOLVED",
    "REJECTED",
    "FLAGGED SUSPICIOUS",
]

BOOKING_STATUSES = [
    "REQUESTED",
    "ACCEPTED",
    "DISPATCHED",
    "DELIVERED",
    "REJECTED",
    "CANCELLED",
]

DRAINAGE_STATUSES = [
    "SCHEDULED",
    "IN PROGRESS",
    "COMPLETED",
    "NEEDS URGENT ATTENTION",
]

FLOOD_RISK_LEVELS = ["Low", "Moderate", "High", "Critical"]

# Default configurable verification thresholds (can also be overridden in DB system_settings)
DEFAULT_MIN_RESPONSES_FOR_VERIFICATION = 3
DEFAULT_CONFIRM_RATIO_THRESHOLD = 0.65
DEFAULT_DISPUTE_RATIO_THRESHOLD = 0.40

# Clear disclaimers for transparency
DEMO_DATA_DISCLAIMER = (
    "Illustrative / demo data notice: Seeded supply records, incidents, tanker listings, "
    "subsidy amounts, and irrigation logs in this environment are sample records for "
    "demonstration and testing. They do not represent real-time verified KW&SC incidents "
    "or official government-approved rates."
)

COORDS_DISCLAIMER = (
    "Geographic coordinates represent approximate Karachi area/neighborhood centroids "
    "for mapping orientation, not precise street-level incident addresses."
)
