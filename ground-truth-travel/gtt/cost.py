"""Landed cost of a trip: taxes, fees and card forex added to quoted prices, with every assumption shown."""
from __future__ import annotations

import datetime as dt

from .util import GttError, load_json_file, parse_date

# Room tax rules by country. Each rule: (max tariff per night or None, rate). Sources and the date checked are
# returned with the result so a stale rule is visible. Add countries as trips need them.
STAY_TAX = {
    "IN": {
        "rules": [(7500, 0.05), (None, 0.18)],
        "near_line": (7000, 8000),
        "notes": ["India hotel GST since 22 Sep 2025: 5% up to Rs 7,500 per room-night, 18% above (tested per night).",
                  "Sources disagree on whether rooms up to Rs 1,000 are still exempt; 5% is assumed."],
        "sources": ["https://taxgarden.in/blog/gst-on-hotel-room-rent-below-1000-7500-threshold-india-2026",
                    "https://www.bajajfinserv.in/all-about-gst-on-hotel-rooms"],
        "checked": "2026-11-27",
    },
}
DEFAULT_FOREX_MARKUP = 0.03  # typical card markup on foreign-currency spend; set card_forex_markup per traveller (0 for zero-markup cards)


def stay_tax_rate(country: str, per_night: float) -> tuple[float, list[str]]:
    rule = STAY_TAX.get((country or "").upper())
    if not rule:
        return 0.0, [f"no tax rule for {country or 'unknown country'}: price treated as tax-inclusive; confirm at checkout"]
    rate = next(r for limit, r in rule["rules"] if limit is None or per_night <= limit)
    flags = []
    lo, hi = rule["near_line"]
    if lo <= per_night <= hi:
        flags.append(f"tariff {per_night:,.0f}/night is near the GST line (7,500): a small discount or a different room "
                     f"can change the rate between 5% and 18%")
    return rate, flags


def stay_cost(stay: dict, trip: dict) -> dict:
    nights = int(stay.get("nights", 1))
    per_night = float(stay.get("price_per_night", 0))
    flags = []
    if stay.get("tax_included"):
        tax = 0.0
    else:
        rate, flags = stay_tax_rate(stay.get("country") or trip.get("country", ""), per_night)
        tax = per_night * rate * nights
    fees = float(stay.get("fees", 0)) * (nights if stay.get("fees_per_night") else 1)
    base = per_night * nights
    return {"id": stay.get("id"), "name": stay.get("name"), "nights": nights, "base": round(base),
            "tax": round(tax), "fees": round(fees), "total": round(base + tax + fees), "flags": flags}


def item_cost(item: dict) -> float:
    cost = float(item.get("cost", 0) or 0)
    qty = float(item.get("qty", 1) or 1)
    return cost * qty + float(item.get("fees", 0) or 0)


def trip_cost(trip: dict) -> dict:
    currency = trip.get("currency", "INR")
    home = trip.get("home_currency", currency)
    stays = [stay_cost(s, trip) for s in trip.get("stays", [])]
    cats = {"stays": sum(s["total"] for s in stays), "transfers": 0.0, "experiences": 0.0, "meals": 0.0, "other": 0.0}
    names = {"transfer": "transfers", "experience": "experiences", "meal": "meals"}
    unpriced = []
    for day in trip.get("days", []):
        for i, item in enumerate(day.get("items", [])):
            kind = names.get(item.get("type"), "other")
            if item.get("cost") is None and item.get("type") in ("transfer", "experience"):
                unpriced.append(f"{day.get('date')} #{i + 1} {item.get('name') or item.get('to') or item.get('type')}")
            cats[kind] += item_cost(item)
    daily_meals = trip.get("meal_budget_per_day")
    if daily_meals:
        meal_days = len(trip.get("days", []))
        cats["meals"] = max(cats["meals"], float(daily_meals) * meal_days)
    subtotal = sum(cats.values())
    forex = 0.0
    notes = []
    if currency != home:
        markup = float(trip.get("card_forex_markup", DEFAULT_FOREX_MARKUP))
        forex = subtotal * markup
        notes.append(f"card forex markup {markup:.1%} on {currency} spend (set card_forex_markup: 0 for a zero-markup card)")
    total = subtotal + forex
    budget = (trip.get("budget") or {}).get("total")
    out = {"ok": True, "currency": currency, "by_category": {k: round(v) for k, v in cats.items()},
           "forex_markup": round(forex), "total": round(total), "stays": stays,
           "unpriced_items": unpriced, "notes": notes + _tax_notes(trip)}
    if budget:
        out["budget"] = budget
        out["over_budget_by"] = round(total - budget) if total > budget else 0
    if currency != home:
        try:
            from .fx import rates
            r = rates(currency)
            rate = r["rates"][home.upper()]
            out["home_currency"] = home
            out["total_in_home_currency"] = round(total * rate)
            out["fx"] = {"rate": rate, "updated": r["updated"], "source": r["source"]}
            if budget and trip.get("budget", {}).get("currency", home) == home:
                budget_local = budget / rate
                out["over_budget_by"] = round(total - budget_local) if total > budget_local else 0
                out["budget"] = round(budget_local)
                out["notes"].append(f"budget {budget:,} {home} = {round(budget_local):,} {currency} at today's rate")
        except (GttError, KeyError) as e:
            out["notes"].append(f"no live rate for {currency}->{home}: convert by hand ({e})")
    return out


def _tax_notes(trip: dict) -> list[str]:
    countries = {(s.get("country") or trip.get("country") or "").upper() for s in trip.get("stays", [])}
    notes = []
    for c in sorted(countries):
        rule = STAY_TAX.get(c)
        if rule:
            notes += rule["notes"] + [f"tax rule checked {rule['checked']}: {', '.join(rule['sources'])}"]
    return notes


def nights_of(trip: dict) -> list[tuple[str, dict]]:
    """[(date, stay)] for every night booked."""
    out = []
    for s in trip.get("stays", []):
        start = parse_date(s.get("check_in", "1970-01-01"))
        for n in range(int(s.get("nights", 1))):
            out.append(((start + dt.timedelta(days=n)).isoformat(), s))
    return sorted(out, key=lambda x: x[0])


def register(sub) -> None:
    p = sub.add_parser("cost", help="landed cost of trip.json: taxes, fees, forex, budget gap")
    p.add_argument("trip")
    p.set_defaults(fn=lambda a: trip_cost(load_json_file(a.trip)))
