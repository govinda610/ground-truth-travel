"""What can this environment do? Run first. Reports capabilities and the exact setup step for each missing one."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from .util import CONFIG_DIR, GttError, http


def _which(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n) or (str(Path(f"~/.local/bin/{n}").expanduser()) if Path(f"~/.local/bin/{n}").expanduser().exists() else None)
        if p:
            return p
    return None


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def _host() -> str:
    env = os.environ
    if env.get("PI_CODING_AGENT"):
        return "pi"
    if env.get("CLAUDECODE") or env.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    if any(k.startswith("CODEX_") for k in env):
        return "codex"
    if any("ANTIGRAVITY" in k or k.startswith("GEMINI_CLI") for k in env):
        return "antigravity/gemini"
    return "unknown"


def _gws_status(path: str) -> str:
    try:
        r = subprocess.run([path, "auth", "status"], capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return "hangs (run: gwscli logging off)"
    out = r.stdout + r.stderr
    if "No logged in user" in out:
        return "needs_login"
    scopes = [s for s in ("gmail.readonly", "calendar.readonly") if s in out]
    return "ready: " + ", ".join(scopes) if scopes else "signed in, no gmail/calendar read scopes"


def doctor(quick: bool = False) -> dict:
    from .places import places_key
    from .routes import routes_key
    caps, setup = {}, []
    caps["python"] = sys.version.split()[0]
    caps["astral (sky)"] = _has_module("astral")
    if not caps["astral (sky)"]:
        setup.append("sky checks: run gtt via bin/gtt (uv adds astral) or `pip install astral`")
    try:
        status, _, _ = http("https://api.open-meteo.com/v1/forecast?latitude=0&longitude=0&current=temperature_2m", timeout=6)
        caps["internet"] = status < 500
    except GttError:
        caps["internet"] = False
        setup.append("no internet from scripts: on Claude desktop/claude.ai the sandbox blocks most sites; use a local agent, "
                     "or let the host's own web tools fetch and pass files to gtt")
    if not routes_key() and not os.environ.get("GTT_ROUTES_KEYCHAIN"):
        for svc in ("pi-maps", "gtt-routes", "google-maps"):  # well-known keychain services; nothing is printed
            os.environ["GTT_ROUTES_KEYCHAIN"] = svc
            if routes_key():
                break
            del os.environ["GTT_ROUTES_KEYCHAIN"]
    if not places_key() and routes_key() and not os.environ.get("GTT_PLACES_KEYCHAIN"):
        os.environ["GTT_PLACES_KEYCHAIN"] = os.environ["GTT_ROUTES_KEYCHAIN"]  # one key for both is the common setup
        if not places_key():
            del os.environ["GTT_PLACES_KEYCHAIN"]
    caps["routes"] = "google (keychain)" if routes_key() and os.environ.get("GTT_ROUTES_KEYCHAIN") else ("google" if routes_key() else "osm (free, no traffic)")
    if not routes_key():
        setup.append("better drive times + stop optimisation: create a Google key with Routes API, then "
                     "export GTT_ROUTES_API_KEY=... (or GTT_ROUTES_KEYCHAIN=<keychain service>)")
    caps["places"] = "google (keychain)" if places_key() and os.environ.get("GTT_PLACES_KEYCHAIN") else ("google" if places_key() else "osm (exists only; no status/ratings)")
    if not places_key():
        setup.append("open/closed status and ratings: a Google key with Places API (New) as GTT_PLACES_API_KEY")
    caps["flights (fli)"] = "installed" if _which("fli") else ("via uvx" if _which("uvx") else False)
    caps["youtube (yt-dlp)"] = "installed" if _which("yt-dlp") else ("via uvx" if _which("uvx") else False)
    caps["reddit"] = "arctic-shift" if caps.get("internet") else False
    gws = _which("gwscli")
    caps["mail+calendar (gwscli)"] = _gws_status(gws) if (gws and not quick) else ("installed" if gws else False)
    if not gws:
        setup.append("booking emails/calendar: install Google's gwscli and create an agent-marked OAuth client "
                     "(references/tools-and-setup.md#google-workspace)")
    elif "needs_login" in str(caps["mail+calendar (gwscli)"]):
        setup.append("ask the user to run in their own terminal: gwscli auth login gmail --bundle=readonly && "
                     "gwscli auth login calendar --bundle=readonly")
    caps["exif"] = "exiftool" if _which("exiftool") else ("pillow" if _has_module("PIL") else False)
    caps["c2pa"] = bool(_which("c2patool"))
    caps["review scraper (gosom)"] = "binary" if _which("google-maps-scraper") else ("via docker" if _which("docker") else False)
    if not caps["review scraper (gosom)"]:
        setup.append("full Google review sets for audits: docker run gosom/google-maps-scraper (references/tools-and-setup.md)")
    try:
        from .browser import chrome_binary, _agent_ws
        caps["browser (gtt's own headless Chrome)"] = ("running" if _agent_ws() else "ready (starts on demand)") + f": {Path(chrome_binary()).name}"
    except GttError:
        caps["browser (gtt's own headless Chrome)"] = False
        setup.append("sites with no API: install Google Chrome (or set GTT_CHROME to a Chromium browser)")
    caps["host fetch relay"] = os.environ.get("GTT_FETCH_MCP") or os.environ.get("GTT_FETCH_CMD") or os.environ.get("GTT_FETCH_FILE") or "not set (optional)"
    search = _websearch()
    caps["web search (web-search MCP)"] = search
    if search is False:
        setup.append("web search for agents that have none: ./install.sh --with-websearch (installs govinda610/web-search-mcp)")
    try:
        usage = json.loads((CONFIG_DIR / "usage.json").read_text()).get("month", {})
    except (OSError, ValueError):
        usage = {}
    return {"ok": True, "host": _host(), "capabilities": caps, "setup_next": setup, "paid_api_usage_by_month": usage,
            "rule": "Tell the user what is missing and which recommendations that weakens. Never claim a source you could not open."}


def _websearch() -> str | bool:
    """Is a web-search MCP answering? Either the one gtt borrows, or the host's own (any URL in GTT_SEARCH_MCP)."""
    urls = [u for u in (os.environ.get("GTT_FETCH_MCP"), os.environ.get("GTT_SEARCH_MCP")) if u]
    for u in urls:
        try:
            import json as _json
            req = urllib.request.Request(u, data=_json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                              "clientInfo": {"name": "gtt", "version": "0"}}}).encode(),
                                      headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
            with urllib.request.urlopen(req, timeout=4) as r:
                return f"reachable ({u})"
        except Exception:
            return f"configured but not answering ({u}); start it with: web-search-mcp"
    return False


def _browser() -> str | bool:
    try:
        status, raw, _ = http("http://127.0.0.1:9222/json/version", timeout=2)
        if status == 200:
            return "chrome remote debugging on :9222 (chrome-devtools-mcp can attach)"
    except GttError:
        pass
    if _which("browser-harness"):
        return "browser-harness"
    if _which("npx"):
        return "possible: add chrome-devtools-mcp to the host (references/harnesses.md)"
    return False


def register(sub) -> None:
    p = sub.add_parser("doctor", help="what works here, and the setup step for anything missing (run first)")
    p.add_argument("--quick", action="store_true", help="skip slow checks")
    p.set_defaults(fn=lambda a: doctor(a.quick))
