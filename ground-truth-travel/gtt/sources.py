"""Which sources to use for a need, in which region, and how to reach them (catalog/sources.json)."""
from __future__ import annotations

import json
from pathlib import Path

from .util import GttError

CATALOG = Path(__file__).resolve().parent.parent / "catalog" / "sources.json"
RECIPES = Path(__file__).resolve().parent.parent / "catalog" / "recipes.json"
ACCESS_ORDER = ["gtt", "Connected", "MCP", "API", "Connector", "Scrape", "Browser", "App"]


def _rank(s: dict) -> int:
    if s.get("gtt"):
        return 0
    acc = s.get("access", "")
    return next((i for i, a in enumerate(ACCESS_ORDER) if a in acc), len(ACCESS_ORDER))


def recipe(id_: str) -> dict:
    data = json.loads(RECIPES.read_text())
    for r in data["recipes"]:
        if r["id"] == id_:
            return {"ok": True, **r, "route_note": data["note"]}
    raise GttError(f"no recipe {id_!r}", "one of: " + ", ".join(r["id"] for r in data["recipes"]), "bad_input")


def find(need: str | None = None, region: str = "*", text: str | None = None, limit: int = 12) -> dict:
    data = json.loads(CATALOG.read_text())
    rows = data["sources"]
    recs = json.loads(RECIPES.read_text())["recipes"]
    needs = sorted({s["need"] for s in rows})
    if need and need not in needs:
        raise GttError(f"unknown need {need!r}", "one of: " + ", ".join(needs), "bad_input")
    region = region.upper()
    out = [s for s in rows if (not need or s["need"] == need) and (s["region"] in ("*", region) or region == "*")
           and (not text or text.lower() in f"{s['name']} {s['best_for']}".lower())]
    out.sort(key=lambda s: (s["region"] != region, _rank(s)))
    matched = [r for r in recs if (not need or r["need"] == need) and r["region"] in ("*", region.upper())
               and (not text or text.lower() in f"{r['name']} {r['id']}".lower())]
    return {"ok": True, "need": need, "region": region, "sources": out[:limit], "total_matching": len(out),
            "recipes": [{"id": r["id"], "name": r["name"], "browser_only": r["browser_only"]} for r in matched[:6]],
            "needs": needs if not need else None, "access_legend": data["access_legend"],
            "rule": "use the highest-ranked route that works; say when a source failed and which fallback answered; "
                    "recipes = sites with no API (gtt recipe <id> says how to read them)"}


def register(sub) -> None:
    p = sub.add_parser("sources", help="best sources for a need (flights, stays, trains, first-hand, ...) and how to reach them")
    p.add_argument("--need")
    p.add_argument("--region", default="*", help="IN, JP, CN, KR, TH, VN, LK, EU or *")
    p.add_argument("--text", help="filter by name/purpose")
    p.add_argument("--limit", type=int, default=12)
    p.set_defaults(fn=lambda a: find(a.need, a.region, a.text, a.limit))
    r = sub.add_parser("recipe", help="how to read a site that has no API (URL pattern, fields, what to confirm)")
    r.add_argument("id")
    r.set_defaults(fn=lambda a: recipe(a.id))
