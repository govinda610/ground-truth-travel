"""Persistent settings (GTT_* variables) in ~/.config/ground-truth-travel/config.json. Env vars still win."""
from __future__ import annotations

import json

from .util import CONFIG_FILE, GttError

KNOWN = {"GTT_FETCH_MCP": "MCP server URL whose fetch tool gtt uses when a site blocks it",
         "GTT_FETCH_MCP_TOOL": "tool name on that server (default fetch_page)",
         "GTT_ROUTES_KEYCHAIN": "macOS keychain service holding the Google key for Routes",
         "GTT_PLACES_KEYCHAIN": "macOS keychain service holding the Google key for Places",
         "GTT_CHROME": "path to a Chromium-based browser", "GTT_CHROME_PORT": "port for gtt's Chrome (default 9333)",
         "GTT_BROWSER": "agent (default, own headless profile) or user (your Chrome; it will prompt)"}


def _read() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return {"env": {}}


def get() -> dict:
    return {"ok": True, "file": str(CONFIG_FILE), "env": _read().get("env", {}), "known": KNOWN,
            "note": "Keys are never stored here: point to a keychain item instead."}


def set_(key: str, value: str | None) -> dict:
    key = key.upper() if key.upper().startswith("GTT_") else "GTT_" + key.upper()
    if any(w in key for w in ("API_KEY", "SECRET", "TOKEN", "PASSWORD")):
        raise GttError("secrets don't go in config.json", "store them in the keychain and set GTT_*_KEYCHAIN", "bad_input")
    cfg = _read()
    env = cfg.setdefault("env", {})
    if value is None:
        env.pop(key, None)
    else:
        env[key] = value
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=1))
    return {"ok": True, "env": env}


def register(sub) -> None:
    p = sub.add_parser("config", help="persistent gtt settings (e.g. fetch_mcp, routes_keychain)")
    ps = p.add_subparsers(dest="action", required=True)
    ps.add_parser("get").set_defaults(fn=lambda a: get())
    s = ps.add_parser("set")
    s.add_argument("key")
    s.add_argument("value")
    s.set_defaults(fn=lambda a: set_(a.key, a.value))
    u = ps.add_parser("unset")
    u.add_argument("key")
    u.set_defaults(fn=lambda a: set_(a.key, None))
