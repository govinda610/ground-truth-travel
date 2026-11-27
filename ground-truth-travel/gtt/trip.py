"""During the trip: what should be happening now, the day sheet for a driver or hotel, Plan B, and the booking ledger."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from .util import GttError, load_json_file, now_utc, parse_date

FALLBACK_PROMPTS = ["rain", "closure", "late train or flight", "illness or fatigue", "vehicle trouble"]


def _local(trip: dict) -> dt.datetime:
    tz = trip.get("tz") or "Asia/Kolkata"
    try:
        return now_utc().astimezone(ZoneInfo(tz))
    except Exception as e:
        raise GttError(f"unknown time zone {tz!r}", "set tz in trip.json (IANA name)", "bad_input") from e


def now(trip_path: str, at: str | None = None) -> dict:
    """What's next today and this evening from trip.json. `at` = HH:MM (defaults to the current time)."""
    trip = load_json_file(trip_path)
    t = _local(trip)
    if at:
        h, m = (int(x) for x in at.split(":"))
        t = t.replace(hour=h, minute=m, second=0, microsecond=0)
    today = [d for d in trip.get("days", []) if d.get("date") == t.date().isoformat()]
    if not today:
        return {"ok": True, "now": t.strftime("%H:%M"), "date": t.date().isoformat(), "today": [],
                "message": "no plan for today in trip.json", "next_days": [d["date"] for d in trip.get("days", []) if d.get("date", "") > t.date().isoformat()][:3]}
    day = today[0]
    cur, mins = None, t.hour * 60 + t.minute
    rows = []
    for n, it in enumerate(day.get("items", []), 1):
        start = it.get("start") or it.get("depart")
        sh, sm = (int(x) for x in str(start).split(":")) if start else (None, None)
        s = sh * 60 + sm if sh is not None else None
        e = s + int(float(it.get("hours") or 1) * 60) if s is not None else None
        state = "done" if e is not None and mins >= e else "now" if s is not None and s <= mins < e else "upcoming"
        rows.append({"n": n, "type": it.get("type"), "what": it.get("name") or it.get("to") or it.get("place") or it.get("slot"),
                     "when": start, "hours": it.get("hours"), "state": state, "provider": it.get("provider"), "note": it.get("note")})
        if state == "now":
            cur = rows[-1]
    nxt = next((r for r in rows if r["state"] == "upcoming"), None)
    return {"ok": True, "now": t.strftime("%H:%M"), "date": t.date().isoformat(), "tz": trip.get("tz"),
            "happening_now": cur, "up_next": nxt, "rest_of_day": [r for r in rows if r["state"] == "upcoming"],
            "plan_b": day.get("plan_b"), "emergency": trip.get("emergency"),
            "rule": "If running late by more than an hour, drop the lowest-value remaining item, not the meal or the rest."}


def day_sheet(trip_path: str, date: str | None = None) -> dict:
    """One day, printable for a driver or hotel: pins, times, providers, phone numbers."""
    trip = load_json_file(trip_path)
    date = date or min(d["date"] for d in trip.get("days", []))
    day = next((d for d in trip.get("days", []) if d.get("date") == date), None)
    if not day:
        raise GttError(f"no day {date} in trip.json", code="bad_input")
    rows = []
    for n, it in enumerate(day.get("items", []), 1):
        rows.append({"time": it.get("start") or it.get("depart"), "type": it.get("type"), "what": it.get("name") or it.get("to") or it.get("place"),
                     "hours": it.get("hours"), "provider": it.get("provider"), "phone": it.get("phone"), "from": it.get("from"),
                     "pin": f"https://www.google.com/maps?q={it['lat']},{it['lon']}" if it.get("lat") and it.get("lon") else it.get("maps_url"),
                     "tickets": it.get("tickets") or it.get("booking_ref"), "notes": it.get("note")})
    stays = [s for s in trip.get("stays", []) if s.get("check_in") <= date <= _add(s.get("check_in", date), int(s.get("nights", 1)) - 1)]
    lines = [f"{trip.get('name', 'Trip')} - {date} ({dt.date.fromisoformat(date).strftime('%a')})"]
    for r in rows:
        pin = f" | pin: {r['pin']}" if r["pin"] else ""
        tel = f" | ph: {r['phone']}" if r["phone"] else ""
        lines.append(f"{r['time'] or '   '}  {r['what']}{(' via ' + r['provider']) if r['provider'] else ''}{tel}{pin}")
    for s in stays:
        lines.append(f"Stay: {s.get('name')} | check-in {s.get('check_in_time', '14:00 (typical)')} | ph: {s.get('phone', '-')}")
    if day.get("plan_b"):
        lines.append("Plan B: " + str(day["plan_b"]))
    return {"ok": True, "date": date, "items": rows, "stays": stays,
            "sheet": "\n".join(lines), "emergency": trip.get("emergency"),
            "unlisted": [f"#{r['time']} {r['what']}" for r in rows if not r["pin"]][:5] or None}


