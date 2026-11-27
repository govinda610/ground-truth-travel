"""Score the mechanical ('auto') checks of an eval run from its transcript, and strip the arm label for blind judging.

    python3 -I evals/score.py auto  <task_id> <transcript.txt|.jsonl>
    python3 -I evals/score.py blind <transcript> > blinded.txt
Transcripts: any text or JSONL export of the session (tool calls included).
"""
import json
import re
import sys
from pathlib import Path

TASKS = {t["id"]: t for t in json.loads((Path(__file__).parent / "tasks.json").read_text())["tasks"]}
ARM_HINTS = re.compile(r"ground-truth-travel|SKILL\.md|/skill:[\w-]+|skills?/ground-truth", re.I)


def auto(task_id: str, path: str) -> dict:
    text = Path(path).read_text(errors="replace")
    rows = [{"check": c["check"], "pass": bool(re.search(c["pattern"], text, re.I))} for c in TASKS[task_id]["auto_checks"]]
    return {"task": task_id, "auto": rows, "passed": sum(r["pass"] for r in rows), "of": len(rows)}


def blind(path: str) -> str:
    """Hide which arm produced the transcript (the gtt commands themselves stay: they are the behaviour being judged)."""
    return ARM_HINTS.sub("[tool]", Path(path).read_text(errors="replace"))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "auto":
        print(json.dumps(auto(sys.argv[2], sys.argv[3]), indent=1))
    elif mode == "blind":
        sys.stdout.write(blind(sys.argv[2]))
    else:
        sys.exit("usage: score.py auto <task> <file> | blind <file>")
