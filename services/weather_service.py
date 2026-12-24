"""Live Weather & Rainfall Forecast Service (Open-Meteo public API + optional OpenWeatherMap)."""
from __future__ import annotations

from typing import Any

import requests

from config.settings import KARACHI_LAT, KARACHI_LON, WEATHER_API_KEY


def fetch_karachi_weather(lat: float = KARACHI_LAT, lon: float = KARACHI_LON) -> dict[str, Any]:
    """Fetch real-time weather and 7-day rainfall forecast from Open-Meteo (no key required)."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
        "timezone": "Asia/Karachi",
        "forecast_days": 7,
    }
    try:
        resp = requests.get(url, params=params, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        return {
            "source": "Open-Meteo Public Weather API (Live)",
            "ok": True,
            "current": data.get("current", {}),
            "daily": data.get("daily", {}),
            "error": None,
        }
    except Exception as exc:
        # Optional OpenWeatherMap fallback if configured
        if WEATHER_API_KEY:
            try:
                owm = requests.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={"lat": lat, "lon": lon, "appid": WEATHER_API_KEY, "units": "metric"},
                    timeout=8,
                )
                owm.raise_for_status()
                j = owm.json()
                return {
                    "source": "OpenWeatherMap API (Live)",
                    "ok": True,
                    "current": {
                        "temperature_2m": j.get("main", {}).get("temp"),
                        "relative_humidity_2m": j.get("main", {}).get("humidity"),
                        "precipitation": j.get("rain", {}).get("1h", 0.0),
                        "wind_speed_10m": j.get("wind", {}).get("speed"),
                    },
                    "daily": {},
                    "error": None,
                }
            except Exception as owm_exc:
                return {"source": "Unavailable", "ok": False, "current": {}, "daily": {}, "error": str(owm_exc)}
        return {"source": "Offline / Unavailable", "ok": False, "current": {}, "daily": {}, "error": str(exc)}
