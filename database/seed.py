"""Initial seed data for PAANI ALERT (Karachi 20 areas + clearly labeled demo records)."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone

from config.settings import (
    DEFAULT_CONFIRM_RATIO_THRESHOLD,
    DEFAULT_DISPUTE_RATIO_THRESHOLD,
    DEFAULT_MIN_RESPONSES_FOR_VERIFICATION,
    ROLE_ADMIN,
    ROLE_AGRI,
    ROLE_GOV,
    ROLE_RESIDENT,
    ROLE_TANKER,
)
from database.db import execute_insert, fetch_all, fetch_one


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt_hex = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return dk.hex(), salt_hex


# Real approximate geographic centroids for the 20 requested Karachi areas.
# Explicitly marked as approximate area centroids, not precise street addresses.
KARACHI_AREAS = [
    ("North Nazimabad", "Central", 24.9369, 67.0394, 708000, "Moderate", ["Block A", "Block H", "Block L", "Hyderi"]),
    ("North Karachi", "Central", 24.9830, 67.0640, 870000, "Moderate", ["Sector 5-C", "Sector 11-A", "Sector 11-B", "UP More"]),
    ("Gulshan-e-Iqbal", "East", 24.9180, 67.0971, 644000, "Moderate", ["Block 2", "Block 6", "Block 10-A", "Block 13-D"]),
    ("Gulistan-e-Johar", "East", 24.9175, 67.1292, 600000, "High", ["Block 4", "Block 7", "Block 12", "Block 15"]),
    ("Korangi", "Korangi", 24.8397, 67.1319, 1071000, "High", ["Korangi No. 2", "Korangi No. 5", "Sector 32-B", "Korangi Industrial Area"]),
    ("Landhi", "Korangi", 24.8415, 67.1965, 553000, "Moderate", ["Landhi No. 1", "Landhi No. 4", "Landhi No. 6", "Muzafarabad"]),
    ("Malir", "Malir", 24.8937, 67.2070, 604000, "High", ["Malir Cantt", "Model Colony", "Saudabad", "Kala Board"]),
    ("Orangi Town", "West", 24.9462, 66.9906, 1528000, "High", ["Sector 4", "Sector 10", "Sector 11.5", "Pakistan Bazaar"]),
    ("Lyari", "South", 24.8673, 66.9896, 661000, "High", ["Baghdadi", "Chakiwara", "Kalakot", "Nawa Lane"]),
    ("Saddar", "South", 24.8556, 67.0247, 148000, "High", ["Empress Market", "Burns Road", "Garden East", "Soldier Bazaar"]),
    ("Clifton", "South", 24.8138, 67.0300, 215000, "Moderate", ["Block 2", "Block 4", "Block 5", "Block 9"]),
    ("DHA", "South", 24.8050, 67.0650, 260000, "Moderate", ["Phase 1", "Phase 4", "Phase 6", "Phase 8"]),
    ("Shah Faisal Colony", "Korangi", 24.8780, 67.1475, 434000, "High", ["Colony No. 1", "Colony No. 3", "Green Town", "Azeem Pura"]),
    ("Federal B Area", "Central", 24.9333, 67.0680, 460000, "Moderate", ["Block 7", "Block 10", "Block 16", "Block 19"]),
    ("Baldia Town", "Keamari", 24.9225, 66.9550, 848000, "High", ["Saeedabad", "Ittehad Town", "Nai Abadi", "Rasheedabad"]),
    ("Surjani Town", "West", 25.0210, 67.0660, 420000, "Critical", ["Sector 4-B", "Sector 7-A", "Sector 10", "Abdullah Goth"]),
    ("New Karachi", "Central", 24.9960, 67.0695, 871000, "Moderate", ["Sector 5-E", "Sector 5-J", "Sector 11-D", "Godhra"]),
    ("Gulberg", "Central", 24.9370, 67.0740, 453000, "Moderate", ["Block 2", "Block 6", "Block 12", "Ancholi"]),
    ("Liaquatabad", "Central", 24.9045, 67.0435, 449000, "High", ["No. 2", "No. 4", "No. 10", "Super Market"]),
    ("Keamari", "Keamari", 24.8190, 66.9760, 383000, "High", ["Jackson Bazaar", "Kemari Town", "Masroor Colony", "Shireen Jinnah"]),
]


def seed_database() -> None:
    existing = fetch_one("SELECT COUNT(*) AS c FROM areas")
    if existing and int(existing["c"]) > 0:
        return

    now = _now_iso()
    today = datetime.now(timezone.utc).date()

    # 1. System settings
    settings_rows = [
        ("min_responses_for_verification", str(DEFAULT_MIN_RESPONSES_FOR_VERIFICATION), "Minimum resident responses required before marking supply RESIDENT CONFIRMED"),
        ("confirm_ratio_threshold", str(DEFAULT_CONFIRM_RATIO_THRESHOLD), "Minimum share of YES responses (among non-NOT SURE) to confirm supply"),
        ("dispute_ratio_threshold", str(DEFAULT_DISPUTE_RATIO_THRESHOLD), "Minimum share of NO responses to automatically flag supply DISPUTED"),
        ("allow_public_registration", "true", "Allow new residents, tanker owners, and farmers to register"),
        ("municipal_authority", "Karachi Water & Sewerage Corporation (KW&SC)", "Official municipal water authority for Karachi"),
        ("demo_banner_enabled", "true", "Display illustrative/demo data transparency banner"),
    ]
    for k, v, desc in settings_rows:
        execute_insert(
            """INSERT INTO system_settings (key, value, description, updated_by, updated_at)
               VALUES (:k, :v, :d, 'system', :t)""",
            {"k": k, "v": v, "d": desc, "t": now},
        )

    # 2. Seed Karachi areas and neighborhoods
    area_ids: dict[str, int] = {}
    hood_ids: dict[tuple[str, str], int] = {}
    for name, district, lat, lon, pop, risk, hoods in KARACHI_AREAS:
        aid = execute_insert(
            """INSERT INTO areas (city, name, district, latitude, longitude, coord_note, population_estimate, flood_baseline_risk, is_rural, is_active, created_at)
               VALUES ('Karachi', :name, :district, :lat, :lon, 'Approximate area centroid (not exact street address)', :pop, :risk, :rural, :active, :t)""",
            {"name": name, "district": district, "lat": lat, "lon": lon, "pop": pop, "risk": risk, "rural": False, "active": True, "t": now},
        )
        assert aid is not None
        area_ids[name] = aid
        for h in hoods:
            hid = execute_insert(
                """INSERT INTO neighborhoods (area_id, name, latitude, longitude, is_active)
                   VALUES (:aid, :name, :lat, :lon, :active)""",
                {"aid": aid, "name": h, "lat": lat, "lon": lon, "active": True},
            )
            if hid is not None:
                hood_ids[(name, h)] = hid

    # 3. Seed demo user accounts (passwords clearly documented in README/login info panel)
    # Note: No default Super Admin is seeded — the FIRST user who registers as Super Administrator
    # becomes the approved Owner/Admin automatically, and all subsequent Admin/KW&SC requests
    # require approval from that existing Admin.
    demo_users = [
        ("kwsc_officer", "kwsc@paanialert.demo", "Tariq Mahmood (Demo)", "Kwsc@123", ROLE_GOV, "Gulshan-e-Iqbal", "Block 6", "0300-0000002", "Karachi Water & Sewerage Corporation (KW&SC)"),
        ("resident1", "resident1@paanialert.demo", "Ayesha Khan (Demo)", "Resident@123", ROLE_RESIDENT, "North Nazimabad", "Block H", "0300-0000010", None),
        ("resident2", "resident2@paanialert.demo", "Bilal Ahmed (Demo)", "Resident@123", ROLE_RESIDENT, "North Nazimabad", "Block L", "0300-0000011", None),
        ("resident3", "resident3@paanialert.demo", "Sana Siddiqui (Demo)", "Resident@123", ROLE_RESIDENT, "North Nazimabad", "Hyderi", "0300-0000012", None),
        ("resident4", "resident4@paanialert.demo", "Usman Raza (Demo)", "Resident@123", ROLE_RESIDENT, "Gulshan-e-Iqbal", "Block 10-A", "0300-0000013", None),
        ("resident5", "resident5@paanialert.demo", "Hira Fatima (Demo)", "Resident@123", ROLE_RESIDENT, "Orangi Town", "Sector 10", "0300-0000014", None),
        ("tanker1", "tanker1@paanialert.demo", "Karamat Water Services (Demo)", "Tanker@123", ROLE_TANKER, "Gulistan-e-Johar", "Block 7", "0300-0000020", "Karamat Water Tankers (Demo)"),
        ("tanker2", "tanker2@paanialert.demo", "Sindh Clean Water Logistics (Demo)", "Tanker@123", ROLE_TANKER, "Korangi", "Korangi No. 2", "0300-0000021", "Sindh Clean Water Logistics (Demo)"),
        ("farmer1", "farmer1@paanialert.demo", "Kamran Jamali (Demo)", "Farmer@123", ROLE_AGRI, "Malir", "Saudabad", "0300-0000030", "Malir Rural Water Association (Demo)"),
    ]
    user_ids: dict[str, int] = {}
    for uname, email, fname, pwd, role, area_name, hood_name, phone, org in demo_users:
        pw_hash, salt = _hash_password(pwd)
        uid = execute_insert(
            """INSERT INTO users (username, email, full_name, password_hash, salt, role, area_id, neighborhood_id, phone, organization, is_active, is_approved, created_at)
               VALUES (:u, :e, :fn, :ph, :s, :r, :aid, :hid, :p, :org, :act, :app, :t)""",
            {
                "u": uname, "e": email, "fn": fname, "ph": pw_hash, "s": salt, "r": role,
                "aid": area_ids.get(area_name), "hid": hood_ids.get((area_name, hood_name)),
                "p": phone, "org": org, "act": True, "app": True, "t": now,
            },
        )
        assert uid is not None
        user_ids[uname] = uid

    # 4. Seed illustrative water supply records covering all statuses
    supplies_data = [
        # DISPUTED (North Nazimabad — matches the example in specification)
        ("SUP-DEMO-001", "North Nazimabad", "Block H", "Main government water supply", str(today - timedelta(days=1)), "06:00", str(today - timedelta(days=1)), "07:15", 4.0, "Blocks A–L (approx. 18,000 households)", 450000, "DISPUTED", "KW&SC reported supply opened from Hub line; residents reported dry taps. Illustrative demo record."),
        # RESIDENT CONFIRMED (Gulshan-e-Iqbal)
        ("SUP-DEMO-002", "Gulshan-e-Iqbal", "Block 10-A", "Main government water supply", str(today - timedelta(days=2)), "05:30", str(today - timedelta(days=2)), "05:45", 5.0, "Blocks 10-A and 13-D", 520000, "RESIDENT CONFIRMED", "Dhabeji line distribution completed (illustrative demo record)."),
        # PENDING VERIFICATION (Orangi Town)
        ("SUP-DEMO-003", "Orangi Town", "Sector 10", "Main government water supply", str(today), "07:00", str(today), "08:00", 3.5, "Sectors 10 & 11.5", 320000, "PENDING VERIFICATION", "Authority reported release; awaiting independent resident verification."),
        # AUTHORITY REPORTED (Korangi)
        ("SUP-DEMO-004", "Korangi", "Korangi No. 2", "Local distribution network", str(today), "09:00", str(today), "09:30", 3.0, "Korangi No. 2 residential blocks", 250000, "AUTHORITY REPORTED", "Submitted by authority — NOT automatically verified."),
        # PARTIALLY CONFIRMED (Clifton)
        ("SUP-DEMO-005", "Clifton", "Block 4", "Local distribution network", str(today - timedelta(days=1)), "10:00", str(today - timedelta(days=1)), "10:30", 2.5, "Block 4 apartments", 180000, "PARTIALLY CONFIRMED", "Low pressure reported in upper stories (demo)."),
        # SCHEDULED (Future supplies)
        ("SUP-DEMO-006", "DHA", "Phase 6", "Main government water supply", str(today + timedelta(days=1)), "06:00", None, None, 4.0, "Phase 6 residential lanes", 400000, "SCHEDULED", "Scheduled rotation cycle (demo)."),
        ("SUP-DEMO-007", "Gulistan-e-Johar", "Block 7", "Alternative supply", str(today + timedelta(days=1)), "08:00", None, None, 3.0, "Block 7 high-density area", 210000, "SCHEDULED", "Supplementary valve schedule (demo)."),
        ("SUP-DEMO-008", "Lyari", "Chakiwara", "Main government water supply", str(today + timedelta(days=2)), "05:00", None, None, 4.5, "Chakiwara & Baghdadi", 310000, "SCHEDULED", "Upcoming scheduled cycle (demo)."),
        ("SUP-DEMO-009", "Saddar", "Burns Road", "Local distribution network", str(today + timedelta(days=1)), "07:00", None, None, 3.0, "Burns Road & adjoining streets", 160000, "SCHEDULED", "Routine rotation (demo)."),
        ("SUP-DEMO-010", "Malir", "Saudabad", "Alternative supply", str(today), "14:00", None, None, 3.5, "Saudabad sectors", 240000, "SCHEDULED", "Planned evening supply (demo)."),
    ]
    supply_ids: dict[str, int] = {}
    for code, aname, hname, src, sdate, stime, adate, atime, dur, cov, gal, status, notes in supplies_data:
        sid = execute_insert(
            """INSERT INTO water_supplies
               (supply_code, area_id, neighborhood_id, source, scheduled_date, scheduled_time,
                actual_date, actual_time, duration_hours, expected_coverage, expected_gallons,
                authority_user_id, authority_name, status, notes, is_demo, created_at, updated_at)
               VALUES (:code, :aid, :hid, :src, :sd, :st, :ad, :at, :dur, :cov, :gal,
                       :auid, 'Karachi Water & Sewerage Corporation (KW&SC)', :status, :notes, :demo, :t, :t)""",
            {
                "code": code, "aid": area_ids[aname], "hid": hood_ids.get((aname, hname)),
                "src": src, "sd": sdate, "st": stime, "ad": adate, "at": atime,
                "dur": dur, "cov": cov, "gal": gal, "auid": user_ids["kwsc_officer"],
                "status": status, "notes": notes, "demo": True, "t": now,
            },
        )
        assert sid is not None
        supply_ids[code] = sid

    # Seed independent resident verification votes for SUP-DEMO-001 (DISPUTED)
    for uname, resp, cmt in [
        ("resident1", "NO", "No water arrived in Block H throughout the morning."),
        ("resident2", "NO", "Dry lines in Block L; no pressure at all."),
        ("resident3", "PARTIAL", "Brief trickle for 15 minutes near Hyderi, then stopped."),
    ]:
        execute_insert(
            """INSERT INTO supply_verifications (supply_id, user_id, response, comment, created_at)
               VALUES (:sid, :uid, :resp, :cmt, :t)""",
            {"sid": supply_ids["SUP-DEMO-001"], "uid": user_ids[uname], "resp": resp, "cmt": cmt, "t": now},
        )

    # Seed confirmed votes for SUP-DEMO-002 (Gulshan-e-Iqbal)
    for uname, resp, cmt in [
        ("resident4", "YES", "Normal water pressure arrived on time."),
        ("resident1", "YES", "Confirmed by relative in Block 10-A."),
        ("resident2", "YES", "Supply ran for ~4.5 hours."),
    ]:
        execute_insert(
            """INSERT INTO supply_verifications (supply_id, user_id, response, comment, created_at)
               VALUES (:sid, :uid, :resp, :cmt, :t)""",
            {"sid": supply_ids["SUP-DEMO-002"], "uid": user_ids[uname], "resp": resp, "cmt": cmt, "t": now},
        )

    # Seed partial votes for SUP-DEMO-005 (Clifton)
    for uname, resp, cmt in [
        ("resident3", "PARTIAL", "Weak pressure for only 1 hour."),
        ("resident5", "PARTIAL", "Insufficient flow for overhead tank."),
        ("resident4", "YES", "Ground tank filled partially."),
    ]:
        execute_insert(
            """INSERT INTO supply_verifications (supply_id, user_id, response, comment, created_at)
               VALUES (:sid, :uid, :resp, :cmt, :t)""",
            {"sid": supply_ids["SUP-DEMO-005"], "uid": user_ids[uname], "resp": resp, "cmt": cmt, "t": now},
        )

    # Investigation task linked to DISPUTED supply
    execute_insert(
        """INSERT INTO investigation_tasks
           (supply_id, area_id, title, reason, priority, status, assigned_to, alternative_arrangement, resolution_notes, created_at, updated_at)
           VALUES (:sid, :aid, :title, :reason, 'HIGH', 'OPEN', 'KW&SC District Central Valve Team', :alt, NULL, :t, :t)""",
        {
            "sid": supply_ids["SUP-DEMO-001"],
            "aid": area_ids["North Nazimabad"],
            "title": "Investigate disputed supply SUP-DEMO-001 in North Nazimabad",
            "reason": "Automated conflict detection: 2 NO and 1 PARTIAL responses against KW&SC reported supply.",
            "alt": "Recommend dispatching subsidized emergency water tankers to Blocks H & L while checking feeder valve pressure.",
            "t": now,
        },
    )

    # 5. Seed illustrative complaints (shortage, leakage, flooding, drainage)
    complaints_data = [
        ("CMP-DEMO-001", "resident1", "North Nazimabad", "Block H", "Water Shortage", "High", "No water for 5 consecutive days (Demo)", "Lines have been completely dry despite scheduled supply cycle.", "OPEN", False, None),
        ("CMP-DEMO-002", "resident5", "Orangi Town", "Sector 10", "Water Shortage", "Critical", "Severe shortage affecting families (Demo)", "Community relying on expensive private tankers; requesting verification.", "IN PROGRESS", False, None),
        ("CMP-DEMO-003", "resident4", "Gulshan-e-Iqbal", "Block 13-D", "Pipe Leakage", "High", "Major main line leak near service road (Demo)", "Continuous water wastage observed since morning.", "UNDER REVIEW", False, None),
        ("CMP-DEMO-004", "resident3", "Surjani Town", "Sector 7-A", "Flooding / Waterlogging", "Critical", "Standing rainwater blocking main street (Demo)", "Heavy accumulation after simulated rainfall event.", "OPEN", False, None),
        ("CMP-DEMO-005", "resident2", "Liaquatabad", "No. 10", "Blocked Drain / Nala", "High", "Solid waste blocking stormwater drain (Demo)", "Drain requires pre-monsoon desilting before rain forecast.", "OPEN", False, None),
        ("CMP-DEMO-006", "resident4", "Keamari", "Jackson Bazaar", "Pipe Leakage", "Medium", "Valve chamber seepage (Demo)", "Persistent seepage near road edge causing water loss.", "OPEN", False, None),
        ("CMP-DEMO-007", "resident2", "Baldia Town", "Saeedabad", "Water Shortage", "High", "Irregular supply in Saeedabad (Demo)", "Multiple households reporting missing supply rotation.", "OPEN", False, None),
        ("CMP-DEMO-008", "resident5", "Korangi", "Korangi No. 5", "Contaminated Water", "Medium", "Discolored tap water reported (Demo)", "Water appeared muddy during first 30 minutes of flow.", "FLAGGED SUSPICIOUS", True, "Duplicate phrasing detected in demo audit queue for Super Admin review."),
    ]
    for code, uname, aname, hname, ctype, sev, title, desc, status, flag, sreason in complaints_data:
        execute_insert(
            """INSERT INTO complaints
               (ticket_code, user_id, area_id, neighborhood_id, complaint_type, severity, title, description,
                photo_path, ai_vision_summary, status, suspicious_flag, suspicious_reason, assigned_notes, is_demo, created_at, updated_at)
               VALUES (:code, :uid, :aid, :hid, :ctype, :sev, :title, :desc, NULL, NULL, :status, :flag, :sr, NULL, :demo, :t, :t)""",
            {
                "code": code, "uid": user_ids[uname], "aid": area_ids[aname],
                "hid": hood_ids.get((aname, hname)), "ctype": ctype, "sev": sev,
                "title": title, "desc": desc, "status": status, "flag": flag,
                "sr": sreason, "demo": True, "t": now,
            },
        )

    # 6. Seed tanker providers, tankers & illustrative subsidy config
    p1 = execute_insert(
        """INSERT INTO tanker_providers (owner_user_id, business_name, phone, registration_no, is_verified, is_active, created_at)
           VALUES (:uid, 'Karamat Water Services (Demo)', '0300-0000020', 'KWT-DEMO-101', :v, :a, :t)""",
        {"uid": user_ids["tanker1"], "v": True, "a": True, "t": now},
    )
    p2 = execute_insert(
        """INSERT INTO tanker_providers (owner_user_id, business_name, phone, registration_no, is_verified, is_active, created_at)
           VALUES (:uid, 'Sindh Clean Water Logistics (Demo)', '0300-0000021', 'SCW-DEMO-204', :v, :a, :t)""",
        {"uid": user_ids["tanker2"], "v": True, "a": True, "t": now},
    )
    assert p1 is not None and p2 is not None

    all_area_list = list(area_ids.values())
    central_north = ",".join(str(area_ids[a]) for a in ["North Nazimabad", "North Karachi", "Federal B Area", "Gulberg", "Liaquatabad", "New Karachi", "Surjani Town"])
    east_korangi = ",".join(str(area_ids[a]) for a in ["Gulshan-e-Iqbal", "Gulistan-e-Johar", "Korangi", "Landhi", "Shah Faisal Colony", "Malir"])
    south_west = ",".join(str(area_ids[a]) for a in ["Orangi Town", "Lyari", "Saddar", "Clifton", "DHA", "Baldia Town", "Keamari"])
    city_wide = ",".join(str(i) for i in all_area_list)

    tankers_data = [
        (p1, "JT-DEMO-401", "1,000 Gallon Residential Tanker", 1000, 3500.0, central_north, "Aslam Khan", "0312-0000101"),
        (p1, "JT-DEMO-402", "2,000 Gallon Community Tanker", 2000, 5000.0, city_wide, "Imran Ali", "0312-0000102"),
        (p2, "JT-DEMO-811", "1,000 Gallon Express Tanker", 1000, 3800.0, east_korangi, "Sajid Hussain", "0312-0000201"),
        (p2, "JT-DEMO-812", "3,000 Gallon Bulk Tanker", 3000, 7500.0, south_west, "Nadeem Shah", "0312-0000202"),
        (p2, "JT-DEMO-813", "2,000 Gallon Sweet Water Tanker", 2000, 5200.0, city_wide, "Farhan Ahmed", "0312-0000203"),
    ]
    tanker_ids: list[int] = []
    for pid, veh, lbl, cap, price, sa, dname, dphone in tankers_data:
        tid = execute_insert(
            """INSERT INTO tankers (provider_id, vehicle_number, tanker_label, capacity_gallons, normal_price_pkr,
                                    service_area_ids, is_available, driver_name, driver_phone, notes, is_demo, created_at, updated_at)
               VALUES (:pid, :veh, :lbl, :cap, :price, :sa, :avail, :dn, :dp, 'Illustrative demo tanker listing — not a live commercial rate.', :demo, :t, :t)""",
            {"pid": pid, "veh": veh, "lbl": lbl, "cap": cap, "price": price, "sa": sa, "avail": True, "dn": dname, "dp": dphone, "demo": True, "t": now},
        )
        assert tid is not None
        tanker_ids.append(tid)

    # Illustrative 50% Direct-to-Tanker Government Subsidy rule:
    # Normal Rs. 5,000 -> Resident pays 50% (Rs. 2,500) + Gov pays 50% DIRECTLY to Tanker Owner (Rs. 2,500)
    sub_id = execute_insert(
        """INSERT INTO subsidy_configs
           (name, area_id, min_capacity_gallons, max_capacity_gallons, subsidy_type, subsidy_value,
            max_subsidy_pkr, monthly_quota_per_user, eligible_roles, is_active, notes, effective_from, effective_to, created_by, created_at)
           VALUES ('Karachi 50% Direct-to-Tanker Relief Subsidy (Demo)', NULL, 1000, 3000, 'PERCENT', 50.0,
                   2500.0, 2, 'resident,agriculture', :active,
                   'Illustrative 50/50 split: Resident pays 50% (e.g., Rs. 2,500) and Government/KW&SC pays 50% (Rs. 2,500) directly to tanker owner. Not an official approved rate.',
                   :ef, NULL, 'admin', :t)""",
        {"active": True, "ef": str(today), "t": now},
    )

    # Seed one illustrative booking with 50% direct-to-tanker subsidy pending settlement
    execute_insert(
        """INSERT INTO tanker_bookings
           (booking_code, tanker_id, provider_id, resident_user_id, area_id, neighborhood_id, delivery_address,
            requested_gallons, normal_price_pkr, subsidy_applied_pkr, customer_price_pkr, subsidy_config_id,
            complaint_id, status, preferred_date, notes, provider_notes, customer_payment_status, gov_settlement_status, created_at, updated_at)
           VALUES ('BKG-DEMO-001', :tid, :pid, :uid, :aid, :hid, 'Demo House, Block H, North Nazimabad',
                   2000, 5000.0, 2500.0, 2500.0, :subid, NULL, 'REQUESTED', :pd,
                   'Illustrative 50% direct subsidy booking following disputed supply SUP-DEMO-001.', NULL, 'UNPAID', 'PENDING GOV PAYMENT', :t, :t)""",
        {
            "tid": tanker_ids[1], "pid": p1, "uid": user_ids["resident1"],
            "aid": area_ids["North Nazimabad"], "hid": hood_ids[("North Nazimabad", "Block H")],
            "subid": sub_id, "pd": str(today + timedelta(days=1)), "t": now,
        },
    )

    # 7. Seed drainage / nala maintenance & monsoon checklist
    drainage_data = [
        ("Gujjar Nala", "Central", "North Nazimabad", "Desilting & Chokepoint Clearing", "IN PROGRESS", "Critical", False),
        ("Orangi Nala", "West", "Orangi Town", "Encroachment & Debris Removal", "NEEDS URGENT ATTENTION", "Critical", False),
        ("Mehmoodabad Nala", "East", "Shah Faisal Colony", "Pre-Monsoon Pumping Setup", "SCHEDULED", "High", False),
        ("Korangi Industrial Drain", "Korangi", "Korangi", "Culvert Maintenance", "COMPLETED", "Medium", True),
        ("Lyari River Stormwater Channel", "South", "Lyari", "Embankment Reinforcement", "IN PROGRESS", "High", False),
        ("Surjani Sector 7-A Storm Drain", "West", "Surjani Town", "Emergency Desilting", "NEEDS URGENT ATTENTION", "Critical", False),
    ]
    for dname, _dist, aname, ttype, st, prio, ready in drainage_data:
        execute_insert(
            """INSERT INTO drainage_tasks
               (area_id, nala_or_drain_name, task_type, status, priority, scheduled_date, completed_date,
                assigned_team, monsoon_ready, notes, is_demo, created_at, updated_at)
               VALUES (:aid, :dn, :tt, :st, :pr, :sd, :cd, 'Municipal Drainage Unit (Demo)', :mr, 'Illustrative pre-monsoon task record.', :demo, :t, :t)""",
            {
                "aid": area_ids[aname], "dn": dname, "tt": ttype, "st": st, "pr": prio,
                "sd": str(today + timedelta(days=3)), "cd": str(today - timedelta(days=2)) if st == "COMPLETED" else None,
                "mr": ready, "demo": True, "t": now,
            },
        )

    for aname, item, cat, done in [
        ("Surjani Town", "Deploy dewatering pumps at low-lying intersections", "Equipment", False),
        ("North Nazimabad", "Inspect KDA Chowrangi stormwater inlets", "Drainage", True),
        ("Orangi Town", "Clear bottleneck culverts along Orangi Nala", "Drainage", False),
        ("Clifton", "Check coastal drainage flap gates", "Coastal", True),
        ("Gulistan-e-Johar", "Stage emergency tanker and rescue contact roster", "Response", False),
        ("Korangi", "Verify industrial drain outfall clearance", "Drainage", True),
    ]:
        execute_insert(
            """INSERT INTO monsoon_checklist (area_id, item_name, category, is_completed, responsible_unit, updated_by, updated_at)
               VALUES (:aid, :item, :cat, :done, 'Emergency Readiness Cell (Demo)', 'kwsc_officer', :t)""",
            {"aid": area_ids[aname], "item": item, "cat": cat, "done": done, "t": now},
        )

    # 8. Seed rural / agriculture demo locations, schedules & requests
    loc1 = execute_insert(
        """INSERT INTO agriculture_locations
           (owner_user_id, village_name, district, province, canal_or_source, area_acres, primary_crop, latitude, longitude, is_active, created_at)
           VALUES (:uid, 'Goth Memon (Demo)', 'Malir', 'Sindh', 'Malir Basin / Tube-well', 18.5, 'Vegetables (Tomato/Onion)', 24.9250, 67.2600, :act, :t)""",
        {"uid": user_ids["farmer1"], "act": True, "t": now},
    )
    loc2 = execute_insert(
        """INSERT INTO agriculture_locations
           (owner_user_id, village_name, district, province, canal_or_source, area_acres, primary_crop, latitude, longitude, is_active, created_at)
           VALUES (:uid, 'Chak 12-B (Demo)', 'Thatta', 'Sindh', 'Kotri Barrage Distributary', 42.0, 'Rice', 24.7475, 67.9235, :act, :t)""",
        {"uid": user_ids["farmer1"], "act": True, "t": now},
    )
    if loc1 and loc2:
        execute_insert(
            """INSERT INTO irrigation_schedules (location_id, scheduled_date, duration_hours, water_allocated_m3, status, shortage_reported, notes, is_demo, created_at)
               VALUES (:lid, :sd, 6.0, 420.0, 'SCHEDULED', :sr, 'Demo rotational turn.', :demo, :t)""",
            {"lid": loc1, "sd": str(today + timedelta(days=2)), "sr": False, "demo": True, "t": now},
        )
        execute_insert(
            """INSERT INTO irrigation_schedules (location_id, scheduled_date, duration_hours, water_allocated_m3, status, shortage_reported, notes, is_demo, created_at)
               VALUES (:lid, :sd, 8.0, 950.0, 'SHORTAGE REPORTED', :sr, 'Tail-end canal flow lower than scheduled (demo).', :demo, :t)""",
            {"lid": loc2, "sd": str(today - timedelta(days=1)), "sr": True, "demo": True, "t": now},
        )
        execute_insert(
            """INSERT INTO irrigation_requests (location_id, user_id, request_type, crop_stage, soil_moisture_note, urgency, ai_recommendation, status, created_at, updated_at)
               VALUES (:lid, :uid, 'Supplemental Irrigation', 'Flowering', 'Topsoil drying rapidly during warm afternoon breeze.', 'High',
                       'Prefer early-morning drip/furrow watering to reduce evaporation loss; verify soil moisture at 15 cm depth before next release.', 'PENDING', :t, :t)""",
            {"lid": loc1, "uid": user_ids["farmer1"], "t": now},
        )

    # 9. Notifications
    execute_insert(
        """INSERT INTO notifications (target_user_id, target_role, target_area_id, title, message, category, related_entity_type, related_entity_id, is_read, created_at)
           VALUES (NULL, 'government', :aid, 'DISPUTED Supply Alert: North Nazimabad',
                   'SUP-DEMO-001 was flagged DISPUTED based on resident verification (2 NO, 1 PARTIAL). Investigation task created.',
                   'DISPUTE', 'water_supplies', :sid, :read, :t)""",
        {"aid": area_ids["North Nazimabad"], "sid": supply_ids["SUP-DEMO-001"], "read": False, "t": now},
    )
    execute_insert(
        """INSERT INTO notifications (target_user_id, target_role, target_area_id, title, message, category, related_entity_type, related_entity_id, is_read, created_at)
           VALUES (NULL, 'resident', :aid, 'Verify Water Supply: Orangi Town',
                   'KW&SC reported water supply SUP-DEMO-003 in Orangi Town (Sector 10). Did water arrive in your area?',
                   'VERIFICATION', 'water_supplies', :sid, :read, :t)""",
        {"aid": area_ids["Orangi Town"], "sid": supply_ids["SUP-DEMO-003"], "read": False, "t": now},
    )

    # 10. Audit log
    execute_insert(
        """INSERT INTO audit_logs (user_id, username, role, action, entity_type, entity_id, details, created_at)
           VALUES (NULL, 'system', 'system', 'DATABASE_SEEDED', 'system', 'init',
                   'Seeded 20 Karachi areas, neighborhoods, demo accounts, and clearly labeled illustrative sample records.', :t)""",
        {"t": now},
    )
