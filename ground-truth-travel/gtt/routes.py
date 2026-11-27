"""Real drive times, best stop order and travel-time matrices.

Google Routes API when a key is set (GTT_ROUTES_API_KEY, or GOOGLE_MAPS_API_KEY; or a macOS keychain item named in
GTT_ROUTES_KEYCHAIN). Otherwise OSRM + Nominatim (free, OpenStreetMap; free-flow times, so add a margin).
"""
from __future__ import annotations

import re

from .util import GttError, cache_get, cache_put, http_json, qs, secret, spend, throttle

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
OSRM = "https://router.project-osrm.org"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
MODES = {"drive": "DRIVE", "walk": "WALK", "bicycle": "BICYCLE", "two_wheeler": "TWO_WHEELER", "transit": "TRANSIT"}


def routes_key() -> str | None:
    return secret("GTT_ROUTES_API_KEY", "GOOGLE_MAPS_API_KEY", keychain_env="GTT_ROUTES_KEYCHAIN")


def _waypoint(stop: str) -> dict:
    m = LATLON.match(stop)
    if m:
        return {"location": {"latLng": {"latitude": float(m.group(1)), "longitude": float(m.group(2))}}}
    if stop.startswith("place_id:"):
        return {"placeId": stop.split(":", 1)[1]}
    return {"address": stop}


def _secs(s: str | None) -> float:
    return float(str(s or "0s").rstrip("s") or 0)


