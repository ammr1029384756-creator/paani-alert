"""Machine Learning module: Flood Risk Estimation & Water Demand Predictive Analytics."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier

from database.db import execute_insert
from services.auth import now_iso

MODEL_VERSION = "paani-rf-flood-v1.0 (synthetic-calibrated baseline)"
DEMAND_MODEL_VERSION = "paani-gbr-demand-v1.0 (synthetic-calibrated baseline)"

_FLOOD_MODEL: RandomForestClassifier | None = None
_DEMAND_MODEL: GradientBoostingRegressor | None = None


def _get_flood_model() -> RandomForestClassifier:
    """Train a calibrated RandomForest flood risk estimator on domain-structured synthetic data."""
    global _FLOOD_MODEL
    if _FLOOD_MODEL is not None:
        return _FLOOD_MODEL

    rng = np.random.default_rng(42)
    n = 1200
    rainfall_24h = rng.uniform(0, 220, n)       # mm / 24h
    drainage_score = rng.uniform(0, 100, n)     # 0=severely blocked, 100=clean
    elevation_risk = rng.uniform(0, 100, n)     # 0=high ground, 100=low-lying depression
    impervious_pct = rng.uniform(35, 95, n)     # urban runoff factor

    score = (
        0.52 * (rainfall_24h / 220.0)
        + 0.25 * (1.0 - drainage_score / 100.0)
        + 0.16 * (elevation_risk / 100.0)
        + 0.07 * (impervious_pct / 100.0)
        + rng.normal(0, 0.04, n)
    )
    labels = np.where(score >= 0.68, 3, np.where(score >= 0.50, 2, np.where(score >= 0.30, 1, 0)))

    X = np.column_stack([rainfall_24h, drainage_score, elevation_risk, impervious_pct])
    model = RandomForestClassifier(n_estimators=120, max_depth=8, random_state=42)
    model.fit(X, labels)
    _FLOOD_MODEL = model
    return model


def predict_flood_risk(
    rainfall_mm_24h: float,
    drainage_score: float,
    elevation_risk: float,
    impervious_pct: float = 75.0,
    area_id: int | None = None,
    save_log: bool = False,
) -> dict[str, Any]:
    model = _get_flood_model()
    X = np.array([[rainfall_mm_24h, drainage_score, elevation_risk, impervious_pct]])
    probs = model.predict_proba(X)[0]
    pred_idx = int(np.argmax(probs))
    labels = ["Low", "Moderate", "High", "Critical"]
    risk_level = labels[pred_idx]
    high_or_crit_prob = float(probs[2] + probs[3]) if len(probs) >= 4 else float(probs[pred_idx])

    if save_log and area_id is not None:
        execute_insert(
            """INSERT INTO flood_risk_logs
               (area_id, rainfall_mm_24h, drainage_score, elevation_risk, predicted_risk_level,
                risk_probability, model_version, notes, created_at)
               VALUES (:aid, :rain, :ds, :er, :lvl, :prob, :mv, :notes, :t)""",
            {
                "aid": area_id,
                "rain": rainfall_mm_24h,
                "ds": drainage_score,
                "er": elevation_risk,
                "lvl": risk_level,
                "prob": round(high_or_crit_prob, 4),
                "mv": MODEL_VERSION,
                "notes": "Baseline ML estimate — validate with official PMD/NDMA/PDMA alerts.",
                "t": now_iso(),
            },
        )

    importances = model.feature_importances_
    return {
        "risk_level": risk_level,
        "class_probabilities": {labels[i]: round(float(probs[i]), 3) for i in range(len(labels))},
        "high_or_critical_probability": round(high_or_crit_prob, 3),
        "model_version": MODEL_VERSION,
        "feature_importance": {
            "24h Rainfall (mm)": round(float(importances[0]), 3),
            "Drainage Condition": round(float(importances[1]), 3),
            "Low-Lying Elevation Risk": round(float(importances[2]), 3),
            "Impervious Urban Surface": round(float(importances[3]), 3),
        },
    }


def _get_demand_model() -> GradientBoostingRegressor:
    global _DEMAND_MODEL
    if _DEMAND_MODEL is not None:
        return _DEMAND_MODEL

    rng = np.random.default_rng(7)
    n = 900
    population_k = rng.uniform(100, 1600, n)   # thousands
    temp_c = rng.uniform(20, 44, n)
    days_since_supply = rng.uniform(0, 10, n)
    summer_flag = (temp_c >= 33).astype(float)

    # Demand in million gallons/day (MGD) — illustrative baseline curve
    mgd = (
        0.042 * population_k
        * (1.0 + 0.025 * np.maximum(temp_c - 25, 0))
        * (1.0 + 0.08 * days_since_supply)
        + 1.8 * summer_flag
        + rng.normal(0, 1.5, n)
    )
    mgd = np.clip(mgd, 1.0, None)
    X = np.column_stack([population_k, temp_c, days_since_supply, summer_flag])
    model = GradientBoostingRegressor(n_estimators=100, max_depth=4, random_state=7)
    model.fit(X, mgd)
    _DEMAND_MODEL = model
    return model


def forecast_water_demand(
    population_estimate: int,
    expected_temp_c: float,
    days_since_last_supply: float,
    horizon_days: int = 7,
) -> pd.DataFrame:
    model = _get_demand_model()
    pop_k = max(population_estimate / 1000.0, 10.0)
    rows = []
    for day in range(1, horizon_days + 1):
        d_since = days_since_last_supply + (day - 1)
        t = expected_temp_c + np.sin(day * 0.8) * 1.2
        s_flag = 1.0 if t >= 33 else 0.0
        pred_mgd = float(model.predict(np.array([[pop_k, t, d_since, s_flag]]))[0])
        rows.append(
            {
                "Day": f"Day +{day}",
                "Expected Temp (°C)": round(t, 1),
                "Days Since Supply": round(d_since, 1),
                "Estimated Demand (MGD)": round(pred_mgd, 2),
                "Approx. Tankers Equivalent (2,000 gal)": int(round(pred_mgd * 1_000_000 / 2000 / 25)),
            }
        )
    return pd.DataFrame(rows)
