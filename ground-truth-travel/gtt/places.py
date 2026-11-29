"""Does a place exist, is it open, how is it rated: Google Places API (New), with field masks priced per need.

level=basic    name, address, location, business status            (Text Search Pro SKU)
level=ratings  + rating, review count, price level, hours, website    (Enterprise SKU)
level=reviews  + up to 5 reviews and Google's AI review summary       (Enterprise + Atmosphere SKU)

Five reviews are not enough to judge a place: for a review audit use `gtt reviews import-gosom` on a full scrape.
Key: GTT_PLACES_API_KEY or GOOGLE_MAPS_API_KEY (or a keychain item named in GTT_PLACES_KEYCHAIN).
Without a key: OpenStreetMap (exists or not; no status or ratings).
"""
from __future__ import annotations

import re

from .routes import NOMINATIM
from .util import GttError, cache_get, cache_put, http_json, now_utc, qs, secret, spend, throttle

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
BASIC = ["id", "displayName", "formattedAddress", "location", "businessStatus", "googleMapsUri", "types"]
RATINGS = BASIC + ["rating", "userRatingCount", "priceLevel", "regularOpeningHours.weekdayDescriptions", "websiteUri"]
REVIEWS = RATINGS + ["reviews", "reviewSummary"]
LEVELS = {"basic": (BASIC, "places_pro"), "ratings": (RATINGS, "places_enterprise"), "reviews": (REVIEWS, "places_atmosphere")}
STOP = {"the", "a", "an", "and", "of", "hotel", "resort", "spa", "club", "cafe", "café", "restaurant", "homestay", "guest",
        "house", "palace", "inn", "lodge", "villa", "cottage", "camp", "safari", "tours", "tour", "travel", "park", "temple",
        "fort", "museum", "lake", "beach", "point", "view", "viewpoint", "national", "site", "gate", "road", "street"}


def places_key() -> str | None:
    return secret("GTT_PLACES_API_KEY", "GOOGLE_MAPS_API_KEY", keychain_env="GTT_PLACES_KEYCHAIN")


def _days_since(stamp: str | None) -> int | None:
    import datetime as dt
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        return (now_utc() - t).days
    except (TypeError, ValueError):
        return None


def _tokens(text: str) -> set:
    import re
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in STOP and len(t) > 1}


def _matches(query: str, name: str) -> bool:
    """The result's name must contain the distinctive words of the query, or vice versa."""
    q, n = _tokens(query), _tokens(name)
    if not q or not n:
        return False
    if q <= n or n <= q:
        return True
    q = _tokens(query.split(",")[0])  # the name itself, without town/state, which nearby places share
    # most of the result's distinctive words appear in the query ("Indian Wild Ass Sanctuary" for "Little Rann Wild Ass
    # Sanctuary, Gujarat"): a match. Unrelated nearby places share at most a word or two and fail this.
    shared = n & q
    return len(shared) >= 2 and len(shared) / len(n) >= 0.6


def _shape(p: dict) -> dict:
    out = {"place_id": p.get("id"), "name": (p.get("displayName") or {}).get("text"), "address": p.get("formattedAddress"),
           "lat": (p.get("location") or {}).get("latitude"), "lon": (p.get("location") or {}).get("longitude"),
           "status": p.get("businessStatus", "UNKNOWN"), "maps_url": p.get("googleMapsUri"), "types": (p.get("types") or [])[:4]}
    for k_in, k_out in (("rating", "rating"), ("userRatingCount", "review_count"), ("priceLevel", "price_level"), ("websiteUri", "website")):
        if k_in in p:
            out[k_out] = p[k_in]
    hours = (p.get("regularOpeningHours") or {}).get("weekdayDescriptions")
    if hours:
        out["hours"] = hours
    if "reviews" in p:
        revs = [{"rating": r.get("rating"), "days_ago": _days_since(r.get("publishTime")),
                 "text": ((r.get("originalText") or r.get("text") or {}).get("text") or "")[:280]} for r in p["reviews"]]
        out["reviews_sample"] = revs
        ages = [r["days_ago"] for r in revs if r["days_ago"] is not None]
        out["newest_review_days"] = min(ages) if ages else None
        out["reviews_note"] = "Google returns at most 5 reviews (its 'most relevant'); not a sample to judge by."
    if p.get("reviewSummary"):
        out["ai_review_summary"] = ((p["reviewSummary"].get("text") or {}).get("text"))
        out["ai_review_summary_note"] = "Gemini-written summary: a lead, not evidence."
    return out


