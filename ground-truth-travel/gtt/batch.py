"""Run several gtt commands in one call (fewer agent tool calls, less context): a JSON list of argument lists in,
a list of results out. Commands run one after another; one failing doesn't stop the rest."""
from __future__ import annotations

import json
import sys

from .util import GttError, load_json_file


def batch(spec: str) -> dict:
    if spec == "-":
        items = json.loads(sys.stdin.read())
    elif spec.strip().startswith("["):
        items = json.loads(spec)
    else:
        items = load_json_file(spec)
    if not isinstance(items, list) or not all(isinstance(i, list) for i in items):
        raise GttError('batch takes a JSON list of argument lists, e.g. [["verify","X"],["route","A","B"]]', code="bad_input")
    from .cli import run_args
    out = []
    for args in items[:30]:
        if args[:1] in (["batch"], ["mcp"]):
            out.append({"args": args, "ok": False, "error": "not allowed inside batch"})
            continue
        out.append({"args": args, **run_args([str(a) for a in args])})
    return {"ok": all(r.get("ok") for r in out), "results": out}


def register(sub) -> None:
    p = sub.add_parser("batch", help='several commands in one call: gtt batch \'[["verify","X"],["route","A","B"]]\'')
    p.add_argument("spec", help="JSON list of argument lists, a file, or - for stdin")
    p.set_defaults(fn=lambda a: batch(a.spec))