def ledger(trip_path: str) -> dict:
    """Every booking with its deadlines: cancellation, permits, check-in vs arrival, ID needed."""
    trip = load_json_file(trip_path)
    today = now_utc().date()
    rows = []
    for s in trip.get("stays", []):
        rows.append({"kind": "stay", "name": s.get("name"), "ref": s.get("booking_ref") or s.get("id"), "for": s.get("check_in"),
                     "cancel_by": s.get("cancel_by"), "refundable": s.get("refundable"),
                     "days_to_cancel": (parse_date(s["cancel_by"]) - today).days if s.get("cancel_by") else None,
                     "paid": s.get("paid"), "price": (s.get("price_per_night") or 0) * int(s.get("nights", 1))})
    for day in trip.get("days", []):
        for n, it in enumerate(day.get("items", []), 1):
            if it.get("booking_ref") or it.get("needs_booking") or it.get("tickets"):
                rows.append({"kind": it.get("type"), "name": it.get("name") or it.get("to"), "ref": it.get("booking_ref") or it.get("tickets"),
                             "for": day["date"], "cancel_by": it.get("cancel_by"), "refundable": it.get("refundable"),
                             "days_to_cancel": (parse_date(it["cancel_by"]) - today).days if it.get("cancel_by") else None,
                             "paid": it.get("paid"), "price": it.get("cost"), "id_needed": it.get("id_needed")})
    unbooked = [{"what": r["name"], "for": r["for"]} for r in rows if not r.get("ref")]
    urgent = sorted([r for r in rows if r["days_to_cancel"] is not None and 0 <= r["days_to_cancel"] <= 3], key=lambda r: r["days_to_cancel"])
    return {"ok": True, "bookings": rows, "cancel_soon": urgent, "not_booked_yet": unbooked,
            "next": "book the unbooked items in deadline order; set booking_ref and cancel_by in trip.json"}


def _add(date_str: str, n: int) -> str:
    return (parse_date(date_str) + dt.timedelta(days=n)).isoformat()


def register(sub) -> None:
    p = sub.add_parser("trip", help="during the trip: what's happening now / the day sheet / the booking ledger")
    ps = p.add_subparsers(dest="action", required=True)
    n = ps.add_parser("now", help="happening now, up next, rest of day, Plan B")
    n.add_argument("trip")
    n.add_argument("--at", help="HH:MM local (default: now)")
    n.set_defaults(fn=lambda a: now(a.trip, a.at))
    d = ps.add_parser("day", help="printable day sheet for a driver or hotel")
    d.add_argument("trip")
    d.add_argument("--date")
    d.set_defaults(fn=lambda a: day_sheet(a.trip, a.date))
    l = ps.add_parser("ledger", help="bookings with cancellation deadlines and what's still unbooked")
    l.add_argument("trip")
    l.set_defaults(fn=lambda a: ledger(a.trip))
