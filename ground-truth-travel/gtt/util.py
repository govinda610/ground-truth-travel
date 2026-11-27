"""Shared plumbing: HTTP, cache, secrets, spend caps, errors. Standard library only."""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__

UA = f"ground-truth-travel/{__version__} (+https://github.com/govinda610/ground-truth-travel)"
CONFIG_DIR = Path(os.environ.get("GTT_HOME", "~/.config/ground-truth-travel")).expanduser()
CACHE_DIR = Path(os.environ.get("GTT_CACHE", "~/.cache/ground-truth-travel")).expanduser()
CONFIG_FILE = CONFIG_DIR / "config.json"


def _load_config_env() -> None:
    """GTT_* settings from ~/.config/ground-truth-travel/config.json, so they apply in every app and shell.
    Real environment variables win. Only GTT_* keys are read."""
    try:
        cfg = json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return
    for k, v in (cfg.get("env") or {}).items():
        if k.startswith("GTT_") and v not in (None, ""):
            os.environ.setdefault(k, str(v))


_load_config_env()


class GttError(Exception):
    """An error the agent can act on: `hint` says what to do next."""

    def __init__(self, message: str, hint: str | None = None, code: str = "error"):
        super().__init__(message)
        self.message, self.hint, self.code = message, hint, code

    def to_dict(self) -> dict:
        out = {"ok": False, "error": self.code, "message": self.message}
        if self.hint:
            out["hint"] = self.hint
        return out


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso_now() -> str:
    return now_utc().replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- HTTP

def http(url: str, method: str = "GET", body=None, headers: dict | None = None,
         timeout: float = 30, max_bytes: int = 5_000_000) -> tuple[int, bytes, str]:
    """Return (status, body bytes, final url). Never raises on HTTP status; raises GttError on network failure."""
    data = None
    hdrs = {"User-Agent": UA, "Accept-Encoding": "gzip"}
    hdrs.update(headers or {})
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            status, final, enc = resp.status, resp.geturl(), resp.headers.get("Content-Encoding", "")
    except urllib.error.HTTPError as e:
        raw, status, final, enc = e.read(max_bytes + 1), e.code, url, e.headers.get("Content-Encoding", "")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise GttError(f"network error for {host(url)}: {e}", "check the connection or try a fallback source",
                       "network") from e
    if enc == "gzip":
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    return status, raw[:max_bytes], final


def http_json(url: str, method: str = "GET", body=None, headers: dict | None = None, timeout: float = 30):
    status, raw, _ = http(url, method, body, headers, timeout)
    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if status >= 400:
        msg = parsed.get("error", parsed) if isinstance(parsed, dict) else text[:300]
        if isinstance(msg, dict):
            msg = msg.get("message") or json.dumps(msg)[:300]
        raise GttError(f"HTTP {status} from {host(url)}: {msg}", code=f"http_{status}")
    if parsed is None:
        raise GttError(f"non-JSON reply from {host(url)}: {text[:200]}", code="bad_reply")
    return parsed


def host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc


def qs(params: dict) -> str:
    return urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})


_last_call: dict[str, float] = {}


def throttle(name: str, seconds: float) -> None:
    """Space calls to one free service (Nominatim asks for <= 1/s)."""
    wait = _last_call.get(name, 0) + seconds - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call[name] = time.time()


# ---------------------------------------------------------------- cache

def _cache_path(namespace: str, key: str) -> Path:
    digest = hashlib.sha256(key.encode()).hexdigest()[:32]
    return CACHE_DIR / namespace / f"{digest}.json"


def cache_get(namespace: str, key: str, ttl_seconds: float):
    p = _cache_path(namespace, key)
    try:
        if time.time() - p.stat().st_mtime > ttl_seconds:
            return None
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def cache_put(namespace: str, key: str, value) -> Path:
    p = _cache_path(namespace, key)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(p)
    return p


# ---------------------------------------------------------------- secrets

def secret(*env_names: str, keychain_env: str | None = None) -> str | None:
    """First non-empty env var; else a macOS keychain item whose service name is in `keychain_env`."""
    for name in env_names:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    service = os.environ.get(keychain_env or "", "").strip()
    if service and shutil.which("security"):
        r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    return None


# ---------------------------------------------------------------- spend caps

DEFAULT_CAPS = {  # calls per day / per month, set below Google's free monthly allowances
    "routes": (300, 8000),
    "route_matrix_elements": (1000, 8000),
    "places_pro": (150, 4000),
    "places_enterprise": (60, 800),
    "places_atmosphere": (30, 800),
}


def spend(sku: str, units: int = 1) -> None:
    """Count paid calls; refuse before a call would pass the daily or monthly cap."""
    day_cap, month_cap = DEFAULT_CAPS.get(sku, (100, 1000))
    day_cap = int(os.environ.get(f"GTT_CAP_{sku.upper()}_DAY", day_cap))
    month_cap = int(os.environ.get(f"GTT_CAP_{sku.upper()}_MONTH", month_cap))
    path = CONFIG_DIR / "usage.json"
    try:
        usage = json.loads(path.read_text())
    except (OSError, ValueError):
        usage = {}
    today, month = dt.date.today().isoformat(), dt.date.today().isoformat()[:7]
    d = usage.setdefault("day", {}).setdefault(today, {})
    m = usage.setdefault("month", {}).setdefault(month, {})
    if d.get(sku, 0) + units > day_cap or m.get(sku, 0) + units > month_cap:
        raise GttError(f"spend cap reached for {sku} (day {d.get(sku, 0)}/{day_cap}, month {m.get(sku, 0)}/{month_cap})",
                       f"raise GTT_CAP_{sku.upper()}_DAY/_MONTH or use the free fallback (--provider osm)", "cap")
    d[sku] = d.get(sku, 0) + units
    m[sku] = m.get(sku, 0) + units
    usage["day"] = {k: v for k, v in usage["day"].items() if k >= (dt.date.today() - dt.timedelta(days=40)).isoformat()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(usage, indent=1))


def run(cmd: list[str], timeout: float = 120) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise GttError(f"{cmd[0]} is not installed", f"see references/tools-and-setup.md for {cmd[0]}", "missing_tool") from e
    except subprocess.TimeoutExpired as e:
        raise GttError(f"{cmd[0]} timed out after {timeout}s", code="timeout") from e


def parse_date(s: str) -> dt.date:
    try:
        return dt.date.fromisoformat(s[:10])
    except (TypeError, ValueError) as e:
        raise GttError(f"bad date {s!r}; use YYYY-MM-DD", code="bad_input") from e


def load_json_file(path: str):
    try:
        return json.loads(Path(path).expanduser().read_text())
    except OSError as e:
        raise GttError(f"cannot read {path}: {e.strerror}", code="bad_input") from e
    except ValueError as e:
        raise GttError(f"{path} is not valid JSON: {e}", code="bad_input") from e
