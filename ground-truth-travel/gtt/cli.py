"""`gtt` command line: every command prints one JSON object. Exit 0 when ok, 2 on an error the agent can act on."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys

from . import (__version__, batch, browser, config, fx, calendar as calendar_mod, check, cost, doctor, fetch, hotels, image, media, picker, places, profile, reddit, reviews, routes, sky, trip, watch,
               sources, weather, workspace)
from .util import GttError

MODULES = [doctor, config, batch, fx, sky, calendar_mod, browser, routes, places, weather, fetch, check, cost, profile, reviews, reddit, media, workspace, image, sources, picker, trip, hotels, watch]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gtt", description="ground-truth-travel tools (JSON out)")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for m in MODULES:
        m.register(sub)
    h = sub.add_parser("help", help="list commands")
    h.set_defaults(fn=lambda a: {"ok": True, "commands": {k: v.help for k, v in _choices(sub).items()}})
    mc = sub.add_parser("mcp", help="run as an MCP server over stdio (for desktop apps)")
    mc.set_defaults(fn=None)
    return p


def _choices(sub) -> dict:
    return {a.dest: a for a in sub._choices_actions}


def run_args(argv: list[str]) -> dict:
    """Parse and run without exiting the process (used by the MCP server too)."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            args = build_parser().parse_args(argv)
    except SystemExit as e:
        msg = err.getvalue().strip()
        return {"ok": e.code == 0, "error": "usage" if e.code else None, "message": msg[-1500:]}
    try:
        return args.fn(args)
    except GttError as e:
        return e.to_dict()
    except KeyboardInterrupt:
        raise
    except Exception as e:  # report, don't crash the agent loop
        return {"ok": False, "error": "internal", "message": f"{type(e).__name__}: {e}"}


def main() -> None:
    argv = sys.argv[1:]
    if argv[:1] == ["mcp"]:
        from .mcp_server import serve
        serve()
        return
    if not argv or argv[0] in ("-h", "--help"):
        build_parser().print_help()
        return
    if argv[0] == "--version":
        print(__version__)
        return
    out = run_args(argv)
    pretty = sys.stdout.isatty() or os.environ.get("GTT_PRETTY")
    print(json.dumps(out, ensure_ascii=False, indent=1 if pretty else None, default=str))
    sys.exit(0 if out.get("ok") else 2)
