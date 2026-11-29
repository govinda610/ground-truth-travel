"""Build the trip picker: one self-contained HTML page from trip.json.

Each traveller rates options privately (pick / maybe / veto), the page shows agreement only when both have voted,
totals (cost, drive hours, new experiences) update with the choices, and an export button produces the choices JSON
for the agent to read back. No build step, no network: everything is embedded.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from . import check, cost
from .util import GttError, load_json_file

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "picker.html"


def _options(trip: dict) -> list[dict]:
    """Every stay and experience becomes a card; transfers and meals stay in the day list."""
    opts, seen = [], set()
    for s in trip.get("stays", []):
        opts.append({"id": f"stay:{s.get('id')}", "kind": "stay", "name": s.get("name") or s.get("id"),
                     "sub": f"{s.get('nights', 1)} night(s) from {s.get('check_in', '?')}",
                     "price": (s.get("price_per_night") or 0) * int(s.get("nights", 1)), "date": s.get("check_in"),
                     "note": s.get("reason") or "", "meta": s})
    for day in trip.get("days", []):
        for n, it in enumerate(day.get("items", []), 1):
            if it.get("type") != "experience":
                continue
            oid = f"{day['date']}#{n}"
            if oid in seen:
                continue
            seen.add(oid)
            opts.append({"id": oid, "kind": "experience", "name": it.get("name") or it.get("place") or "experience",
                         "sub": " ".join(x for x in [day.get("date"), it.get("start") and f"at {it['start']}"] if x),
                         "price": it.get("cost") or 0, "date": day.get("date"),
                         "note": it.get("reason") or " ".join(it.get("tags") or []), "meta": it})
    return opts


def _ai_labels(raw: bytes) -> list[str]:
    """AI/provenance labels inside the file (IPTC DigitalSourceType, generator names, C2PA AI assertions)."""
    from .image import AI_MARKERS
    return sorted({v for k, v in AI_MARKERS.items() if k in raw})


def _embed(photo: dict, base: Path) -> dict | None:
    """Photo -> data URI (so the page works offline and links can't expire). Max 600 KB each."""
    import base64
    import mimetypes
    from .util import http
    src = photo.get("src") or photo.get("url") or photo.get("file")
    if not src:
        return None
    try:
        if src.startswith(("http://", "https://")):
            status, raw, _ = http(src, headers={"User-Agent": "Mozilla/5.0"}, max_bytes=600_000)
            if status >= 400 or len(raw) >= 600_000:
                return None
            mime = "image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/png" if raw[:4] == b"\x89PNG" else "image/webp"
        else:
            f = (base / src).expanduser() if not src.startswith(("/", "~")) else Path(src).expanduser()
            raw = f.read_bytes()
            if len(raw) >= 600_000:
                return None
            mime = mimetypes.guess_type(str(f))[0] or "image/jpeg"
    except (GttError, OSError):
        return None
    if photo.get("ai_or_composite"):  # the agent looked and judged it fake: never embed
        return {"excluded": True, "src": src, "why": photo.get("why") or "judged AI-generated or composite by the agent"}
    ai = _ai_labels(raw)
    if ai:
        return {"excluded": True, "src": src, "why": "; ".join(ai)}
    return {"data": f"data:{mime};base64,{base64.b64encode(raw).decode()}", "kind": photo.get("kind", "unknown"),
            "source": photo.get("source") or (src if src.startswith("http") else ""), "date": photo.get("date"),
            "caption": photo.get("caption"), "credit": photo.get("credit"), "seen_by_agent": bool(photo.get("seen_by_agent"))}


def _route(trip: dict) -> dict:
    """Stops with coordinates, in day order, for an offline SVG sketch and a Google Maps directions link."""
    stops = []
    for s_ in trip.get("stays", []):
        if s_.get("lat") and s_.get("lon"):
            stops.append({"date": s_.get("check_in"), "name": s_.get("name"), "lat": s_["lat"], "lon": s_["lon"], "kind": "stay"})
    for day in trip.get("days", []):
        for it in day.get("items", []):
            if it.get("lat") and it.get("lon"):
                stops.append({"date": day.get("date"), "name": it.get("name") or it.get("to") or it.get("place"),
                              "lat": it["lat"], "lon": it["lon"], "kind": it.get("type"), "start": it.get("start")})
    # within a day: transfers, then morning items, then the night's stay, then the rest
    for x in stops:
        x["order"] = 0 if x["kind"] == "transfer" else 2 if x["kind"] == "stay" else 1 if (x.get("start") or "99") < "14:00" else 3
    stops.sort(key=lambda x: (x["date"] or "", x.pop("order")))
    dedup = []
    for st in stops:
        if not dedup or (round(dedup[-1]["lat"], 3), round(dedup[-1]["lon"], 3)) != (round(st["lat"], 3), round(st["lon"], 3)):
            dedup.append(st)
    link = None
    if len(dedup) >= 2:
        pts = "/".join(f"{x['lat']},{x['lon']}" for x in dedup[:10])
        link = f"https://www.google.com/maps/dir/{pts}"
    return {"stops": dedup, "maps_link": link}


def build(trip_path: str, out: str | None = None, photos: dict | None = None) -> dict:
    trip = load_json_file(trip_path)
    if not trip.get("travellers"):
        raise GttError("trip.json has no travellers; the picker needs at least one", code="bad_input")
    data = {
        "name": trip.get("name", "Trip"), "tz": trip.get("tz"), "currency": trip.get("currency", "INR"),
        "budget": (trip.get("budget") or {}).get("total"), "travellers": [t.get("name") for t in trip["travellers"]],
        "options": _options(trip), "days": trip.get("days", []),
        "priorities": {t["name"]: t.get("weights", {}) for t in trip["travellers"]},
        "verdict": check.check(trip).get("verdict"), "landed_total": cost.trip_cost(trip).get("total"),
        "route": _route(trip),
    }
    base = Path(trip_path).expanduser().resolve().parent
    skipped, excluded = 0, []
    for o in data["options"]:
        pics = [_embed(ph, base) for ph in (o["meta"].get("photos") or [])[:6]]
        skipped += sum(1 for x in pics if x is None)
        excluded += [{"option": o["name"], **x} for x in pics if x and x.get("excluded")]
        o["photos"] = [x for x in pics if x and not x.get("excluded")][:4]
        o["meta"] = {k: v for k, v in o["meta"].items() if k != "photos"}
        o["claims"] = [{"grade": c.get("grade"), "text": c.get("text")} for c in trip.get("claims", [])
                       if o["id"] in (c.get("supports") or [])]
    page = TEMPLATE.read_text().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False)).replace(
        "__TITLE__", html.escape(data["name"]))
    out = out or str(Path(trip_path).with_suffix(".picker.html"))
    Path(out).write_text(page)
    unseen = sum(1 for o in data["options"] for ph in o["photos"] if not ph["seen_by_agent"])
    return {"ok": True, "html": str(out), "options": len(data["options"]), "travellers": data["travellers"],
            "photos": sum(len(o["photos"]) for o in data["options"]), "photos_skipped": skipped,
            "photos_excluded_as_ai_or_composite": excluded,
            "photo_rule": "only photos you have looked at (seen_by_agent: true) and traced to a real visitor where possible; "
                          "mark fakes with ai_or_composite: true so they are never shown",
            "photos_not_viewed_by_agent": unseen, "route_stops": len(data["route"]["stops"]),
            "how": "open the file in a browser; each traveller votes; 'Export choices' downloads a JSON file for the agent"}


