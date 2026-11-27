"""Use the user's own running Chrome (their logins and cookies) as a last-resort fetcher, through the DevTools protocol.

Needs Chrome with remote debugging allowed: open chrome://inspect/#remote-debugging and turn it on (Chrome 144+), or
start Chrome with --remote-debugging-port=9222. gtt opens a background tab, reads, and closes it. It never clicks,
types, logs in, books or pays. Standard library only (a minimal WebSocket client).
"""
from __future__ import annotations

import atexit
import base64
import itertools
import json
import os
import socket
import struct
import time
import urllib.parse
from pathlib import Path

from .fetch import analyse_html
from .util import GttError, http

PROFILES = ["~/Library/Application Support/Google/Chrome", "~/.config/google-chrome", "~/.config/chromium",
            "~/Library/Application Support/Chromium", "~/AppData/Local/Google/Chrome/User Data",
            "~/Library/Application Support/BraveSoftware/Brave-Browser", "~/Library/Application Support/Microsoft Edge"]


_SHARED = {}


def ws_url() -> str:
    if os.environ.get("GTT_CDP_WS"):
        return os.environ["GTT_CDP_WS"]
    for base in PROFILES:
        f = Path(base).expanduser() / "DevToolsActivePort"
        if f.exists():
            lines = f.read_text().splitlines()
            if len(lines) >= 2:
                return f"ws://127.0.0.1:{lines[0].strip()}{lines[1].strip()}"
    for port in (9222, 9223):
        try:
            status, raw, _ = http(f"http://127.0.0.1:{port}/json/version", timeout=2)
            if status == 200:
                return json.loads(raw)["webSocketDebuggerUrl"]
        except (GttError, ValueError, KeyError):
            pass
    raise GttError("no Chrome with remote debugging found",
                   "ask the user to open chrome://inspect/#remote-debugging and enable it (Chrome 144+), or start Chrome "
                   "with --remote-debugging-port=9222; then retry", "no_browser")


class WS:
    """Just enough RFC 6455 for CDP: masked client frames, text messages, fragmentation, ping/pong."""

    def __init__(self, url: str, timeout: float = 30):
        u = urllib.parse.urlsplit(url)
        self.sock = socket.create_connection((u.hostname, u.port or 80), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {u.path or '/'} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise GttError(f"Chrome refused the DevTools connection: {head[:120]!r}",
                           "click 'Allow' in Chrome's remote debugging prompt, then retry", "no_browser")
        self.buf = head.split(b"\r\n\r\n", 1)[1]

    def send(self, obj: dict) -> None:
        data = json.dumps(obj).encode()
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        self.sock.sendall(bytes(hdr) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise GttError("Chrome closed the DevTools connection", code="no_browser")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self) -> dict:
        parts = []
        while True:
            b1, b2 = self._read(2)
            fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            payload = self._read(n)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if op == 9:  # ping
                self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if op == 8:
                raise GttError("Chrome closed the DevTools connection", code="no_browser")
            parts.append(payload)
            if fin:
                return json.loads(b"".join(parts))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class CDP:
    """One background tab in the user's Chrome; closed on exit."""

    def __init__(self, timeout: float = 45):
        self.ws = WS(ws_url(), timeout=timeout)
        self.ids = itertools.count(1)
        self.session = None
        self.target = None

    def call(self, method: str, params: dict | None = None, session: bool = True, timeout: float = 45) -> dict:
        mid = next(self.ids)
        msg = {"id": mid, "method": method, "params": params or {}}
        if session and self.session:
            msg["sessionId"] = self.session
        self.ws.send(msg)
        end = time.time() + timeout
        while time.time() < end:
            m = self.ws.recv()
            if m.get("id") == mid:
                if "error" in m:
                    raise GttError(f"Chrome: {m['error'].get('message')}", code="browser")
                return m.get("result", {})
        raise GttError(f"Chrome did not answer {method}", code="timeout")

    def __enter__(self):
        self.target = self.call("Target.createTarget", {"url": "about:blank", "background": True}, session=False)["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": self.target, "flatten": True}, session=False)["sessionId"]
        return self

    def __exit__(self, *exc):
        try:
            if self.target:
                self.call("Target.closeTarget", {"targetId": self.target}, session=False, timeout=10)
        except GttError:
            pass
        self.ws.close()

    def goto(self, url: str, wait: float = 4.0) -> None:
        self.call("Page.navigate", {"url": url})
        end = time.time() + max(wait, 1)
        while time.time() < end:
            time.sleep(0.5)
            state = self.eval("document.readyState")
            if state == "complete" and time.time() > end - max(wait - 1.5, 0):
                break

    def eval(self, expr: str, timeout: float = 45):
        r = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, timeout=timeout)
        if r.get("exceptionDetails"):
            raise GttError(f"page script failed: {r['exceptionDetails'].get('text')}", code="browser")
        return (r.get("result") or {}).get("value")


