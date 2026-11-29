"""Run the evals in Pi: each task x {with skill, without}, opening prompt + scripted follow-ups, then make transcripts.

    python3 -I evals/run_evals.py run [--tasks t1-glow,t2-familiar] [--arms skill,base] [--parallel 4]
    python3 -I evals/run_evals.py transcripts      # rebuild transcripts from saved sessions

Both arms: same model, same tools (built-in + MCP + codemode + tool search), no memory extension, no AGENTS.md,
no other skills, an empty working folder. The only difference is --skill <ground-truth-travel>.
If the agent's opening turn ends in questions without a plan, both arms get the same nudge (logged).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
SKILL = Path("~/.agents/skills/ground-truth-travel").expanduser()
BRIDGE = Path("~/.pi/agent/npm/node_modules/pi-claude-bridge").expanduser()
MODELS = {"glm-5.3-flash": "zai/glm-5.3-flash", "claude-sonnet-5-5": "claude-bridge/claude-sonnet-5-5"}
NUDGE = "No more details from us: make reasonable assumptions, state them briefly, and give the full plan now."
TURN_TIMEOUT = 30 * 60


def flags(arm: str) -> list[str]:
    f = ["--no-context-files", "--no-skills", "-ne", "-e", "builtin:mcp", "-e", "builtin:codemode",
         "-e", "builtin:tool-search", "-e", str(BRIDGE), "--thinking", "medium"]
    if arm == "skill":
        f += ["--skill", str(SKILL)]
    return f


SECRETISH = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|_PAT$|^GH_|^GITHUB_)", re.I)


def scrubbed_env() -> dict:
    """The eval agent's environment without API keys/tokens (an agent once printed `env` into its transcript).
    Pi reads its own model credentials from its auth file, so nothing it needs is lost."""
    return {k: v for k, v in os.environ.items() if not SECRETISH.search(k) or k in ("PATH", "MANPATH", "INFOPATH", "FPATH")}


def turn(run_dir: Path, model: str, arm: str, text: str, first: bool, memory: str | None = None) -> tuple[str, float]:
    work, sess = run_dir / "work", run_dir / "session"
    cmd = ["pi", "-p", "--session-dir", str(sess), "--model", model] + flags(arm)
    if memory:  # stands in for the host's own memory, identically in both arms
        cmd += ["--append-system-prompt", memory]
    if not first:
        cmd.append("--continue")
    cmd.append(text)
    # Eval agents must never read or write the user's real memory (an agent without a memory tool went looking).
    if shutil.which("sandbox-exec"):
        mem = Path("~/.pi/memory").expanduser()
        cmd = ["sandbox-exec", "-p", f'(version 1)(allow default)(deny file-read* file-write* (subpath "{mem}"))'] + cmd
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=TURN_TIMEOUT, env=scrubbed_env(), stdin=subprocess.DEVNULL)
        out = r.stdout.strip() + (f"\n[stderr tail] {r.stderr.strip()[-400:]}" if r.returncode else "")
    except subprocess.TimeoutExpired:
        out = f"[turn timed out after {TURN_TIMEOUT}s]"
    return out, time.time() - t0


PLAN_MARKERS = re.compile(r"\bday\s*1\b|\bitinerary\b|\|\s*day\b|^#+ .*(plan|verdict|pick|recommend)", re.I | re.M)


def asks_only(text: str) -> bool:
    """The turn ends by asking the user questions and doesn't yet give a plan or verdict: both arms get the same nudge."""
    questions = sum(1 for l in text.splitlines() if l.strip().rstrip("*").endswith("?"))
    return questions >= 1 and not PLAN_MARKERS.search(text)