def read_choices(path: str) -> dict:
    """The exported choices file -> summary the agent can act on."""
    data = load_json_file(path)
    votes = data.get("votes", {})
    rows = []
    for oid, by in votes.items():
        by = {k: v for k, v in by.items() if v}
        vetoes = [k for k, v in by.items() if v == "veto"]
        picks = [k for k, v in by.items() if v == "pick"]
        status = ("vetoed" if vetoes else "agreed" if len(picks) == len(data.get("travellers", [])) and picks
                  else "split" if picks else "pending")
        rows.append({"id": oid, "status": status, "picks": picks, "vetoes": vetoes,
                     "comments": [c for c in (data.get("comments", {}).get(oid) or []) if c]})
    order = {"vetoed": 0, "split": 1, "agreed": 2, "pending": 3}
    return {"ok": True, "trip": data.get("trip"), "exported": data.get("exported"),
            "options": sorted(rows, key=lambda r: order[r["status"]]),
            "next": "drop vetoed, discuss split, keep agreed; re-run gtt check on the revised trip.json"}


def register(sub) -> None:
    p = sub.add_parser("picker", help="build the self-contained trip picker page from trip.json")
    p.add_argument("trip")
    p.add_argument("--out", help="output path (default: <trip>.picker.html)")
    p.set_defaults(fn=lambda a: build(a.trip, a.out))
    r = sub.add_parser("choices", help="summarise an exported choices file")
    r.add_argument("file")
    r.set_defaults(fn=lambda a: read_choices(a.file))
