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
    }
    page = TEMPLATE.read_text().replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False)).replace(
        "__TITLE__", html.escape(data["name"]))
    out = out or str(Path(trip_path).with_suffix(".picker.html"))
    Path(out).write_text(page)
    return {"ok": True, "html": str(out), "options": len(data["options"]), "travellers": data["travellers"],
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
