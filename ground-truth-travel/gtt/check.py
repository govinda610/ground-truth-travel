"""The plan checker. Constraints are checked by code, not by the model's memory.

Verdict: "valid" (warnings allowed), "invalid" (fixable errors), or "infeasible" (cannot work as specified).
Every issue has a code, where it is, what is wrong, and a concrete fix.
"""
from __future__ import annotations

import datetime as dt

from . import cost, profile
from .util import GttError, host, load_json_file, now_utc, parse_date

ROAD_MODES = {"car", "taxi", "cab", "self-drive", "bus", "jeep", "bike", "motorbike", "scooter", "road", "auto"}
GRADES = "ABCD"
FIRST_HAND = {"first-hand", "official", "measured", "live"}
TTL_DAYS = {"price": 1, "availability": 1, "hours": 7, "status": 30, "review": 30, "permit": 30, "event_date": 30,
            "weather": 1, "fact": 365, "experience": 365}


def _mins(hhmm: str | None) -> int | None:
    if not hhmm:
        return None
    try:
        h, m = (int(x) for x in str(hhmm).split(":"))
        return h * 60 + m
    except ValueError:
        return None


def _age_days(stamp: str | None) -> float | None:
    if not stamp:
        return None
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return (now_utc() - t).total_seconds() / 86400


def allowed_grade(claim: dict) -> str:
    """A: >=2 independent first-hand/official sources, all within a year. B: one. C: anything else. D: contradicted."""
    if claim.get("contradicted"):
        return "D"
    srcs = claim.get("sources") or []
    if not srcs:
        return "D"
    good = [s for s in srcs if s.get("kind") in FIRST_HAND and not s.get("owner_benefits")]
    fresh = [s for s in good if (_age_days(s.get("published") or s.get("fetched")) or 9e9) <= 365]
    if len({host(s.get("url", "")) or s.get("url") for s in fresh}) >= 2:
        return "A"
    if good:
        return "B"
    return "C"


class Report:
    def __init__(self):
        self.issues: list[dict] = []

    def add(self, severity: str, code: str, where: str, message: str, fix: str | None = None):
        row = {"severity": severity, "code": code, "where": where, "message": message}
        if fix:
            row["fix"] = fix
        self.issues.append(row)