def geocode(stop: str) -> tuple[float, float, str]:
    """Free geocoding through Nominatim (1 request/second, cached for 30 days)."""
    m = LATLON.match(stop)
    if m:
        return float(m.group(1)), float(m.group(2)), stop
    hit = cache_get("geocode", stop.lower(), 30 * 86400)
    if hit:
        return hit["lat"], hit["lon"], hit["name"]
    throttle("nominatim", 1.1)
    res = http_json(f"{NOMINATIM}?{qs({'q': stop, 'format': 'jsonv2', 'limit': 1})}")
    if not res:
        raise GttError(f"could not find {stop!r} on OpenStreetMap", "add the district/state/country, or pass lat,lon", "not_found")
    out = {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"]), "name": res[0].get("display_name", stop)}
    cache_put("geocode", stop.lower(), out)
    return out["lat"], out["lon"], out["name"]


def route(stops: list[str], optimize: bool = False, mode: str = "drive", depart: str | None = None,
          traffic: bool = False, provider: str = "auto") -> dict:
    if len(stops) < 2:
        raise GttError("need at least two stops", code="bad_input")
    key = routes_key() if provider in ("auto", "google") else None
    if provider == "google" and not key:
        raise GttError("no Google Routes key", "set GTT_ROUTES_API_KEY (see references/tools-and-setup.md) or use --provider osm", "no_key")
    if key:
        return _google_route(key, stops, optimize, mode, depart, traffic)
    return _osrm_route(stops, optimize, mode)


def _google_route(key, stops, optimize, mode, depart, traffic) -> dict:
    body = {"origin": _waypoint(stops[0]), "destination": _waypoint(stops[-1]),
            "intermediates": [_waypoint(s) for s in stops[1:-1]], "travelMode": MODES.get(mode, "DRIVE"),
            "languageCode": "en-US", "units": "METRIC"}
    if body["travelMode"] in ("DRIVE", "TWO_WHEELER"):
        # Google refuses a departure time without traffic-aware routing, and refuses stop optimisation with OPTIMAL.
        body["routingPreference"] = "TRAFFIC_AWARE" if (traffic or depart) else "TRAFFIC_UNAWARE"
    if depart:
        body["departureTime"] = depart
    if optimize and len(stops) > 3:
        body["optimizeWaypointOrder"] = True
    spend("routes")
    fields = "routes.duration,routes.distanceMeters,routes.legs.duration,routes.legs.distanceMeters,routes.optimizedIntermediateWaypointIndex,routes.warnings"
    res = http_json(ROUTES_URL, "POST", body, {"X-Goog-Api-Key": key, "X-Goog-FieldMask": fields})
    if not res.get("routes"):
        raise GttError("Google found no route", "check stop names; ferries/borders may block driving", "no_route")
    rt = res["routes"][0]
    order = list(range(len(stops)))
    if rt.get("optimizedIntermediateWaypointIndex"):
        order = [0] + [i + 1 for i in rt["optimizedIntermediateWaypointIndex"]] + [len(stops) - 1]
    ordered = [stops[i] for i in order]
    legs = [{"from": ordered[i], "to": ordered[i + 1], "km": round(l.get("distanceMeters", 0) / 1000, 1),
             "hours": round(_secs(l.get("duration")) / 3600, 2)} for i, l in enumerate(rt.get("legs", []))]
    return {"ok": True, "provider": "google_routes", "order": ordered, "legs": legs,
            "total_km": round(rt.get("distanceMeters", 0) / 1000, 1), "total_hours": round(_secs(rt.get("duration")) / 3600, 2),
            "traffic_aware": body.get("routingPreference") == "TRAFFIC_AWARE", "warnings": rt.get("warnings", []),
            "note": "Driving time only; add stops for food, fuel and photos (about 15-25% on long days)."}


def _osrm_route(stops, optimize, mode) -> dict:
    if mode not in ("drive",):
        raise GttError("the free fallback only does driving", "set a Google Routes key for walk/transit", "unsupported")
    pts = [geocode(s) for s in stops]
    coords = ";".join(f"{lon},{lat}" for lat, lon, _ in pts)
    if optimize and len(stops) > 3:
        res = http_json(f"{OSRM}/trip/v1/driving/{coords}?source=first&destination=last&roundtrip=false&overview=false")
        trip = res["trips"][0]
        order = sorted(range(len(stops)), key=lambda i: res["waypoints"][i]["waypoint_index"])
        legs_raw = trip["legs"]
        total_m, total_s = trip["distance"], trip["duration"]
    else:
        res = http_json(f"{OSRM}/route/v1/driving/{coords}?overview=false")
        if res.get("code") != "Ok":
            raise GttError(f"OSRM: {res.get('message', res.get('code'))}", code="no_route")
        order = list(range(len(stops)))
        legs_raw = res["routes"][0]["legs"]
        total_m, total_s = res["routes"][0]["distance"], res["routes"][0]["duration"]
    ordered = [stops[i] for i in order]
    legs = [{"from": ordered[i], "to": ordered[i + 1], "km": round(l["distance"] / 1000, 1), "hours": round(l["duration"] / 3600, 2)}
            for i, l in enumerate(legs_raw)]
    return {"ok": True, "provider": "osrm", "order": ordered, "legs": legs, "total_km": round(total_m / 1000, 1),
            "total_hours": round(total_s / 3600, 2), "geocoded": {s: n for s, (_, _, n) in zip(stops, pts)},
            "note": "OSRM free-flow time with no traffic: on Indian highways and hill roads add 25-40%. Check geocoded names."}


def matrix(origins: list[str], destinations: list[str], mode: str = "drive") -> dict:
    key = routes_key()
    if key:
        spend("route_matrix_elements", len(origins) * len(destinations))
        body = {"origins": [{"waypoint": _waypoint(o)} for o in origins],
                "destinations": [{"waypoint": _waypoint(d)} for d in destinations], "travelMode": MODES.get(mode, "DRIVE")}
        res = http_json(MATRIX_URL, "POST", body, {"X-Goog-Api-Key": key,
                        "X-Goog-FieldMask": "originIndex,destinationIndex,duration,distanceMeters,condition"})
        cells = [{"from": origins[c.get("originIndex", 0)], "to": destinations[c.get("destinationIndex", 0)],
                  "km": round(c.get("distanceMeters", 0) / 1000, 1) if c.get("condition") == "ROUTE_EXISTS" else None,
                  "hours": round(_secs(c.get("duration")) / 3600, 2) if c.get("condition") == "ROUTE_EXISTS" else None}
                 for c in res]
        provider = "google_routes"
    else:
        pts = [geocode(s) for s in origins + destinations]
        coords = ";".join(f"{lon},{lat}" for lat, lon, _ in pts)
        src = ";".join(str(i) for i in range(len(origins)))
        dst = ";".join(str(len(origins) + i) for i in range(len(destinations)))
        res = http_json(f"{OSRM}/table/v1/driving/{coords}?sources={src}&destinations={dst}&annotations=duration,distance")
        cells = [{"from": o, "to": d, "km": round(res["distances"][i][j] / 1000, 1) if res["distances"][i][j] is not None else None,
                  "hours": round(res["durations"][i][j] / 3600, 2) if res["durations"][i][j] is not None else None}
                 for i, o in enumerate(origins) for j, d in enumerate(destinations)]
        provider = "osrm"
    return {"ok": True, "provider": provider, "cells": sorted(cells, key=lambda c: (c["from"], c["to"]))}


def register(sub) -> None:
    p = sub.add_parser("route", help="drive time/distance between stops; --optimize finds the best stop order")
    p.add_argument("stops", nargs="+", help="place names, 'lat,lon', or place_id:<id>; first=start, last=end")
    p.add_argument("--optimize", action="store_true", help="reorder the middle stops for the shortest trip")
    p.add_argument("--mode", default="drive", choices=sorted(MODES))
    p.add_argument("--depart", help="RFC3339 departure time (uses live/typical traffic)")
    p.add_argument("--traffic", action="store_true")
    p.add_argument("--provider", default="auto", choices=["auto", "google", "osm"])
    p.set_defaults(fn=lambda a: route(a.stops, a.optimize, a.mode, a.depart, a.traffic, a.provider))
    m = sub.add_parser("matrix", help="travel times from each origin to each destination (compare bases)")
    m.add_argument("--from", dest="origins", nargs="+", required=True)
    m.add_argument("--to", dest="dests", nargs="+", required=True)
    m.add_argument("--mode", default="drive", choices=sorted(MODES))
    m.set_defaults(fn=lambda a: matrix(a.origins, a.dests, a.mode))
