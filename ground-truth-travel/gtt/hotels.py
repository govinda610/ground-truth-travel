"""Hotel prices from booking sites that have no API, through gtt's own headless browser.

Sites: agoda (dated; city id from Agoda's own suggest endpoint), booking (dated), goibibo (MakeMyTrip group inventory;
'from' prices by city, since MakeMyTrip itself blocks automated browsers). Returns only the lines with prices,
ratings and names, plus the URL to confirm on. Prices are what the page showed at fetch time: confirm at checkout.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse

from .util import GttError, http, iso_now, parse_date

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
PRICE = re.compile(r"(?:₹|rs\.?|inr)\s?[\d,]{3,}", re.I)
RATING = re.compile(r"\b(?:[5-9]\.\d|10(?:\.0)?)\b|\b[1-5]\.\d/5\b|\breviews?\b", re.I)


def _agoda_url(place: str, checkin: str, nights: int, adults: int) -> str:
    q = urllib.parse.quote(place)
    status, raw, _ = http(f"https://www.agoda.com/api/cronos/search/GetUnifiedSuggestResult/3/1/1/0/en-us/?searchText={q}&origin=IN",
                          headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        hit = json.loads(raw)["SuggestionList"][0]
    except (ValueError, KeyError, IndexError) as e:
        raise GttError(f"Agoda doesn't know {place!r}", "try the town name, e.g. 'Bhuj'", "not_found") from e
    co = (parse_date(checkin) + dt.timedelta(days=nights)).isoformat()
    return (f"https://www.agoda.com{hit['Url']}&checkIn={checkin}&checkOut={co}&los={nights}&rooms=1"
            f"&adults={adults}&children=0&currency=INR")


def _booking_url(place: str, checkin: str, nights: int, adults: int) -> str:
    co = (parse_date(checkin) + dt.timedelta(days=nights)).isoformat()
    return ("https://www.booking.com/searchresults.html?" + urllib.parse.urlencode(
        {"ss": place, "checkin": checkin, "checkout": co, "group_adults": adults, "no_rooms": 1, "group_children": 0,
         "selected_currency": "INR", "order": "review_score_and_price"}))


def _goibibo_url(place: str, *_):
    slug = re.sub(r"[^a-z0-9]+", "-", place.lower().split(",")[0]).strip("-")
    return f"https://www.goibibo.com/hotels/hotels-in-{slug}-ct/"


SITES = {"agoda": _agoda_url, "booking": _booking_url, "goibibo": _goibibo_url}

# Per-site card readers (run in the page). Each returns [{name, price, rating, reviews, link, text}].
_T = "(e,s)=>{const x=e.querySelector(s);return x?x.innerText.replace(/\\s+/g,' ').trim():null}"
EXTRACT = {
    "booking": "(()=>{const t=" + _T + ";return [...document.querySelectorAll('[data-testid=\"property-card\"]')].map(c=>({"
               "name:t(c,'[data-testid=\"title\"]'),price:t(c,'[data-testid=\"price-and-discounted-price\"]'),"
               "taxes:t(c,'[data-testid=\"taxes-and-charges\"]'),rating:t(c,'[data-testid=\"review-score\"]'),"
               "link:(c.querySelector('a[data-testid=\"title-link\"]')||{}).href||null}))})()",
    "agoda": "(()=>{const t=" + _T + ";return [...document.querySelectorAll('[data-selenium=\"hotel-item\"]')].map(c=>({"
             "name:t(c,'[data-selenium=\"hotel-name\"]'),price:t(c,'[data-selenium=\"display-price\"]'),"
             "rating:t(c,'[data-element-name=\"property-card-review\"]'),link:(c.querySelector('a')||{}).href||null,"
             "text:c.innerText.replace(/\\s+/g,' ').slice(0,240)}))})()",
    "goibibo": "(()=>[...new Set([...document.querySelectorAll('a[href*=\"-hotel-in-\"]')])].map(a=>{let c=a;"
               "for(let i=0;i<6&&c.parentElement&&c.innerText.length<200;i++)c=c.parentElement;"
               "return {link:a.href.split('?')[0],text:c.innerText.replace(/\\n+/g,' | ').slice(0,300)}}))()",
}


def _parse_goibibo(row: dict) -> dict:
    parts = [p.strip() for p in row["text"].split("|")]
    out = {"link": row["link"], "text": row["text"]}
    for i, p in enumerate(parts):
        if p.endswith("Ratings"):
            out["reviews"] = p.split()[0]
            if i + 1 < len(parts):
                out["rating"] = parts[i + 1] + "/5"
            if i + 3 < len(parts):
                out["name"] = parts[i + 3]
            break
    # the city page lists "from" prices only for some cards; "Rs X off" is a bank offer, not a price
    m = [x for x in re.finditer(PRICE, row["text"]) if not row["text"][x.end():x.end() + 5].strip().lower().startswith("off")]
    out["price"] = m[0].group(0) if m else None
    offer = re.search(r"(?:₹|rs\.?)\s?[\d,]+ off[^|]*", row["text"], re.I)
    if offer:
        out["offer"] = offer.group(0).strip()
    return out


def _num(text) -> float | None:
    m = re.search(r"[\d,]{3,}", str(text or ""))
    return float(m.group(0).replace(",", "")) if m else None


def _per_night(h: dict, site: str, nights: int) -> dict:
    """Make the price unambiguous: Booking.com shows the whole stay, Agoda shows per night, Goibibo a 'from' price."""
    shown = _num(h.get("price"))
    if shown is None:
        return h
    if site == "booking":
        h["price_total_inr"], h["price_per_night_inr"] = round(shown), round(shown / max(1, nights))
        h["price_basis"] = f"site shows the total for {nights} night(s); per night = total / nights; taxes listed separately"
    elif site == "agoda":
        h["price_per_night_inr"], h["price_total_inr"] = round(shown), round(shown * nights)
        h["price_basis"] = "site shows per night, before taxes"
    else:
        h["price_from_per_night_inr"] = round(shown)
        h["price_basis"] = "lowest 'from' price per night for the city, not for your dates"
    return h


def _clean(rows: list[dict], site: str) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        r = _parse_goibibo(r) if site == "goibibo" else r
        key = r.get("name") or r.get("link")
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({k: v for k, v in r.items() if v and k != "text" or (k == "text" and not r.get("name"))})
    return out


def _cards(text: str, max_lines: int) -> list[str]:
    """Keep each price line with the few lines above it (name, rating), deduplicated, in page order."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    keep = []
    for i, l in enumerate(lines):
        if PRICE.search(l):
            keep.extend(range(max(0, i - 6), i + 1))
    seen, out = set(), []
    for j in sorted(set(keep)):
        l = lines[j]
        if l not in seen and len(l) < 160:
            seen.add(l)
            out.append(l)
    return out[:max_lines]