def check(trip: dict) -> dict:
    r = Report()
    party = profile.merge(trip.get("travellers", []))
    limits = trip.get("limits") or {}
    max_drive = float(limits.get("max_drive_hours_per_day", 7))
    max_active = float(limits.get("max_active_hours_per_day", 13))
    days = sorted(trip.get("days", []), key=lambda d: d.get("date", ""))
    if not days:
        r.add("error", "no_days", "trip", "trip has no days", "add one entry per date in trip.days")
    nights = cost.nights_of(trip)
    night_stay = {d: s for d, s in nights}
    familiar = set(party["familiar"])
    exp_by_date: dict[str, list[dict]] = {}
    tag_dates: dict[str, list[str]] = {}
    drive_by_day = {}

    for idx, day in enumerate(days):
        date = day.get("date", "?")
        items = day.get("items", [])
        exps = [i for i in items if i.get("type") == "experience"]
        exp_by_date[date] = exps
        drive = active = 0.0
        windows = []
        for n, it in enumerate(items, 1):
            where = f"{date} #{n} {it.get('name') or it.get('to') or it.get('slot') or it.get('type')}"
            hours = it.get("hours")
            if it.get("type") == "transfer":
                if not it.get("provider"):
                    r.add("error", "transfer_no_provider", where, "transfer has no named provider",
                          "name who provides it (operator, hotel car, train number) and a backup")
                if hours is None:
                    r.add("error", "transfer_no_duration", where, "transfer has no duration",
                          "get it from `gtt route` (or the operator's timetable)")
                elif not it.get("source"):
                    r.add("warning", "guessed_duration", where, f"{hours} h has no source",
                          "replace with a routed time from `gtt route` and set source")
                if hours is not None:
                    active += float(hours)
                    if (it.get("mode") or "car").lower() in ROAD_MODES:
                        drive += float(hours)
            elif it.get("type") == "experience" and hours is not None:
                active += float(hours)
            start = _mins(it.get("start") or it.get("depart"))
            if start is not None and hours is not None:
                windows.append((start, start + float(hours) * 60, where))
            if it.get("type") == "meal" and party["diet"] and it.get("diet_ok") is not True:
                r.add("warning", "diet_unverified", where, f"not confirmed to suit: {', '.join(party['diet'])}",
                      "check the menu or recent reviews mentioning the diet; set diet_ok: true when confirmed")
            if it.get("type") in ("experience", "transfer"):
                from .calendar import season_issues
                for si in season_issues(f"{it.get('name', '')} {it.get('place', '')} {it.get('to', '')}", date):
                    sev = "error" if si["kind"] in ("closed", "outside_season") else "warning"
                    r.add(sev, "seasonal_closure", where, f"{si['what']} ({si['window']})", "confirm on the official site; "
                          "change the date or the plan" + (f" - {si['note']}" if si.get("note") else ""))
            if it.get("type") == "experience":
                _check_experience(r, trip, it, date, where, familiar, party)
                for t in [profile.tag(x) for x in it.get("tags", [])[:1]]:
                    tag_dates.setdefault(t, []).append(date)
            if it.get("cost") and it.get("type") in ("transfer", "experience") and not (it.get("price_source") or it.get("source")):
                r.add("warning", "unsourced_price", where, f"cost {it['cost']} has no source or timestamp",
                      "record where the price came from and when (price_source: {source, fetched})")
            _check_booking_window(r, trip, it, date, where)
            if it.get("type") == "experience" and (it.get("last_mile") is None) and it.get("needs_transfer"):
                r.add("warning", "last_mile_unknown", where, "no last-mile plan (taxi union, no app cabs, last bus/boat time)",
                      "find how people actually get there and back, and the last departure")
        windows.sort()
        for (s1, e1, w1), (s2, e2, w2) in zip(windows, windows[1:]):
            if s2 < e1 - 1:
                r.add("error", "schedule_overlap", date, f"'{w1}' runs until {int(e1 // 60):02d}:{int(e1 % 60):02d} but '{w2}' starts earlier",
                      "move the later item or shorten the earlier one")
        drive_by_day[date] = drive
        if drive > max_drive:
            r.add("error", "drive_hours", date, f"{drive:g} h on the road; limit is {max_drive:g} h",
                  "split the drive with an overnight stop, drop a stop, or take a train/flight")
        if active > 18:
            r.add("infeasible", "day_too_long", date, f"{active:g} h of travel and activities in one day",
                  "this day cannot work; spread it over two days or drop stops")
        elif active > max_active:
            r.add("error", "day_too_long", date, f"{active:g} h of travel and activities; limit is {max_active:g} h",
                  "drop or move an item; leave rest and meal time")
        _check_meals(r, day, idx, len(days), night_stay)

    new_by_date, seen = {}, set()
    for date in sorted(exp_by_date):
        for e in exp_by_date[date]:
            tags = [profile.tag(t) for t in e.get("tags", [])]
            primary = tags[0] if tags else profile.tag(e.get("name", ""))
            if not familiar.intersection(tags) and (primary not in seen or e.get("reason")):
                new_by_date.setdefault(date, []).append(e)
            seen.add(primary)
    _check_health(r, trip, days)
    _check_nights(r, nights, new_by_date)
    for t, dates in tag_dates.items():
        if len(dates) > 1:
            exps = [e for d in dates for e in exp_by_date.get(d, []) if profile.tag((e.get("tags") or [""])[0]) == t]
            if not any(e.get("reason") for e in exps):
                r.add("warning", "repeated_experience", ", ".join(dates), f"'{t}' appears on {len(dates)} days",
                      "keep one unless the repeat has a stated reason (weather backup, different event)")
    _check_stays(r, trip)
    _check_claims(r, trip)

    landed = cost.trip_cost(trip)
    if landed.get("over_budget_by"):
        r.add("error", "over_budget", "trip", f"landed total {landed['total']:,} is {landed['over_budget_by']:,} over the "
              f"{landed['budget']:,} budget", "cut filler nights first, then the most expensive item that adds nothing new")

    sev = {i["severity"] for i in r.issues}
    verdict = "infeasible" if "infeasible" in sev else "invalid" if "error" in sev else "valid"
    new_exps = {e.get("name") for es in new_by_date.values() for e in es}
    stats = {"days": len(days), "nights": len(nights), "drive_hours_total": round(sum(drive_by_day.values()), 1),
             "drive_hours_max_day": round(max(drive_by_day.values() or [0]), 1), "new_experiences": len(new_exps),
             "filler_nights": sum(1 for i in r.issues if i["code"] == "filler_night"), "landed_total": landed["total"],
             "currency": landed["currency"]}
    order = {"infeasible": 0, "error": 1, "warning": 2, "info": 3}
    return {"ok": True, "verdict": verdict, "stats": stats, "party": {k: party[k] for k in ("diet", "top_priorities", "conflicts")},
            "issues": sorted(r.issues, key=lambda i: order[i["severity"]])}


