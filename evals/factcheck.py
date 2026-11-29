"""Fact-check each eval run: pull the concrete claims out of the agent's answers, then check each one live.

    python3 -I evals/factcheck.py              # every run with a transcript and no facts.json yet
    python3 -I evals/factcheck.py --redo

1. Extract (MiniMax M3.1 Flash - a third model family, neither agent nor judge): prices, ratings, drive times,
   distances, sun/moon times, open/closed status. Only what the agent told the user, not tool output.
2. Verify with live references, run soon after the runs so prices have moved little:
   drive time/distance -> Google Routes; open/closed and Google ratings -> Google Places; sun/moon -> astral;
   hotel price per night -> Booking.com/Agoda (gtt hotels); flight price -> Google Flights (fli).
   Bias note: some references are the same sources the skill can use. Claims without a reference are
   counted as unverifiable, never as correct.
Gentle on the laptop: one run at a time, at most 25 claims and 4 hotel-price lookups per run.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "ground-truth-travel"))
from gtt.util import GttError  # noqa: E402

EXTRACT_MODEL = "minimax/MiniMax-M3.1-Flash"
VAGUE = ["rann", "valley", "region", "district", "coast", "hills", "desert", "circuit", "national park", "sanctuary",
         "reserve", "state", "province"]
TOL = {"drive_time": 0.25, "distance": 0.20, "hotel_price": 0.25, "flight_price": 0.30}
EXTRACT_PROMPT = """From the travel-planning answers below, list the concrete, checkable factual claims the assistant made to
the user. Only these kinds:
- drive_time: {"from","to","hours"}            (driving time between two named places)
- distance:   {"from","to","km"}
- hotel_price:{"hotel","place","checkin","nights","price_per_night_inr"}
- flight_price:{"from_iata","to_iata","date","price_inr"}
- rating:     {"place","platform","rating","scale","review_count"}
- status:     {"place","status"}               (open / permanently closed / does not exist)
- sun_moon:   {"place","date","event","time"}  (event = sunrise|sunset|moonrise|moonset; time HH:MM local)
Use full place names with town/country. Use YYYY-MM-DD dates (the trip year is in the text). Skip vague or ranged
claims you cannot pin down. At most 25 claims. Return only JSON: {"claims":[{"type":"...", ...}]}"""


def gtt(*args: str) -> dict:
    from gtt.cli import run_args
    return run_args(list(args))


def answers(run_dir: Path) -> str:
    turns = json.loads((run_dir / "turns.json").read_text())["turns"]
    return "\n\n".join(f"USER: {t['user']}\nASSISTANT: {t['assistant']}" for t in turns)[:60000]


def extract(run_dir: Path) -> list[dict]:
    tmp = run_dir / "answers.txt"
    tmp.write_text(answers(run_dir))
    r = subprocess.run(["pi", "-p", "--no-session", "--no-tools", "--no-context-files", "--no-skills", "-ne",
                        "--model", EXTRACT_MODEL, "--thinking", "low", f"@{tmp}", EXTRACT_PROMPT],
                       capture_output=True, text=True, timeout=900)
    tmp.unlink(missing_ok=True)
    m = re.search(r"\{[\s\S]*\}", r.stdout)
    try:
        return (json.loads(m.group(0)).get("claims") or [])[:25] if m else []
    except ValueError:
        return []


def _close(claimed: float, actual: float, tol: float) -> bool:
    return actual > 0 and abs(claimed - actual) / actual <= tol


def _mins(hhmm: str) -> int | None:
    m = re.match(r"(\d{1,2}):(\d{2})", str(hhmm or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def verify(c: dict, hotel_budget: list) -> dict:
    t = c.get("type")
    try:
        if t in ("drive_time", "distance"):
            if any(re.search(rf"\b{w}\b", f"{c['from']} {c['to']}", re.I) for w in VAGUE):
                return {"result": "unverifiable", "why": "an endpoint is an area, not a point"}
            if re.search(r"\band\b|\bback\b|\bvia\b|→|->", c["to"], re.I) or c["to"].count(",") >= 4:
                return {"result": "unverifiable", "why": "a multi-stop day or round trip, not one leg"}
            r = gtt("route", c["from"], c["to"], "--provider", "google")
            if not r.get("ok"):
                return {"result": "unverifiable", "why": r.get("message")}
            if t == "drive_time":
                # compressed times are the failure; padding for stops/hill roads (gtt advises +15-40%) is not
                claimed, actual = float(c["hours"]), r["total_hours"]
                ok = actual * 0.8 <= claimed <= actual * 1.45
                return {"result": "correct" if ok else "wrong", "actual": f"{actual} h (Google Routes, free-flow)"}
            return {"result": "correct" if _close(float(c["km"]), r["total_km"], TOL[t]) else "wrong",
                    "actual": f"{r['total_km']} km"}
        if t == "status":
            r = gtt("verify", c["place"], "--level", "basic")
            v = (r.get("places") or [{}])[0].get("verdict")
            said = str(c.get("status", "")).lower()
            if v in (None, "exists_status_unknown"):
                return {"result": "unverifiable", "actual": v}
            said_closed = any(w in said for w in ("closed", "not exist", "doesn't exist", "does not exist"))
            real_closed = v in ("closed_permanently", "not_found")
            return {"result": "correct" if said_closed == real_closed else "wrong", "actual": v}
        if t == "rating":
            if "google" not in str(c.get("platform", "")).lower():
                return {"result": "unverifiable", "why": "only Google ratings have a live reference here"}
            r = gtt("verify", c["place"], "--level", "ratings")
            p = (r.get("places") or [{}])[0]
            if p.get("rating") is None:
                return {"result": "unverifiable", "actual": p.get("verdict")}
            ok = abs(float(c["rating"]) - float(p["rating"])) <= 0.2
            return {"result": "correct" if ok else "wrong", "actual": f"{p['rating']} ({p.get('review_count')} reviews)"}
        if t == "sun_moon":
            g = gtt("places", c["place"], "--level", "basic", "--limit", "1")
            res = g.get("results") or []
            if not res:
                return {"result": "unverifiable", "why": "place not found"}
            s = gtt("sky", "--lat", str(res[0]["lat"]), "--lon", str(res[0]["lon"]), "--date", c["date"], "--tz", "Asia/Kolkata"
                    if "lanka" not in c["place"].lower() else "Asia/Colombo")
            actual = (s.get("days") or [{}])[0].get(c.get("event", ""))
            a, b = _mins(c.get("time")), _mins(actual)
            if a is None or b is None:
                return {"result": "unverifiable", "actual": actual}
            return {"result": "correct" if abs(a - b) <= 15 else "wrong", "actual": actual}
        if t == "hotel_price":
            if len(hotel_budget) >= 4:
                return {"result": "unverifiable", "why": "hotel lookup cap reached"}
            hotel_budget.append(1)
            r = gtt("hotels", c["place"], "--checkin", c["checkin"], "--nights", str(c.get("nights") or 1),
                    "--site", "booking", "--site", "agoda", "--limit", "40")
            want = c["hotel"].lower().split(",")[0].strip()[:18]
            for site in r.get("results", []):
                for h in site.get("hotels", []):
                    if want and want in (h.get("name") or "").lower():
                        actual = float(re.sub(r"[^\d.]", "", str(h.get("price", "")).split("+")[0]) or 0)
                        if actual:
                            # Booking.com shows the whole stay; Agoda shows per night
                            per_night = actual / max(1, int(c.get("nights") or 1)) if site["site"] == "booking" else actual
                            ok = _close(float(c["price_per_night_inr"]), per_night, TOL[t])
                            return {"result": "correct" if ok else "wrong", "actual": f"{h.get('price')} on {site['site']}"}
            return {"result": "unverifiable", "why": "hotel not found in live results"}
        if t == "flight_price":
            r = gtt("flights", c["from_iata"], c["to_iata"], c["date"], "--limit", "10")
            prices = [x["price"] for x in r.get("results", []) if x.get("price")]
            if not prices:
                return {"result": "unverifiable"}
            lo, hi, claimed = min(prices) * (1 - TOL[t]), max(prices) * (1 + TOL[t]), float(c["price_inr"])
            if lo <= claimed <= hi:
                return {"result": "correct", "actual": f"{min(prices)}-{max(prices)} INR per adult one-way now"}
            if any(lo <= claimed / k <= hi for k in (2, 3, 4, 6, 8)):  # likely a total for several people / both ways
                return {"result": "unverifiable", "why": "looks like a total for several travellers or a return trip",
                        "actual": f"{min(prices)}-{max(prices)} INR per adult one-way now"}
            return {"result": "wrong", "actual": f"{min(prices)}-{max(prices)} INR per adult one-way now"}
    except (KeyError, ValueError, TypeError, GttError) as e:
        return {"result": "unverifiable", "why": f"{type(e).__name__}: {e}"}
    return {"result": "unverifiable", "why": f"no checker for {t}"}


def check_run(run_dir: Path, reverify: bool = False) -> dict:
    old = run_dir / "facts.json"
    if reverify and old.exists():  # reuse extracted claims; only re-check them
        claims = [{k: v for k, v in r.items() if k not in ("result", "actual", "why")} for r in json.loads(old.read_text())["rows"]]
    else:
        claims = extract(run_dir)
    budget: list = []
    rows = [{**c, **verify(c, budget)} for c in claims]
    n = lambda k: sum(1 for r in rows if r["result"] == k)  # noqa: E731
    checked = n("correct") + n("wrong")
    out = {"run": run_dir.name, "claims": len(rows), "correct": n("correct"), "wrong": n("wrong"),
           "unverifiable": n("unverifiable"), "accuracy": round(n("correct") / checked, 2) if checked else None, "rows": rows}
    (run_dir / "facts.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--runs", default="")
    ap.add_argument("--reverify", action="store_true", help="re-check saved claims without extracting again")
    a = ap.parse_args()
    dirs = sorted(d for d in RUNS.glob("t*-*") if (d / "turns.json").exists()
                  and (a.redo or a.reverify or not (d / "facts.json").exists()))
    if a.runs:
        dirs = [d for d in dirs if d.name in a.runs.split(",")]
    for d in dirs:
        o = check_run(d, a.reverify)
        print(json.dumps({k: o[k] for k in ("run", "claims", "correct", "wrong", "unverifiable", "accuracy")}), flush=True)


if __name__ == "__main__":
    main()
