"""Traveller preferences for one trip: merge a party's profiles, and print memory lines for the host agent to save.

There is no separate memory store. Each traveller's preferences live in the host agent's own memory; at intake the
agent copies them into trip.json["travellers"], and these helpers turn them into one set of trip constraints.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from .util import GttError, load_json_file

WEIGHT_KEYS = ["cleanliness", "safety", "food", "comfort", "value", "uniqueness", "offbeat", "nature", "culture",
               "adventure", "crowds_avoid", "accessibility", "nightlife", "photography"]


def tag(s: str) -> str:
    return "-".join(str(s).lower().replace("_", " ").split())


REGIONS = Path(__file__).resolve().parent.parent / "catalog" / "familiar_by_region.json"


def region_familiar(home: str) -> set:
    """Everyday-at-home defaults for a home region (catalog/familiar_by_region.json): India-wide + the state."""
    try:
        regions = json.loads(REGIONS.read_text())["regions"]
    except (OSError, ValueError, KeyError):
        return set()
    text = (home or "").lower()
    out = set()
    for r in regions.values():
        if any(m in text for m in r["match"]):
            out |= {tag(x) for x in r["familiar"]}
    if out and any(r for code, r in regions.items() if code.startswith("IN-") and any(m in text for m in r["match"])):
        out |= {tag(x) for x in regions["IN"]["familiar"]}
    return out


def merge(travellers: list[dict]) -> dict:
    """Hard filters add up (union); weights are averaged and big disagreements are flagged."""
    diet, familiar, done, musts, mobility, comparables, conflicts = set(), set(), set(), set(), [], {}, []
    defaults: set = set()
    weights: dict[str, list[tuple[str, float]]] = {}
    for t in travellers:
        who = t.get("name", "?")
        diet |= {tag(x) for x in t.get("diet", [])}
        not_familiar = {tag(x) for x in t.get("not_familiar", [])}  # the traveller says these are new to them
        seeded = region_familiar(t.get("home", "")) - not_familiar
        defaults |= seeded
        familiar |= {tag(x) for x in t.get("familiar", [])} | seeded
        done |= {str(x).lower().strip() for x in t.get("done", [])}
        musts |= {str(x).strip() for x in t.get("non_negotiables", [])}
        if t.get("mobility"):
            mobility.append(f"{who}: {t['mobility']}")
        for k, v in (t.get("comparables") or {}).items():
            comparables.setdefault(tag(k), v)
        for k, v in (t.get("weights") or {}).items():
            try:
                weights.setdefault(tag(k).replace("-", "_"), []).append((who, float(v)))
            except (TypeError, ValueError):
                raise GttError(f"weight {k}={v!r} for {who} is not a number 1-5", code="bad_input")
    merged_weights = {}
    for k, vals in weights.items():
        nums = [v for _, v in vals]
        merged_weights[k] = round(mean(nums), 1)
        if len(nums) > 1 and max(nums) - min(nums) >= 3:
            conflicts.append(f"{k}: " + ", ".join(f"{w}={v:g}" for w, v in vals))
    top = sorted(merged_weights, key=lambda k: -merged_weights[k])[:4]
    return {"travellers": [t.get("name") for t in travellers], "diet": sorted(diet), "familiar": sorted(familiar),
            "familiar_from_home_region": sorted(defaults),
            "done": sorted(done), "non_negotiables": sorted(musts), "mobility": mobility,
            "comparables": comparables, "weights": merged_weights, "top_priorities": top, "conflicts": conflicts}


def card(traveller: dict) -> dict:
    """Short, tagged lines for the host agent's memory (one fact per line, nothing sensitive)."""
    who = traveller.get("name", "traveller")
    p = f"travel({who})"
    lines = []
    if traveller.get("home"):
        lines.append(f"{p}: home region {traveller['home']}")
    if traveller.get("diet"):
        lines.append(f"{p}: diet {', '.join(traveller['diet'])}")
    if traveller.get("weights"):
        w = sorted(traveller["weights"].items(), key=lambda kv: -float(kv[1]))
        lines.append(f"{p}: priorities " + ", ".join(f"{k} {v}" for k, v in w))
    if traveller.get("style"):
        lines.append(f"{p}: style {traveller['style']}")
    if traveller.get("familiar"):
        lines.append(f"{p}: familiar at home (not novel) {', '.join(traveller['familiar'])}")
    if traveller.get("comparables"):
        lines.append(f"{p}: best comparables " + "; ".join(f"{k}={v}" for k, v in traveller["comparables"].items()))
    if traveller.get("done"):
        lines.append(f"{p}: already visited, don't suggest {', '.join(traveller['done'])}")
    if traveller.get("non_negotiables"):
        lines.append(f"{p}: non-negotiables {', '.join(traveller['non_negotiables'])}")
    if traveller.get("mobility"):
        lines.append(f"{p}: mobility {traveller['mobility']}")
    for v in traveller.get("verdicts", [])[-5:]:
        lines.append(f"{p}: verdict {v.get('trip')} ({v.get('date', '')}): {v.get('verdict')} - {v.get('why', '')}".rstrip(" -"))
    return {"ok": True, "name": who, "memory_lines": lines,
            "save_rule": "Save each line with the host agent's own memory tool; replace older lines with the same prefix "
                         "and topic. Never save bookings, PNRs, documents, payment details or future whereabouts."}


def register(sub) -> None:
    p = sub.add_parser("profile", help="merge a party's preferences, or print memory lines for one traveller")
    ps = p.add_subparsers(dest="action", required=True)
    m = ps.add_parser("merge", help="combined constraints for trip.json travellers")
    m.add_argument("trip")
    m.set_defaults(fn=lambda a: {"ok": True, **merge(load_json_file(a.trip).get("travellers", []))})
    c = ps.add_parser("card", help="memory lines for one traveller in trip.json")
    c.add_argument("trip")
    c.add_argument("--name", required=True)
    c.set_defaults(fn=lambda a: card(_find(load_json_file(a.trip), a.name)))


def _find(trip: dict, name: str) -> dict:
    for t in trip.get("travellers", []):
        if t.get("name", "").lower() == name.lower():
            return t
    raise GttError(f"no traveller named {name!r} in trip.json", code="bad_input")
