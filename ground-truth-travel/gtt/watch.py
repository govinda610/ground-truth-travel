"""Price watch: record a flight or hotel price now, re-check later, and report drops (for refundable bookings).

Run `gtt watch check` by hand, or schedule it (cron/launchd, see references/tools-and-setup.md). Watches live in
~/.config/ground-truth-travel/watch.json; they hold routes, dates and prices only.
"""
from __future__ import annotations

import json
import re

from .util import CONFIG_DIR, GttError, iso_now

FILE = CONFIG_DIR / "watch.json"


def _load() -> dict:
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {"watches": []}


def _save(d: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False))


def _num(v) -> float | None:
    if v is None:
        return None
    m = re.sub(r"[^\d.]", "", str(v).split("+")[0])
    try:
        return float(m) if m else None
    except ValueError:
        return None


def _price_now(w: dict) -> tuple[float | None, str]:
    if w["kind"] == "flight":
        from .media import flights
        res = flights(w["origin"], w["dest"], w["date"], w.get("ret"), w.get("adults", 1), stops=w.get("stops", "ANY"), limit=10)
        prices = [r["price"] for r in res["results"] if r.get("price")]
        if w.get("flight"):
            prices = [r["price"] for r in res["results"] if r.get("price") and any(w["flight"].upper() in f for f in r["flights"])]
        return (min(prices) if prices else None), "Google Flights via fli"
    from .hotels import hotels
    res = hotels(w["place"], w["checkin"], w.get("nights", 1), w.get("adults", 2), [w["site"]], limit=40)
    want = w["name"].lower()
    for r in res["results"]:
        for h in r["hotels"]:
            if want in (h.get("name") or "").lower():
                return _num(h.get("price")), f"{w['site']} ({h.get('name')})"
    return None, f"{w['site']}: hotel not found in the first results"


def add(kind: str, **kw) -> dict:
    d = _load()
    w = {"id": f"w{len(d['watches']) + 1}", "kind": kind, "added": iso_now(), "history": [], **{k: v for k, v in kw.items() if v is not None}}
    price, src = _price_now(w)
    w["history"].append({"at": iso_now(), "price": price, "source": src})
    w["baseline"] = w.get("paid") or price
    d["watches"].append(w)
    _save(d)
    return {"ok": True, "watch": {k: v for k, v in w.items() if k != "history"}, "price_now": price, "source": src}


def check() -> dict:
    d = _load()
    report = []
    for w in d["watches"]:
        try:
            price, src = _price_now(w)
        except GttError as e:
            report.append({"id": w["id"], "error": e.message})
            continue
        w["history"].append({"at": iso_now(), "price": price, "source": src})
        w["history"] = w["history"][-30:]
        base = w.get("baseline")
        row = {"id": w["id"], "what": _label(w), "price_now": price, "baseline": base, "source": src}
        if price and base and price < base:
            drop = base - price
            row["drop"] = round(drop)
            row["action"] = (f"price fell by {drop:,.0f}: if the booking is refundable, rebook at the lower price and cancel the old "
                             "one (check the cancellation fee first)")
        if price and w.get("below") and price <= float(w["below"]):
            row["target_hit"] = True
        report.append(row)
    _save(d)
    return {"ok": True, "checked": len(report), "watches": report, "drops": [r for r in report if r.get("drop")]}


def _label(w: dict) -> str:
    if w["kind"] == "flight":
        return f"flight {w['origin']}-{w['dest']} {w['date']}" + (f" ({w['flight']})" if w.get("flight") else "")
    return f"{w['name']} on {w['site']}, {w['checkin']} x{w.get('nights', 1)}"


def listing() -> dict:
    d = _load()
    return {"ok": True, "watches": [{"id": w["id"], "what": _label(w), "baseline": w.get("baseline"),
                                     "last": (w["history"] or [{}])[-1]} for w in d["watches"]]}


def remove(id_: str) -> dict:
    d = _load()
    before = len(d["watches"])
    d["watches"] = [w for w in d["watches"] if w["id"] != id_]
    _save(d)
    return {"ok": True, "removed": before - len(d["watches"])}


def register(sub) -> None:
    p = sub.add_parser("watch", help="watch a flight or hotel price after booking; report drops")
    ps = p.add_subparsers(dest="action", required=True)
    f = ps.add_parser("flight")
    f.add_argument("origin"); f.add_argument("dest"); f.add_argument("date")
    f.add_argument("--return", dest="ret"); f.add_argument("--adults", type=int, default=1)
    f.add_argument("--flight", help="e.g. 6E5282, to watch one flight"); f.add_argument("--paid", type=float)
    f.add_argument("--below", type=float, help="alert when at or below this")
    f.set_defaults(fn=lambda a: add("flight", origin=a.origin, dest=a.dest, date=a.date, ret=a.ret, adults=a.adults,
                                    flight=a.flight, paid=a.paid, below=a.below))
    h = ps.add_parser("hotel")
    h.add_argument("place"); h.add_argument("--name", required=True, help="part of the hotel's name as the site shows it")
    h.add_argument("--checkin", required=True); h.add_argument("--nights", type=int, default=1)
    h.add_argument("--adults", type=int, default=2); h.add_argument("--site", default="booking", choices=["agoda", "booking"])
    h.add_argument("--paid", type=float); h.add_argument("--below", type=float)
    h.set_defaults(fn=lambda a: add("hotel", place=a.place, name=a.name, checkin=a.checkin, nights=a.nights, adults=a.adults,
                                    site=a.site, paid=a.paid, below=a.below))
    c = ps.add_parser("check", help="re-check every watch now")
    c.set_defaults(fn=lambda a: check())
    l = ps.add_parser("list")
    l.set_defaults(fn=lambda a: listing())
    r = ps.add_parser("remove")
    r.add_argument("id")
    r.set_defaults(fn=lambda a: remove(a.id))