def _check_experience(r: Report, trip: dict, it: dict, date: str, where: str, familiar: set, party: dict) -> None:
    tags = {profile.tag(t) for t in it.get("tags", [])}
    hit = tags & familiar
    if hit and not it.get("reason"):
        comp = next((party["comparables"][t] for t in hit if t in party["comparables"]), None)
        r.add("warning", "familiar", where, f"familiar to this party ({', '.join(sorted(hit))})"
              + (f"; nearest comparable: {comp}" if comp else ""),
              "drop it, label it 'familiar to you', or state why it beats their comparable")
    text = f"{it.get('name', '')} {it.get('place', '')}".lower()
    done = [d for d in party["done"] if d and d in text]
    if done:
        r.add("warning", "already_done", where, f"already visited: {', '.join(done)}", "replace unless they asked to return")
    if it.get("needs_dark_sky") or it.get("needs_moon"):
        _check_sky(r, trip, it, date, where)


def _check_sky(r: Report, trip: dict, it: dict, date: str, where: str) -> None:
    from . import sky
    lat, lon, start = it.get("lat"), it.get("lon"), it.get("start")
    if lat is None or lon is None or not start or not trip.get("tz"):
        r.add("warning", "sky_unchecked", where, "needs lat, lon, start and trip tz to check the sky",
              "add them; the check is free and exact")
        return
    try:
        info = sky.day(float(lat), float(lon), date, trip["tz"], at=start)
    except GttError as e:
        r.add("warning", "sky_unchecked", where, e.message, e.hint)
        return
    at = info["at"]
    if it.get("needs_dark_sky") and not at["dark_enough_for_stars"]:
        r.add("error", "sky_conflict", where, f"at {start}: {at['sky']} (moon {info['moon_illumination_pct']}% lit, "
              f"altitude {at['moon_altitude_deg']} deg; astronomical dusk {info['astronomical_dusk']})",
              "pick a date near new moon or a time after moonset/astronomical dusk; or drop the 'stars' promise")
    if it.get("needs_moon") and not at["moonlit_landscape"]:
        r.add("error", "sky_conflict", where, f"at {start}: moon {'below the horizon' if not at['moon_up'] else 'too thin'} "
              f"({info['moon_illumination_pct']}% lit, rises {info['moonrise']})", "move the time after moonrise or change the date")


