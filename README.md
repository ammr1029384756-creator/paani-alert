# PAANI ALERT — Every Drop Counts. Every Alert Matters.

AI-powered water supply, rainfall, flood intelligence, tanker marketplace, drainage maintenance, and rural irrigation platform built with **Python, Streamlit, SQLAlchemy (SQLite/PostgreSQL), Scikit-learn, Plotly, Folium, Open-Meteo, and Google Gemini API**.

Initially focused on **Karachi, Pakistan**, using **Karachi Water & Sewerage Corporation (KW&SC)** as the municipal water and sewerage authority (not WAPDA), and extensible to other cities and rural areas.

---

## Key Modules Implemented

1. **Multi-Role Authentication & RBAC** (PBKDF2-HMAC-SHA256 salted password hashing + audit logs)
   - Government / Water Supply Authority (`KW&SC`)
   - General Public / Residents
   - Water Tanker Owners
   - Agriculture / Rural Water Management
   - Super Administrator
2. **Karachi Water Supply Tracking (20 Areas + Neighborhoods)**
   - Clear separation between *Scheduled* and *Actual* supply.
   - Tracks source categories, expected coverage/gallons, authority user, timestamps, and status.
3. **Independent Resident Supply Verification & Disputed Detection**
   - Authority-reported records are **never** automatically verified.
   - Four options: `YES`, `NO`, `PARTIAL`, `NOT SURE`. Silence stays `PENDING`.
   - Duplicate prevention via unique `(supply_id, user_id)` DB constraint.
   - Configurable thresholds (`min_responses_for_verification`, `confirm_ratio_threshold`, `dispute_ratio_threshold`).
   - Automatic `DISPUTED` marking, authority notification, and investigation task creation.
4. **Interactive Karachi Map (Folium)**
   - All 9 color-coded marker categories (Green, Yellow, Red, Blue, Orange, Purple, Dark Red, Cyan, Grey).
   - Rich popups with supply schedule, verification counts, active complaints, tanker availability, flood baseline risk, and drainage status.
   - Filters for area, supply status, complaint type, flood risk, and layer visibility.
5. **Water Tanker Marketplace & Transparent Subsidy Engine**
   - Optional booking flow after a shortage complaint (users can always skip).
   - Provider fleet management, availability toggles, pricing, accept/reject/dispatch/deliver workflow.
   - Full Admin subsidy configuration: area scope, capacity bounds, FIXED or PERCENT discount, cap, monthly quota, eligible roles, effective dates.
6. **Weather, ML Flood Risk & Demand Forecasting**
   - Live **Open-Meteo** Karachi weather & 7-day rainfall forecast (no API key needed; optional OpenWeatherMap fallback).
   - Scikit-learn `RandomForestClassifier` flood risk estimator with feature importance & probability breakdown.
   - Scikit-learn `GradientBoostingRegressor` 7-day water demand predictor.
7. **AI Paani Assistant & Gemini Vision**
   - Uses `google-genai` when `GEMINI_API_KEY` is configured (with graceful local fallback mode when unset).
   - Analyzes uploaded leakage/flooding/drainage photos and generates irrigation advice.
8. **Drainage, Nala Maintenance & Monsoon Preparedness**
   - Task tracking, monsoon readiness toggles, and interactive readiness checklist.
9. **Agriculture & Rural Water Management**
   - Village/farm registration, irrigation schedules, shortage reporting, and AI-assisted irrigation requests.
10. **Super Administrator Control Center**
    - Users/roles, locations/neighborhoods, suspicious report review queue, tanker provider verification, subsidy rules, system settings, and audit logs.

---

## Local Quick Start

```bash
pip install -r requirements.txt
copy .env.example .env
streamlit run app.py
```

By default, local development uses SQLite at `data/paani_alert.db` and seeds 20 Karachi areas plus clearly labeled **illustrative/demo records**.

### Demo Accounts (Local Testing Only)

| Role | Username | Password |
|---|---|---|
| Super Administrator | `admin` | `Admin@123` |
| KW&SC Authority | `kwsc_officer` | `Kwsc@123` |
| Resident (North Nazimabad) | `resident1` | `Resident@123` |
| Resident (Gulshan-e-Iqbal) | `resident4` | `Resident@123` |
| Tanker Owner | `tanker1` | `Tanker@123` |
| Agriculture / Rural | `farmer1` | `Farmer@123` |

> **Security note:** Replace demo credentials and set a strong `SESSION_SECRET` before any public deployment.

---

## Production Deployment (Docker + Google Cloud Run + PostgreSQL)

1. Build and push container image (e.g., Artifact Registry):
   ```bash
   gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/paani-alert
   ```
2. Store secrets in **Google Secret Manager**:
   - `DATABASE_URL` (PostgreSQL SQLAlchemy URL, e.g., Cloud SQL Postgres)
   - `GEMINI_API_KEY`
   - `SESSION_SECRET`
3. Deploy to **Google Cloud Run**:
   ```bash
   gcloud run deploy paani-alert \
     --image gcr.io/YOUR_PROJECT_ID/paani-alert \
     --region asia-south1 \
     --allow-unauthenticated \
     --set-secrets="DATABASE_URL=DATABASE_URL:latest,GEMINI_API_KEY=GEMINI_API_KEY:latest,SESSION_SECRET=SESSION_SECRET:latest"
   ```

---

## Transparency & Data Disclaimers

- Seeded supply records, incidents, tanker listings, subsidy values (e.g., Rs. 5,000 normal − Rs. 1,500 subsidy = Rs. 3,500 customer price), and irrigation entries are **illustrative demo records**, not official live KW&SC incidents or government-approved tariffs.
- Map coordinates represent **approximate Karachi area centroids**, not street-level addresses.
- ML flood risk and demand models are **synthetic-calibrated baseline models** and should be paired with official PMD, PDMA Sindh, NDMA, and KW&SC advisories.