def _origin(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return f"{u.scheme}://{u.netloc}/"


class _Session:
    """One DevTools connection and one background tab reused for a whole process, so Chrome asks the user once."""

    def __init__(self):
        self.tab = None

    def __enter__(self):
        if _SHARED.get("tab") is None:
            _SHARED["tab"] = CDP().__enter__()
        return _SHARED["tab"]

    def __exit__(self, *exc):
        pass  # closed at process exit


atexit.register(lambda: _SHARED["tab"].__exit__() if _SHARED.get("tab") else None)


def browser_fetch(url: str, origin: str | None = None, method: str = "GET", body: str | None = None,
                  headers: dict | None = None, max_chars: int = 200_000) -> dict:
    """fetch() from inside a tab on the site's origin, so the user's cookies and the site's own headers apply."""
    with _Session() as tab:
        tab.goto(origin or _origin(url), wait=4)
        opts = {"method": method, "credentials": "include", "headers": headers or {}}
        if body is not None:
            opts["body"] = body
        js = (f"(async()=>{{const r=await fetch({json.dumps(url)},{json.dumps(opts)});const t=await r.text();"
              f"return {{status:r.status,type:r.headers.get('content-type')||'',text:t.slice(0,{int(max_chars)})}}}})()")
        out = tab.eval(js, timeout=60)
    return {"ok": out["status"] < 400, "status": out["status"], "content_type": out["type"], "text": out["text"],
            "via": "user's Chrome"}


def browser_page(url: str, wait: float = 6.0, max_chars: int = 4000, scroll: int = 0) -> dict:
    """Render a page in the user's Chrome and return the visible text (for sites that build pages in JavaScript)."""
    with _Session() as tab:
        tab.goto(url, wait=wait)
        for _ in range(max(0, scroll)):
            tab.eval("window.scrollBy(0, document.body.scrollHeight)")
            time.sleep(1.5)
        html = tab.eval("document.documentElement.outerHTML")
        final = tab.eval("location.href")
    a = analyse_html(html or "", final)
    return {"ok": True, "url": url, "final_url": final, "title": a["title"], "text": a["text"][:max_chars],
            "truncated": len(a["text"]) > max_chars, "manipulative": a["manipulative"], "injection_flags": a["injection_flags"],
            "via": "user's Chrome", "html_chars": len(html or "")}


def register(sub) -> None:
    p = sub.add_parser("browser", help="last resort: read pages/APIs through the user's own logged-in Chrome")
    ps = p.add_subparsers(dest="action", required=True)
    f = ps.add_parser("fetch", help="fetch a URL (API or page) from inside a tab on its site, with the user's session")
    f.add_argument("url")
    f.add_argument("--origin", help="page to open first (default: the URL's site root)")
    f.add_argument("--max-chars", type=int, default=20000)
    f.set_defaults(fn=lambda a: browser_fetch(a.url, a.origin, max_chars=a.max_chars))
    g = ps.add_parser("page", help="render a page and return its visible text")
    g.add_argument("url")
    g.add_argument("--wait", type=float, default=6)
    g.add_argument("--scroll", type=int, default=0)
    g.add_argument("--max-chars", type=int, default=4000)
    g.set_defaults(fn=lambda a: browser_page(a.url, a.wait, a.max_chars, a.scroll))
    s = ps.add_parser("status", help="is a debuggable Chrome reachable?")
    s.set_defaults(fn=lambda a: {"ok": True, "ws": ws_url().split("/devtools")[0], "how": "user's Chrome via DevTools"})
