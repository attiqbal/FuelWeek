"""Daily forecast from Open-Meteo (free, no key): https://open-meteo.com/en/docs"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select

from .db import WeatherCache

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

CITIES = {  # AU + NZ launch cities
    "Sydney": (-33.8688, 151.2093), "Melbourne": (-37.8136, 144.9631), "Brisbane": (-27.4698, 153.0251),
    "Perth": (-31.9523, 115.8613), "Adelaide": (-34.9285, 138.6007), "Hobart": (-42.8821, 147.3272),
    "Darwin": (-12.4634, 130.8456), "Canberra": (-35.2809, 149.1300), "Gold Coast": (-28.0167, 153.4000),
    "Newcastle": (-32.9283, 151.7817), "Auckland": (-36.8485, 174.7633), "Wellington": (-41.2865, 174.7762),
}


def coords(city: str | None, lat: float | None = None, lon: float | None = None) -> tuple[float, float]:
    if lat is not None and lon is not None:
        return lat, lon
    if city in CITIES:
        return CITIES[city]
    return geocode(city or "Sydney")


def geocode(name: str, client: httpx.Client | None = None) -> tuple[float, float]:
    c = client or httpx.Client(timeout=15)
    r = c.get(GEOCODE_URL, params={"name": name, "count": 1, "language": "en", "format": "json"})
    r.raise_for_status()
    res = r.json().get("results") or []
    if not res:
        raise LookupError(f"Unknown place: {name}")
    return res[0]["latitude"], res[0]["longitude"]


def fetch_forecast(lat: float, lon: float, client: httpx.Client | None = None) -> dict:
    c = client or httpx.Client(timeout=15)
    r = c.get(FORECAST_URL, params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 16,
        "past_days": 1,  # a phone or server behind local time still asks for "yesterday"
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max,weather_code",
    })
    r.raise_for_status()
    return r.json()


def forecast(session, lat: float, lon: float, client: httpx.Client | None = None, max_age_h: float = 3) -> dict:
    """Cached forecast: {date_iso: {...}} plus metadata."""
    lat, lon = round(lat, 3), round(lon, 3)
    cached = session.scalars(select(WeatherCache).where(WeatherCache.lat == lat, WeatherCache.lon == lon)
                             .order_by(WeatherCache.fetched_at.desc())).first()
    if cached and datetime.utcnow() - cached.fetched_at < timedelta(hours=max_age_h):
        body = cached.body
    else:
        body = fetch_forecast(lat, lon, client)
        session.add(WeatherCache(lat=lat, lon=lon, body=body))
        session.commit()
    d = body["daily"]
    days = {}
    for i, iso in enumerate(d["time"]):
        days[iso] = {"max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
                     "rain_pct": (d.get("precipitation_probability_max") or [None] * 99)[i],
                     "uv": (d.get("uv_index_max") or [None] * 99)[i]}
    return {"source": "Open-Meteo", "timezone": body.get("timezone"), "days": days}


def day_weather(fc: dict | None, d: date) -> dict | None:
    if not fc:
        return None
    return fc["days"].get(d.isoformat())