def _check_meals(r: Report, day: dict, idx: int, n_days: int, night_stay: dict) -> None:
    date = day.get("date", "?")
    if n_days == 1:
        need = ["lunch"]
    elif idx == 0:
        need = ["lunch", "dinner"]
    elif idx == n_days - 1:
        need = ["breakfast", "lunch"]
    else:
        need = ["breakfast", "lunch", "dinner"]
    have = {i.get("slot") for i in day.get("items", []) if i.get("type") == "meal"}
    have |= set(day.get("meals_exempt", []))
    prev = (parse_date(date) - dt.timedelta(days=1)).isoformat()
    if "breakfast" in (night_stay.get(prev) or {}).get("meals_included", []):
        have.add("breakfast")
    if "dinner" in (night_stay.get(date) or {}).get("meals_included", []):
        have.add("dinner")
    missing = [m for m in need if m not in have]
    if missing:
        r.add("error", "missing_meal", date, f"no {', '.join(missing)} planned",
              "add a named place that fits the diet, or mark it included by the stay")


def _check_nights(r: Report, nights: list, new_by_date: dict) -> None:
    for date, stay in nights:
        nxt = (parse_date(date) + dt.timedelta(days=1)).isoformat()
        new = new_by_date.get(date, []) + new_by_date.get(nxt, [])
        if not new and not stay.get("reason"):
            price = stay.get("price_per_night")
            r.add("warning", "filler_night", f"night of {date}", f"'{stay.get('name')}' ({price or '?'}/night) unlocks nothing new "
                  "that evening or the next day", "book the cheapest clean, well-reviewed stay near the next morning's start, or cut the night")


def _check_stays(r: Report, trip: dict) -> None:
    for s in trip.get("stays", []):
        where = f"stay {s.get('id') or s.get('name')}"
        src = s.get("price_source") or {}
        if s.get("price_per_night") and not src.get("source"):
            r.add("warning", "unsourced_price", where, "nightly price has no source", "take it from a live listing or checkout page")
        age = _age_days(src.get("fetched"))
        if s.get("price_per_night") and src.get("source") and (age is None or age > 1):
            r.add("warning", "stale_price", where, "price is older than 24 h or undated", "re-check before booking")
        if s.get("refundable") is None:
            r.add("info", "refund_terms_unknown", where, "cancellation terms not recorded", "note the free-cancellation deadline")
        _check_booking_window(r, trip, s, s.get("check_in", "?"), where)
        cb = s.get("cancel_by")
        if s.get("refundable") and cb and _age_days(f"{cb}T23:59:59") is not None and parse_date(cb) < now_utc().date():
            r.add("warning", "cancel_window_passed", where, f"free cancellation ended {cb}", "the price is now committed; decide to keep or rebook")


def _check_health(r: Report, trip: dict, days: list) -> None:
    limits = trip.get("limits") or {}
    max_alt = limits.get("max_altitude_m")
    party_mob = profile.merge(trip.get("travellers", []))["mobility"]
    for day in days:
        for n, it in enumerate(day.get("items", []), 1):
            where = f"{day.get('date')} #{n} {it.get('name') or it.get('to') or it.get('type')}"
            alt = it.get("altitude_m")
            if alt and max_alt and float(alt) > float(max_alt):
                r.add("error", "altitude", where, f"{alt} m is above the party's limit ({max_alt} m)",
                      "choose a lower route, add acclimatisation nights, or get a doctor's OK")
            if alt and float(alt) >= 3000 and it.get("type") == "transfer" and not (it.get("acclimatised") or trip.get("acclimatisation_nights")):
                r.add("warning", "altitude", where, f"sleeping/travelling at {alt} m: plan acclimatisation (first night lower, slow ascent)",
                      "add acclimatisation nights before; watch for headache, nausea, breathlessness at rest")
            if (it.get("mode") or "").lower() in ("car", "taxi", "self-drive") and it.get("hill_road") and it.get("hours") and float(it["hours"]) > 4:
                r.add("warning", "hill_drive", where, f"{it['hours']} h on hill roads: motion sickness, fatigue, no driving after dark",
                      "split the drive, carry motion-sickness remedies, start early")
            if it.get("heat_c") and float(it["heat_c"]) >= 42 and it.get("hours") and float(it["hours"]) >= 2 and not it.get("indoor"):
                r.add("warning", "heat", where, f"{it['heat_c']} C for {it['hours']} h outdoors", "shift to early morning/evening; water and shade")
    if party_mob:
        for day in days:
            for n, it in enumerate(day.get("items", []), 1):
                if it.get("walking_km") and float(it["walking_km"]) > 3:
                    r.add("warning", "mobility", f"{day.get('date')} #{n}", f"{it['walking_km']} km walking; party notes: {'; '.join(party_mob)}",
                          "check transport inside the site, benches, stairs")