def hotels(place: str, checkin: str, nights: int = 1, adults: int = 2, sites: list[str] | None = None,
           max_lines: int = 60, limit: int = 12) -> dict:
    from .browser import browser_page
    parse_date(checkin)
    results, errors = [], []
    for site in sites or ["agoda", "booking", "goibibo"]:
        if site not in SITES:
            errors.append(f"{site}: unknown (use {', '.join(SITES)})")
            continue
        try:
            url = SITES[site](place, checkin, nights, adults)
            page = browser_page(url, wait=10, max_chars=200_000, scroll=5, js=EXTRACT[site])
        except GttError as e:
            errors.append(f"{site}: {e.message}")
            continue
        cards = [_per_night(h, site, nights) for h in _clean(page.get("js_result") or [], site)[:limit]]
        lines = [] if cards else _cards(page["text"], max_lines)  # layout changed: fall back to price lines
        results.append({"site": site, "url": url, "fetched": iso_now(), "blocked": page.get("blocked") and not (cards or lines),
                        "dated": site != "goibibo", "hotels": cards, "lines": lines,
                        "note": None if cards else "cards not found (sold out, bot check, or the layout changed): price lines "
                                                   "below are a fallback; confirm on the site"})
    return {"ok": bool(results), "place": place, "checkin": checkin, "nights": nights, "adults": adults,
            "results": results, "errors": errors,
            "read_rule": "Prices are as shown at fetch time, often before tax and before coupons expire. Confirm at checkout "
                         "and run `gtt cost`. Ratings here are each site's own (Agoda/Booking: verified stays)."}


def register(sub) -> None:
    p = sub.add_parser("hotels", help="hotel prices from Agoda, Booking.com, Goibibo via gtt's headless browser")
    p.add_argument("place")
    p.add_argument("--checkin", required=True, help="YYYY-MM-DD")
    p.add_argument("--nights", type=int, default=1)
    p.add_argument("--adults", type=int, default=2)
    p.add_argument("--site", action="append", dest="sites", choices=list(SITES))
    p.add_argument("--max-lines", type=int, default=60)
    p.add_argument("--limit", type=int, default=12, help="hotels per site")
    p.set_defaults(fn=lambda a: hotels(a.place, a.checkin, a.nights, a.adults, a.sites, a.max_lines, a.limit))
