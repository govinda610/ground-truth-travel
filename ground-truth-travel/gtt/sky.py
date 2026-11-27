"""Sun and moon by calculation, never by guess: rise/set times, phase, illumination, and whether the sky is dark."""
from __future__ import annotations

import datetime as dt
import math

from .util import GttError, parse_date

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


def _astral():
    try:
        import astral  # noqa: F401
        from astral import Observer
        from astral import moon, sun
        return Observer, moon, sun
    except ImportError as e:
        raise GttError("the 'astral' package is missing", "run gtt through bin/gtt (it adds astral via uv) or pip install astral",
                       "missing_dependency") from e


PHASES = [(1.0, "new"), (6.0, "waxing crescent"), (8.0, "first quarter"), (13.0, "waxing gibbous"),
          (15.0, "full"), (20.0, "waning gibbous"), (22.0, "last quarter"), (27.0, "waning crescent"), (28.1, "new")]


def phase_name(age: float) -> str:
    return next(name for limit, name in PHASES if age < limit)


def illumination(age: float) -> int:
    """Approximate % of the disc lit (astral's phase runs 0..28, 14 = full). Good to about +-3%."""
    return round((1 - math.cos(2 * math.pi * age / 28)) / 2 * 100)


def _tz(name: str):
    if not name:
        raise GttError("a time zone is needed", "pass --tz, e.g. Asia/Kolkata (or set \"tz\" in trip.json)", "bad_input")
    try:
        return ZoneInfo(name)
    except Exception as e:
        raise GttError(f"unknown time zone {name!r}", "use an IANA name such as Asia/Kolkata", "bad_input") from e


def _safe(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except ValueError:  # astral raises when the body never rises or sets that day
        return None


def _hm(t):
    return t.strftime("%H:%M") if t else None


def day(lat: float, lon: float, date: str, tz: str, at: str | None = None, elevation_m: float = 0) -> dict:
    Observer, moon, sun = _astral()
    zone, d = _tz(tz), parse_date(date)
    obs = Observer(latitude=lat, longitude=lon, elevation=elevation_m)
    s = _safe(sun.sun, obs, date=d, tzinfo=zone) or {}
    astro = _safe(sun.sun, obs, date=d, tzinfo=zone, dawn_dusk_depression=18) or {}
    age = moon.phase(d)
    out = {
        "date": d.isoformat(), "tz": tz,
        "sunrise": _hm(s.get("sunrise")), "sunset": _hm(s.get("sunset")),
        "civil_dusk": _hm(s.get("dusk")), "astronomical_dusk": _hm(astro.get("dusk")),
        "moonrise": _hm(_safe(moon.moonrise, obs, d, zone)), "moonset": _hm(_safe(moon.moonset, obs, d, zone)),
        "moon_phase": phase_name(age), "moon_age_days": round(age, 1), "moon_illumination_pct": illumination(age),
    }
    if at:
        out["at"] = at_time(obs, moon, sun, d, at, zone, age)
    return out


def at_time(obs, moon, sun, d, hhmm: str, zone, age: float) -> dict:
    try:
        h, m = (int(x) for x in hhmm.split(":"))
    except ValueError as e:
        raise GttError(f"bad time {hhmm!r}; use HH:MM", code="bad_input") from e
    when = dt.datetime(d.year, d.month, d.day, h, m, tzinfo=zone)
    moon_alt = moon.elevation(obs, when.astimezone(dt.timezone.utc))
    sun_alt = sun.elevation(obs, when)
    lit = illumination(age)
    moon_up = moon_alt > 0
    if sun_alt > -6:
        sky = "daylight or civil twilight"
    elif sun_alt > -18:
        sky = "twilight (not fully dark)"
    elif moon_up and lit >= 40:
        sky = "bright moonlight: stars and Milky Way washed out"
    elif moon_up and lit >= 15:
        sky = "some moonlight: bright stars only"
    else:
        sky = "dark sky (moon down or thin)"
    return {"time": hhmm, "sun_altitude_deg": round(sun_alt, 1), "moon_altitude_deg": round(moon_alt, 1),
            "moon_azimuth_deg": round(moon.azimuth(obs, when.astimezone(dt.timezone.utc)), 1),
            "moon_up": moon_up, "sky": sky,
            "dark_enough_for_stars": sun_alt <= -18 and (not moon_up or lit < 15),
            "moonlit_landscape": moon_up and lit >= 60 and sun_alt <= -6}


def sky(lat: float, lon: float, date: str, tz: str, days: int = 1, at: str | None = None) -> dict:
    start = parse_date(date)
    rows = [day(lat, lon, (start + dt.timedelta(days=i)).isoformat(), tz, at) for i in range(max(1, min(days, 31)))]
    return {"ok": True, "lat": lat, "lon": lon, "days": rows,
            "note": "Calculated with astral for this exact point. Floodlights, haze and clouds are not modelled."}


def register(sub) -> None:
    p = sub.add_parser("sky", help="sun/moon times, phase, and whether it will be dark at a time")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--date", required=True, help="YYYY-MM-DD (local date)")
    p.add_argument("--tz", required=True, help="IANA zone, e.g. Asia/Kolkata")
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--at", help="HH:MM local: report moon/sun altitude and darkness at this time")
    p.set_defaults(fn=lambda a: sky(a.lat, a.lon, a.date, a.tz, a.days, a.at))