def search(query: str, level: str = "basic", limit: int = 5, near: str | None = None, provider: str = "auto") -> dict:
    key = places_key() if provider in ("auto", "google") else None
    if provider == "google" and not key:
        raise GttError("no Google Places key", "set GTT_PLACES_API_KEY (references/tools-and-setup.md) or use --provider osm", "no_key")
    if not key:
        return _osm_search(query, limit)
    fields, sku = LEVELS[level]
    cache_key = f"{level}|{query}|{near}|{limit}"
    hit = cache_get("places", cache_key, 7 * 86400 if level != "reviews" else 86400)
    if hit and "raw" in hit:  # re-apply the current name matching to cached raw results
        named = [r for r in hit["raw"] if _matches(query, r.get("name") or "")]
        return {"ok": True, "provider": "google_places", "level": level, "query": query, "results": named, "cached": True,
                "name_mismatches_dropped": [{"name": r.get("name"), "address": r.get("address")} for r in hit["raw"] if r not in named][:3]}
    body = {"textQuery": query, "pageSize": max(1, min(limit, 20))}
    if near:
        lat, lon = (float(x) for x in near.split(","))
        body["locationBias"] = {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": 30000.0}}
    spend(sku)
    res = http_json(SEARCH_URL, "POST", body, {"X-Goog-Api-Key": key, "X-Goog-FieldMask": ",".join("places." + f for f in fields)})
    shaped = [_shape(p) for p in res.get("places", [])]
    named = [r for r in shaped if _matches(query, r.get("name") or "")]
    # Google's text search returns nearby places when nothing matches the name: those are not matches.
    out = {"ok": True, "provider": "google_places", "level": level, "query": query, "results": named,
           "name_mismatches_dropped": [{"name": r.get("name"), "address": r.get("address")} for r in shaped if r not in named][:3]}
    cache_put("places", cache_key, {**out, "raw": shaped})
    return out


GENERIC = re.compile(r"\b(?:resort|hotel|homestay|guest ?house|camp|club|spa|restaurant|cafe|archaeological|site|the|"
                     r"temple|fort|museum|lake|beach|national park|and)\b|&", re.I)


def _osm_search(query: str, limit: int) -> dict:
    res = []
    for q in dict.fromkeys([query, re.sub(r"\s+", " ", GENERIC.sub(" ", query)).strip()]):
        if not q:
            continue
        throttle("nominatim", 1.1)
        res = http_json(f"{NOMINATIM}?{qs({'q': q, 'format': 'jsonv2', 'limit': min(limit, 10), 'extratags': 1})}")
        if res:
            break
    results = [{"name": r.get("name") or r.get("display_name", "").split(",")[0], "address": r.get("display_name"),
                "lat": float(r["lat"]), "lon": float(r["lon"]), "status": "UNKNOWN", "osm_type": r.get("type"),
                "osm_url": f"https://www.openstreetmap.org/{r.get('osm_type')}/{r.get('osm_id')}"} for r in res]
    return {"ok": True, "provider": "openstreetmap", "query": query, "results": results,
            "note": "OpenStreetMap shows a place was mapped, not that it is open now. Confirm status on Google Maps or by phone."}


def verify(names: list[str], level: str = "basic", provider: str = "auto") -> dict:
    """Resolve each name; say whether it exists, is open, and whether the match is ambiguous."""
    rows = []
    for name in names:
        res = search(name, level=level, limit=5, provider=provider)
        hits = res["results"]
        if res["provider"] == "google_places" and not hits and res.get("name_mismatches_dropped"):
            rows.append({"query": name, "verdict": "not_found",
                         "google_instead_returned": [m["name"] for m in res["name_mismatches_dropped"]],
                         "action": "no place of that name: drop it or fix the name; never present it as real"})
            continue
        if not hits and res["provider"] == "openstreetmap":
            rows.append({"query": name, "verdict": "unconfirmed", "action": "OpenStreetMap is thin on businesses and sites: confirm "
                         "on Google Maps (host Maps tool, Places key, or browser) before using or dropping it"})
            continue
        if not hits:
            rows.append({"query": name, "verdict": "not_found", "action": "drop it or fix the name; never present it as real"})
            continue
        top = hits[0]
        status = top.get("status", "UNKNOWN")
        verdict = {"OPERATIONAL": "open", "CLOSED_PERMANENTLY": "closed_permanently",
                   "CLOSED_TEMPORARILY": "closed_temporarily"}.get(status, "exists_status_unknown")
        row = {"query": name, "verdict": verdict, "match": top.get("name"), "address": top.get("address"),
               "place_id": top.get("place_id"), "lat": top.get("lat"), "lon": top.get("lon")}
        if len(hits) > 1 and hits[1].get("name") and hits[1]["name"] != top.get("name"):
            row["also_matched"] = [h.get("name") for h in hits[1:]]
            row["warning"] = "several places match; confirm the right one (similar names are a common mix-up)"
        for k in ("rating", "review_count", "newest_review_days"):
            if k in top:
                row[k] = top[k]
        if top.get("newest_review_days") is not None and top["newest_review_days"] > 90:
            row["warning"] = "no review in the last 90 days: may be closed or dying; confirm by phone"
        rows.append(row)
    return {"ok": True, "provider": res["provider"] if names else None, "places": rows}


def register(sub) -> None:
    p = sub.add_parser("places", help="find places; --level basic|ratings|reviews (higher levels cost more)")
    p.add_argument("query")
    p.add_argument("--level", default="basic", choices=list(LEVELS))
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--near", help="lat,lon to bias results")
    p.add_argument("--provider", default="auto", choices=["auto", "google", "osm"])
    p.set_defaults(fn=lambda a: search(a.query, a.level, a.limit, a.near, a.provider))
    v = sub.add_parser("verify", help="check that named places exist and are open (catches invented or closed places)")
    v.add_argument("names", nargs="+")
    v.add_argument("--level", default="basic", choices=list(LEVELS))
    v.add_argument("--provider", default="auto", choices=["auto", "google", "osm"])
    v.set_defaults(fn=lambda a: verify(a.names, a.level, a.provider))
