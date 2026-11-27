"""Weather for a date: a forecast when the date is close, otherwise 10-year climate normals (Open-Meteo, no key)."""
from __future__ import annotations

import datetime as dt
from statistics import mean

from .util import GttError, cache_get, cache_put, http_json, parse_date, qs

FORECAST = "https://api.open-meteo.com/v1/forecast"
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
DAILY = "temperature_2m_max,temperature_2m_min,precipitation_sum,cloud_cover_mean,wind_speed_10m_max"


def weather(lat: float, lon: float, date: str, days: int = 1, years: int = 10) -> dict:
    start = parse_date(date)
    end = start + dt.timedelta(days=max(1, min(days, 14)) - 1)
    today = dt.date.today()
    if end <= today + dt.timedelta(days=14) and start >= today - dt.timedelta(days=1):
        res = http_json(f"{FORECAST}?{qs({'latitude': lat, 'longitude': lon, 'daily': DAILY + ',precipitation_probability_max', 'start_date': start.isoformat(), 'end_date': end.isoformat(), 'timezone': 'auto'})}")
        d = res["daily"]
        rows = [{"date": d["time"][i], "max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
                 "rain_mm": d["precipitation_sum"][i], "rain_chance_pct": d.get("precipitation_probability_max", [None] * 99)[i],
                 "cloud_pct": d.get("cloud_cover_mean", [None] * 99)[i], "wind_max_kmh": d["wind_speed_10m_max"][i]}
                for i in range(len(d["time"]))]
        return {"ok": True, "kind": "forecast", "source": "open-meteo forecast", "days": rows,
                "note": "Forecasts beyond ~5 days are rough; re-check 48 h before."}
    return normals(lat, lon, start, end, years)


def normals(lat: float, lon: float, start: dt.date, end: dt.date, years: int = 10) -> dict:
    key = f"{lat:.2f},{lon:.2f},{start.strftime('%m-%d')},{end.strftime('%m-%d')},{years}"
    hit = cache_get("climate", key, 180 * 86400)
    if hit:
        return hit
    maxs, mins, rain, cloud, wet = [], [], [], [], []
    this_year = dt.date.today().year
    for y in range(this_year - years, this_year):
        try:
            s, e = start.replace(year=y) - dt.timedelta(days=3), end.replace(year=y) + dt.timedelta(days=3)
        except ValueError:  # 29 Feb
            continue
        res = http_json(f"{ARCHIVE}?{qs({'latitude': lat, 'longitude': lon, 'daily': DAILY, 'start_date': s.isoformat(), 'end_date': e.isoformat(), 'timezone': 'auto'})}")
        d = res.get("daily", {})
        maxs += [x for x in d.get("temperature_2m_max", []) if x is not None]
        mins += [x for x in d.get("temperature_2m_min", []) if x is not None]
        r = [x for x in d.get("precipitation_sum", []) if x is not None]
        rain += r
        wet += [1 if x >= 1 else 0 for x in r]
        cloud += [x for x in d.get("cloud_cover_mean", []) if x is not None]
    if not maxs:
        raise GttError("no climate data for that point", code="no_data")
    out = {"ok": True, "kind": "climate_normals", "source": f"Open-Meteo ERA5 archive, {years} years, +-3 days around the dates",
           "window": f"{start.strftime('%d %b')} - {end.strftime('%d %b')}", "avg_max_c": round(mean(maxs), 1),
           "avg_min_c": round(mean(mins), 1), "rainy_day_share": round(mean(wet), 2) if wet else None,
           "avg_rain_mm_per_day": round(mean(rain), 1) if rain else None, "avg_cloud_pct": round(mean(cloud)) if cloud else None,
           "note": "Typical conditions, not a forecast. Reanalysis grid is ~10-25 km: valleys and hilltops differ."}
    cache_put("climate", key, out)
    return out


def register(sub) -> None:
    p = sub.add_parser("weather", help="forecast (<=14 days out) or 10-year climate normals for dates")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--years", type=int, default=10)
    p.set_defaults(fn=lambda a: weather(a.lat, a.lon, a.date, a.days, a.years))
