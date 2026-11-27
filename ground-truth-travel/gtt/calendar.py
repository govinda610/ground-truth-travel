"""Dates that change a trip: public holidays (crowds, closures), long weekends, and a moon calendar over a window.

Holiday data comes from timeanddate.com's country pages (free, no key; national + state holidays where listed).
Festival and closure dates are not reliably in any free feed: the skill searches those per trip and records them with
a source.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import quote

from .util import GttError, cache_get, cache_put, http, parse_date

TAD = "https://www.timeanddate.com/holidays/{country}/{year}"
COUNTRIES = {"IN": "india", "US": "usa", "GB": "uk", "LK": "sri-lanka", "TH": "thailand", "VN": "vietnam", "NP": "nepal",
             "BH": "bhutan", "JP": "japan", "CN": "china", "SG": "singapore", "MY": "malaysia", "ID": "indonesia",
             "AE": "united-arab-emirates", "AU": "australia", "CA": "canada", "DE": "germany", "FR": "france", "IT": "italy",
             "ES": "spain", "PT": "portugal", "CH": "switzerland", "NL": "netherlands", "TR": "turkey", "EG": "egypt",
             "MA": "morocco", "KE": "kenya", "TZ": "tanzania", "ZA": "south-africa", "KH": "cambodia", "LA": "laos",
             "MM": "myanmar", "KR": "south-korea", "TW": "taiwan", "HK": "hong-kong", "MX": "mexico", "BR": "brazil",
             "PE": "peru", "AR": "argentina", "NZ": "new-zealand", "GR": "greece", "AT": "austria", "BE": "belgium",
             "DK": "denmark", "NO": "norway", "SE": "sweden", "FI": "finland", "IS": "iceland", "PL": "poland",
             "CZ": "czechia", "HU": "hungary", "HR": "croatia", "RS": "serbia", "RO": "romania", "BG": "bulgaria",
               "GE": "georgia", "AM": "armenia", "UZ": "uzbekistan", "KZ": "kazakhstan", "KG": "kyrgyzstan",
             "AZ": "azerbaijan", "QA": "qatar", "SA": "saudi-arabia", "OM": "oman", "JO": "jordan", "IL": "israel"}
CROWD_LEVEL = {"Gazetted Holiday": "high", "National holiday": "high", "Public holiday": "high", "Federal holiday": "high",
               "Restricted Holiday": "medium", "Observance": "low", "Season": "none", "Half-day holiday": "medium",
               "Common local holiday": "medium", "Local holiday": "medium", "Bank holiday": "medium", "Official holiday": "high"}


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self._row, self._cell, self._in_th, self._in_a = [], None, None, False, False
        self.date_ms = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "tr" and a.get("data-date"):
            self._row, self.date_ms = [], int(a["data-date"])
        elif self._row is not None and tag == "th":
            self._cell, self._in_th = "", True
        elif self._row is not None and tag == "td":
            self._cell = ""
        elif self._row is not None and tag == "a" and self._cell is not None:
            self._in_a = True

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self._row is not None and self._cell is not None:
            self._row.append(self._cell.strip())
            self._cell, self._in_th, self._in_a = None, False, False
        elif tag == "tr" and self._row is not None:
            if len(self._row) >= 3:
                self.rows.append((self.date_ms, self._row))
            self._row = None

    def handle_data(self, data):
        if self._cell is not None and (not self._in_th or True):
            self._cell += data


def holidays(country: str, year: int, refresh: bool = False) -> dict:
    """Public holidays with crowd level. Dates come from the page's own timestamps, so the page language doesn't matter."""
    code = country.upper()
    if code not in COUNTRIES:
        raise GttError(f"no holiday source for {code}", "holidays are only loaded for: " + ", ".join(sorted(COUNTRIES)), "unsupported")
    key = f"{code}-{year}"
    hit = None if refresh else cache_get("holidays", key, 30 * 86400)
    if hit:
        return {**hit, "cached": True}
    status, raw, _ = http(TAD.format(country=COUNTRIES[code], year=year), headers={"Accept-Language": "en-US,en;q=0.9"})
    if status == 404:
        raise GttError(f"no holiday page for {code} {year} (published late in the prior year)", code="no_data")
    if status >= 400:
        raise GttError(f"HTTP {status} from timeanddate.com", "fall back to a web search for '<country> public holidays <year>'", f"http_{status}")
    p = _Rows()
    p.feed(raw.decode("utf-8", "replace"))
    out = []
    for ms, cells in p.rows:
        # timestamp is local midnight in the site's own zone shift; derive the date from it robustly
        day = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date()
        name = re.sub(r"\s+", " ", cells[2] if len(cells) > 2 else "")
        kind = re.sub(r"\s+", " ", cells[3]) if len(cells) > 3 else ""
        if not name or not kind:
            continue
        out.append({"date": day.isoformat(), "name": name, "type": kind, "crowd": CROWD_LEVEL.get(kind, "medium")})
    dedup = sorted({(h["date"], h["name"]): h for h in out}.values(), key=lambda h: h["date"])
    res = {"ok": True, "country": code, "year": year, "source": TAD.format(country=COUNTRIES[code], year=year),
           "holidays": dedup, "note": "Gazetted/national holidays draw the biggest crowds; restricted holidays vary by state."}
    cache_put("holidays", key, res)
    return res


def calendar(country: str, start: str, end: str, weekly_closed: str | None = None) -> dict:
    """What the dates imply: holidays inside the window, long weekends (holiday next to a weekend), and moon phases."""
    s, e = parse_date(start), parse_date(end)
    if e < s:
        raise GttError("end date is before start date", code="bad_input")
    days, warns = [], []
    years = sorted({s.year, e.year})
    hol: dict[str, list] = {}
    for y in years:
        try:
            for h in holidays(country, y)["holidays"]:
                hol.setdefault(h["date"], []).append(h)
        except GttError as err:
            warns.append(f"{y}: {err.message}")
    closed = {w.strip().lower() for w in (weekly_closed or "").split(",") if w.strip()}
    busy = []
    d = s
    while d <= e:
        iso = d.isoformat()
        hs = hol.get(iso, [])
        row = {"date": iso, "weekday": d.strftime("%a"), "holidays": [f"{h['name']} ({h['type']})" for h in hs],
               "crowd": max((h["crowd"] for h in hs), key=lambda c: ["none", "low", "medium", "high"].index(c), default="none")}
        if closed and d.strftime("%A").lower() in closed:
            row["weekly_closure"] = f"{d.strftime('%A')}: places that close on this day are shut"
        days.append(row)
        if row["crowd"] in ("high", "medium"):
            busy.append(d)
        d += dt.timedelta(days=1)
    long_weekends = set()
    for h in busy:
        wd = h.weekday()  # Mon=0
        if wd == 0 or wd == 4:
            long_weekends.add((h - dt.timedelta(days=wd == 0), h + dt.timedelta(days=wd == 4)))
        elif wd == 1 and h - dt.timedelta(days=1) in busy or wd == 3 and h + dt.timedelta(days=1) in busy:
            long_weekends.add((h - dt.timedelta(days=1), h + dt.timedelta(days=1)))
    lw = sorted({(a.isoformat(), b.isoformat()) for a, b in long_weekends})
    return {"ok": True, "country": country.upper(), "window": [start, end], "days": days,
            "busy_stretches": [{"from": a, "to": b, "why": "holiday next to a weekend"} for a, b in lw],
            "warnings": warns,
            "not_covered": "Festival dates, safari/monsoon closures, permit seasons and local bandhs are not in this feed: search them for the exact dates and record the source."}


def moon(lat: float, lon: float, start: str, end: str, tz: str) -> dict:
    """Best and worst nights for stars or moonlight inside the window."""
    from . import sky
    s, e = parse_date(start), parse_date(end)
    rows, d = [], s
    while d <= e:
        info = sky.day(lat, lon, d.isoformat(), tz)
        rows.append({"date": d.isoformat(), "phase": info["moon_phase"], "lit_pct": info["moon_illumination_pct"],
                     "moonrise": info["moonrise"], "moonset": info["moonset"], "sunset": info["sunset"]})
        d += dt.timedelta(days=1)
    dark = [r["date"] for r in rows if r["lit_pct"] <= 15]
    moonlit = [r["date"] for r in rows if r["lit_pct"] >= 85]
    return {"ok": True, "window": [start, end], "best_for_stars": dark, "best_for_moonlight": moonlit, "nights": rows}


def register(sub) -> None:
    p = sub.add_parser("holidays", help="public holidays for a country and year (crowd level per day)")
    p.add_argument("--country", required=True, help="ISO code, e.g. IN")
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--refresh", action="store_true")
    p.set_defaults(fn=lambda a: holidays(a.country, a.year, a.refresh))
    c = sub.add_parser("dates", help="holidays, long weekends and weekly closures across the trip dates")
    c.add_argument("--country", required=True)
    c.add_argument("--start", required=True)
    c.add_argument("--end", required=True)
    c.add_argument("--closed", help="weekday(s) key places close, e.g. Monday (from the place's hours)")
    c.set_defaults(fn=lambda a: calendar(a.country, a.start, a.end, a.closed))
    se = sub.add_parser("season", help="known closures/seasons for a place on a date (safaris, passes, festivals, weekly closures)")
    se.add_argument("place")
    se.add_argument("--date", required=True)
    se.set_defaults(fn=lambda a: seasons_cmd(a.place, a.date))
    m = sub.add_parser("moon", help="nights best for stars vs moonlight in a date window")
    m.add_argument("--lat", type=float, required=True)
    m.add_argument("--lon", type=float, required=True)
    m.add_argument("--start", required=True)
    m.add_argument("--end", required=True)
    m.add_argument("--tz", required=True)
    m.set_defaults(fn=lambda a: moon(a.lat, a.lon, a.start, a.end, a.tz))


SEASONS = Path(__file__).resolve().parent.parent / "catalog" / "seasons.json"


def season_issues(name: str, date: str) -> list[dict]:
    """Closures and seasons that affect a named place on a date (from catalog/seasons.json)."""
    try:
        data = json.loads(SEASONS.read_text())
    except (OSError, ValueError):
        return []
    d = parse_date(date)
    text, out = name.lower(), []
    md = d.strftime("%m-%d")
    for s in data["seasons"]:
        if not any(m in text for m in s["match"]):
            continue
        for c in s.get("closed", []):
            lo, hi = c["from"], c["to"]
            inside = lo <= md <= hi if lo <= hi else (md >= lo or md <= hi)  # windows that wrap the new year
            if inside:
                out.append({"id": s["id"], "kind": "closed", "what": c["what"], "window": f"{lo} to {hi}", "note": s.get("note"),
                            "sources": s["sources"]})
        for o in s.get("open", []):
            if not (o["from"] <= d.isoformat() <= o["to"]):
                out.append({"id": s["id"], "kind": "outside_season", "what": o["what"], "window": f"{o['from']} to {o['to']}",
                            "note": s.get("note"), "sources": s["sources"]})
        day = d.strftime("%A").lower()
        if day in (s.get("weekly") or {}):
            out.append({"id": s["id"], "kind": "weekly", "what": s["weekly"][day], "window": day.title(), "note": s.get("note"),
                        "sources": s["sources"]})
    return out


def seasons_cmd(place: str, date: str) -> dict:
    hits = season_issues(place, date)
    return {"ok": True, "place": place, "date": date, "issues": hits,
            "note": "No entry doesn't mean open: search '<place> closed <month>' and check the official site."}