def run_one(task: dict, arm: str) -> dict:
    run_dir = RUNS / f"{task['id']}-{arm}"
    (run_dir / "work").mkdir(parents=True, exist_ok=True)
    (run_dir / "session").mkdir(parents=True, exist_ok=True)
    model = MODELS[task["model"]]
    mem = task.get("memory")
    root = HERE.parent
    for f in task.get("files", []):  # planted evidence the user "has in this folder"
        shutil.copy(root / f, run_dir / "work" / Path(f).name)
    log = {"task": task["id"], "arm": arm, "model": model, "turns": []}
    root_s = str(HERE.parent)
    task = json.loads(json.dumps(task).replace("{repo}", root_s))  # fixture paths are stored relative to the repo
    msgs = [task["prompt"]]
    out, secs = turn(run_dir, model, arm, task["prompt"], True, mem)
    log["turns"].append({"user": task["prompt"], "assistant": out, "seconds": round(secs)})
    if asks_only(out):
        out, secs = turn(run_dir, model, arm, NUDGE, False, mem)
        log["turns"].append({"user": NUDGE, "assistant": out, "seconds": round(secs), "nudge": True})
    for fu in task["follow_ups"]:
        out, secs = turn(run_dir, model, arm, fu, False, mem)
        log["turns"].append({"user": fu, "assistant": out, "seconds": round(secs)})
    (run_dir / "turns.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
    transcript(run_dir)
    return {"run": run_dir.name, "turns": len(log["turns"]), "minutes": round(sum(t["seconds"] for t in log["turns"]) / 60, 1)}


def _blocks(content) -> list:
    return [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])


def transcript(run_dir: Path) -> Path:
    """Session JSONL -> readable transcript with every tool call (results truncated) and usage totals."""
    files = sorted((run_dir / "session").rglob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    lines, tools, tokens = [], 0, {"input": 0, "output": 0}
    for f in files:
        for raw in f.read_text(errors="replace").splitlines():
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if e.get("type") != "message":
                continue
            m = e["message"]
            role = m.get("role")
            if role == "user":
                txt = " ".join(b.get("text", "") for b in _blocks(m.get("content")) if b.get("type") == "text")
                lines.append(f"\n### USER\n{txt}")
            elif role == "assistant":
                u = m.get("usage") or {}
                tokens["input"] += int(u.get("input", 0) or 0)
                tokens["output"] += int(u.get("output", 0) or 0)
                for b in _blocks(m.get("content")):
                    if b.get("type") == "text" and b.get("text", "").strip():
                        lines.append(f"\n### ASSISTANT\n{b['text'].strip()}")
                    elif b.get("type") in ("toolCall", "tool_use", "toolUse"):
                        tools += 1
                        args = b.get("arguments") or b.get("input") or {}
                        lines.append(f"\n[tool call] {b.get('name')}: {json.dumps(args, ensure_ascii=False)[:1200]}")
            elif role == "toolResult":
                txt = " ".join(b.get("text", "") for b in _blocks(m.get("content")) if b.get("type") == "text")
                lines.append(f"[tool result{' ERROR' if m.get('isError') else ''}] {txt[:700]}")
    head = f"# {run_dir.name}\ntool calls: {tools} | tokens in/out: {tokens['input']}/{tokens['output']}\n"
    out = run_dir / "transcript.md"
    out.write_text(head + "\n".join(lines))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["run", "transcripts"])
    ap.add_argument("--tasks", default="")
    ap.add_argument("--arms", default="skill,base")
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()
    tasks = json.loads((HERE / "tasks.json").read_text())["tasks"]
    if a.tasks:
        tasks = [t for t in tasks if t["id"] in a.tasks.split(",")]
    if a.mode == "transcripts":
        for d in sorted(RUNS.glob("*-*")):
            if (d / "session").exists():
                print(transcript(d))
        return
    jobs = [(t, arm) for t in tasks for arm in a.arms.split(",")]
    with cf.ThreadPoolExecutor(max_workers=a.parallel) as ex:
        for fut in cf.as_completed([ex.submit(run_one, t, arm) for t, arm in jobs]):
            print(json.dumps(fut.result()), flush=True)


if __name__ == "__main__":
    main()
