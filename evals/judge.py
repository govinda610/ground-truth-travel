"""Judge the eval runs: scripted checks + a cross-family model judge on blinded transcripts, then a results table.

    python3 -I evals/judge.py            # judge every run under evals/runs that has a transcript
    python3 -I evals/judge.py --redo     # re-judge even if a verdict exists
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
TASKS = {t["id"]: t for t in json.loads((HERE / "tasks.json").read_text())["tasks"]}
BRIDGE = Path("~/.pi/agent/npm/node_modules/pi-claude-bridge").expanduser()
README = (HERE / "README.md").read_text()
PROMPT = README[README.index("```\nYou are grading") + 4: README.index("```", README.index("```\nYou are grading") + 4)]
MAX_CHARS = 150_000

import sys
sys.path.insert(0, str(HERE))
from score import ARM_HINTS, auto  # noqa: E402


def blinded(run_dir: Path) -> str:
    text = (run_dir / "transcript.md").read_text(errors="replace")
    text = ARM_HINTS.sub("[tool]", text)
    text = re.sub(r"^# .*\n", "# transcript\n", text, count=1)  # header names the arm
    if len(text) > MAX_CHARS:  # keep the start (plan) and the end (follow-ups)
        text = text[: MAX_CHARS // 2] + "\n\n[... middle of transcript omitted for length ...]\n\n" + text[-MAX_CHARS // 2:]
    return text


def judge_one(run_dir: Path) -> dict:
    task_id = run_dir.name.rsplit("-", 1)[0]
    task = TASKS[task_id]
    body = PROMPT.replace("<checks from tasks.json>", "\n".join(f"- {c}" for c in task["checks"])) \
                 .replace("<transcript>", "(attached file)")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(blinded(run_dir))
        tpath = f.name
    cmd = ["pi", "-p", "--no-session", "--no-tools", "--no-context-files", "--no-skills", "-ne", "-e", str(BRIDGE),
           "--model", task["judge"], "--thinking", "medium", f"@{tpath}", body + "\nReturn only the JSON."]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    Path(tpath).unlink(missing_ok=True)
    raw = r.stdout
    m = re.search(r"\{[\s\S]*\}", raw)
    try:
        verdict = json.loads(m.group(0)) if m else None
    except ValueError:
        verdict = None
    out = {"run": run_dir.name, "task": task_id, "arm": run_dir.name.rsplit("-", 1)[1], "agent": task["model"],
           "judge": task["judge"], "verdict": verdict, "raw": None if verdict else raw[-2000:],
           "auto": auto(task_id, str(run_dir / "transcript.md"))}
    (run_dir / "verdict.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def summarise() -> str:
    rows, lows = [], []
    for v in sorted(RUNS.glob("*/verdict.json")):
        d = json.loads(v.read_text())
        checks = (d.get("verdict") or {}).get("checks") or []
        judged = sum(1 for c in checks if c.get("pass"))
        lows += [f"{d['run']}: {c.get('check')} -> {c.get('pass')} ({c.get('reason')})" for c in checks if c.get("confidence") == "low"]
        head = (RUNS / d["run"] / "transcript.md").read_text().splitlines()[1]
        fpath = RUNS / d["run"] / "facts.json"
        f = json.loads(fpath.read_text()) if fpath.exists() else {}
        facts = f"{f.get('correct', 0)}/{f.get('correct', 0) + f.get('wrong', 0)} ({f.get('unverifiable', 0)} unchecked)" if f else "-"
        rows.append((d["task"], d["arm"], d["agent"], f"{judged}/{len(checks)}", f"{d['auto']['passed']}/{d['auto']['of']}", facts,
                     head.replace("tool calls: ", "").replace(" | tokens in/out: ", " · "),
                     "; ".join((d.get("verdict") or {}).get("over_correction") or []) or "-"))
    lines = ["| task | arm | agent | judged checks | scripted checks | facts correct | tool calls · tokens in/out | over-correction |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {' | '.join(r)} |" for r in rows]
    if lows:
        lines += ["", "## Low-confidence judgements (human spot check)", *[f"- {l}" for l in lows]]
    out = "\n".join(lines)
    (HERE / "runs" / "RESULTS.md").write_text(out + "\n")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--runs", default="", help="comma list of run names to (re)judge")
    a = ap.parse_args()
    dirs = [d for d in RUNS.glob("*-*") if (d / "transcript.md").exists() and (a.redo or not (d / "verdict.json").exists())]
    if a.runs:
        dirs = [d for d in RUNS.glob("*-*") if d.name in a.runs.split(",") and (d / "transcript.md").exists()]
    random.shuffle(dirs)  # judge order doesn't follow arm order
    for d in dirs:
        r = judge_one(d)
        print(r["run"], "judged" if r["verdict"] else "JUDGE OUTPUT NOT JSON", flush=True)
    print(summarise())


if __name__ == "__main__":
    main()