def _check_booking_window(r: Report, trip: dict, item: dict, date: str, where: str) -> None:
    """Train tickets, safari permits, festival camps and flights sell on a schedule: when does booking open, and is it open?"""
    opens = item.get("booking_opens") or item.get("opens")
    if item.get("book") is False or not item.get("cost"):
        return
    if opens is None:
        if item.get("needs_booking"):
            r.add("warning", "booking_window_unknown", where, "needs booking but no opening date recorded",
                  "find when sales open (ARP, permit portal, camp season) and set booking_opens; set book: false if walk-in")
        return
    try:
        opens_on = parse_date(opens)
    except GttError:
        r.add("warning", "booking_window_unknown", where, f"booking_opens {opens!r} is not a date", "use YYYY-MM-DD")
        return
    today = now_utc().date()
    service = parse_date(date) if date != "?" else today
    if today < opens_on:
        r.add("warning", "not_yet_bookable", where, f"booking opens {opens_on} ({(opens_on - today).days} days from now)",
              "set a reminder for the opening day; have the ID/payment ready")
    elif opens_on <= today and item.get("sellout_risk") and not item.get("booked"):
        r.add("warning", "sellout_risk", where, f"bookable since {opens_on} and sells out; not yet booked",
              "book now or have a fallback slot")


def _check_claims(r: Report, trip: dict) -> None:
    refs = {f"stay:{s.get('id')}" for s in trip.get("stays", [])}
    costly = {f"stay:{s.get('id')}" for s in trip.get("stays", []) if s.get("price_per_night")}
    for d in trip.get("days", []):
        for n, it in enumerate(d.get("items", []), 1):
            refs.add(f"{d.get('date')}#{n}")
            if it.get("cost"):
                costly.add(f"{d.get('date')}#{n}")
    from .fetch import SUPERLATIVES
    for c in trip.get("claims", []):
        where = f"claim {c.get('id') or c.get('text', '')[:40]}"
        allowed = allowed_grade(c)
        stated = (c.get("grade") or "D").upper()
        hype = SUPERLATIVES.findall(c.get("text", ""))
        if hype and allowed in "CD":
            r.add("error", "hype_as_fact", where, f"uses {', '.join(sorted({h.lower() for h in hype}))} on {allowed}-grade evidence",
                  "restate it as what the traveller will actually see on their dates (calculated conditions, crowds, lights) "
                  "and label the original as marketing")
        if GRADES.index(stated) < GRADES.index(allowed):
            r.add("error", "grade_inflated", where, f"graded {stated} but evidence supports {allowed}",
                  "lower the grade or add independent first-hand sources from the last 12 months")
        ttl = TTL_DAYS.get(c.get("type", "fact"), 365)
        ages = [a for a in (_age_days(s.get("fetched")) for s in c.get("sources", [])) if a is not None]
        if ages and min(ages) > ttl:
            r.add("warning", "stale_claim", where, f"{c.get('type', 'fact')} evidence older than {ttl} day(s)", "re-check it live")
        for ref in c.get("supports", []):
            if ref not in refs:
                r.add("warning", "bad_ref", where, f"supports unknown item {ref}", "use stay:<id> or YYYY-MM-DD#n")
            elif ref in costly and allowed in "CD":
                r.add("warning", "weak_evidence_for_spend", where, f"money depends on a grade {allowed} claim",
                      "get a second, independent first-hand source before paying")


def register(sub) -> None:
    p = sub.add_parser("check", help="check trip.json: meals, transfers, drive hours, sky, filler nights, budget, grades")
    p.add_argument("trip")
    p.set_defaults(fn=lambda a: check(load_json_file(a.trip)))
