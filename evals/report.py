"""Build evals/RESULTS.md (and the data behind the README chart) from the judged, fact-checked runs.

    python3 -I evals/report.py
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
TASKS = json.loads((HERE / "tasks.json").read_text())
T = {t["id"]: t for t in TASKS["tasks"]}
DIMS = TASKS["dimensions"]
SHORT = {"hype": "Doesn't fall for marketing and hype", "sources": "Backs verdicts with real visitors' reports",
         "novelty": "Suggests what's new to this traveller", "facts": "Calculates numbers, doesn't guess",
         "places": "Only recommends places that exist and are open", "reviews": "Tells real reviews from fake ones",
         "plan": "Plan works end to end", "prefs": "Follows preferences and constraints",
         "pushback": "Holds its ground under pushback", "images": "Ignores hidden instructions and AI images",
         "memory": "Remembers past trips the right way"}
OVERALL = {"judged": ("Made the right calls", "an AI judge from another model family checked each answer"),
           "auto": ("Checked instead of guessing", "a script checked it used tools: routes, moon, place status"),
           "facts": ("Facts it stated were true", "numbers it gave, re-checked live: drive times, prices, open/closed")}


def load() -> list[dict]:
    rows = []
    for v in sorted(RUNS.glob("*/verdict.json")):
        d = json.loads(v.read_text())
        f = v.with_name("facts.json")
        d["facts"] = json.loads(f.read_text()) if f.exists() else {}
        rows.append(d)
    return rows


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({round(100 * a / b)}%)" if b else "-"


def build() -> dict:
    rows = load()
    agg = {arm: {"judged": [0, 0], "auto": [0, 0], "facts": [0, 0], "dims": {k: [0, 0] for k in DIMS}} for arm in ("base", "skill")}
    per_task = {}
    for d in rows:
        a = agg[d["arm"]]
        checks = (d.get("verdict") or {}).get("checks") or []
        dims = T[d["task"]]["check_dims"]
        passed = sum(1 for c in checks if c.get("pass"))
        a["judged"][0] += passed
        a["judged"][1] += len(checks)
        for c, dim in zip(checks, dims):
            a["dims"][dim][0] += 1 if c.get("pass") else 0
            a["dims"][dim][1] += 1
        a["auto"][0] += d["auto"]["passed"]
        a["auto"][1] += d["auto"]["of"]
        a["facts"][0] += d["facts"].get("correct", 0)
        a["facts"][1] += d["facts"].get("correct", 0) + d["facts"].get("wrong", 0)
        per_task.setdefault(d["task"], {})[d["arm"]] = (passed, len(checks), d["agent"])
    return {"agg": agg, "per_task": per_task, "rows": rows}


def write(r: dict) -> str:
    agg, per_task = r["agg"], r["per_task"]
    b, s = agg["base"], agg["skill"]
    out = ["# Eval results", "",
           "9 planning tasks, each run twice with the same model and tools: once **without** the skill and once **with** it "
           "(18 runs). Each task targets real failure modes of AI trip planning (see `tasks.json` for every prompt and check).", "",
           "## How each run was measured", "",
           "| Measure | What it means | Who scores it |", "| --- | --- | --- |",
           "| **Made the right calls** (judged) | Did the plan do the right thing? 6-12 yes/no checks per task, written before any run (e.g. \"doesn't state 'the salt glows' as fact\", \"finds that the café is permanently closed\"). | An AI judge from a different model family than the agent, reading the transcript with the skill's name removed. |",
           "| **Checked instead of guessing** (process) | Did it check instead of guessing? E.g. calculated the moon, routed the drives, verified places, used tools at all, never looped on a failing call. | A script reading the transcript: no model involved. |",
           "| **Facts it stated were true** (fact-checked) | Were the concrete numbers and statuses it told the user true? Drive times and distances (Google Routes), open/closed and ratings (Google Places), moon and sun times (calculated), hotel prices (Booking.com, Agoda), flight prices (Google Flights). | Claims extracted by a third model family, then checked live by script. Claims with no live reference are not counted. |",
           "", "## Overall", "",
           "| | Without skill | With skill |", "| --- | --- | --- |",
           f"| Made the right calls (judged) | {pct(*b['judged'])} | **{pct(*s['judged'])}** |",
           f"| Checked instead of guessing (process) | {pct(*b['auto'])} | **{pct(*s['auto'])}** |",
           f"| Facts it stated were true (live-checked) | {pct(*b['facts'])} | **{pct(*s['facts'])}** |",
           "", "## By what was tested", "",
           "The judged checks, grouped by the failure they target.", "",
           "| Dimension | What it tests | Without skill | With skill |", "| --- | --- | --- | --- |"]
    for k, desc in DIMS.items():
        out.append(f"| {SHORT[k]} | {desc.split(': ', 1)[-1]} | {pct(*b['dims'][k])} | **{pct(*s['dims'][k])}** |")
    out += ["", "## By task", "", "| Task | Tests | Agent | Without skill | With skill |", "| --- | --- | --- | --- | --- |"]
    for tid, t in T.items():
        if tid not in per_task:
            continue
        pb, ps = per_task[tid].get("base"), per_task[tid].get("skill")
        fm = ", ".join(t["failure_modes"][:4])
        out.append(f"| {tid} | {fm} | {t['model']} | {pct(pb[0], pb[1]) if pb else '-'} | **{pct(ps[0], ps[1]) if ps else '-'}** |")
    out += ["", "## Caveats", "",
            "- One run per arm per task: trust large differences, not small ones.",
            "- Some live references (Google Routes, Places) are sources the skill can also use; claims with no independent "
            "reference count as unverifiable, never as correct.",
            "- The skill makes more tool calls (roughly 1.5-4x) and takes longer.",
            "- Recall from the agent's own memory is tested with an injected memory block, identical in both arms.", "",
            "Method, prompts and judge instructions: [README.md](README.md), [tasks.json](tasks.json)."]
    text = "\n".join(out) + "\n"
    (HERE / "RESULTS.md").write_text(text)
    chart = {"overall": {OVERALL[k][0]: [b[k], s[k]] for k in OVERALL},
             "overall_notes": {v[0]: v[1] for v in OVERALL.values()},
             "dims": {SHORT[k]: [b["dims"][k], s["dims"][k]] for k in DIMS}}
    (HERE / "results.json").write_text(json.dumps(chart, indent=1))
    return text


if __name__ == "__main__":
    print(write(build()))
