"""Minimal streamable-HTTP MCP client, so gtt can borrow another MCP server's tools (e.g. a web-search server's
fetch_page, which may escalate through stealth browsers and archives). Standard library only.

Config: GTT_FETCH_MCP=http://127.0.0.1:8765/mcp   (server URL)
        GTT_FETCH_MCP_TOOL=fetch_page            (tool name; default fetch_page)
        GTT_FETCH_MCP_HEADERS='{"Authorization": "Bearer ..."}'   (optional)
"""
from __future__ import annotations

import itertools
import json
import os
import urllib.error
import urllib.request

from .util import GttError

_ids = itertools.count(1)
_sessions: dict[str, str] = {}


def _post(url: str, payload: dict, session: str | None, extra: dict, timeout: float = 120):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-06-18", **extra}
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
            sid = r.headers.get("Mcp-Session-Id")
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        raise GttError(f"MCP server HTTP {e.code}", "check GTT_FETCH_MCP and that the server is running", "upstream") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise GttError(f"MCP server unreachable: {e}", "check GTT_FETCH_MCP and that the server is running", "network") from e
    if "text/event-stream" in ctype:  # take the last data: line that carries a JSON-RPC result
        msgs = [json.loads(l[5:].strip()) for l in body.splitlines() if l.startswith("data:") and l[5:].strip()]
        body_obj = next((m for m in reversed(msgs) if "result" in m or "error" in m), {})
    else:
        body_obj = json.loads(body) if body.strip() else {}
    return body_obj, sid


def call_tool(url: str, tool: str, arguments: dict, timeout: float = 120) -> dict:
    extra = json.loads(os.environ.get("GTT_FETCH_MCP_HEADERS", "{}") or "{}")
    sid = _sessions.get(url)
    if not sid:
        init, sid = _post(url, {"jsonrpc": "2.0", "id": next(_ids), "method": "initialize",
                                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                           "clientInfo": {"name": "ground-truth-travel", "version": "0.2"}}}, None, extra)
        if "error" in init:
            raise GttError(f"MCP initialize failed: {init['error'].get('message')}", code="upstream")
        _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid, extra)
        _sessions[url] = sid or ""
    res, _ = _post(url, {"jsonrpc": "2.0", "id": next(_ids), "method": "tools/call",
                         "params": {"name": tool, "arguments": arguments}}, sid, extra, timeout)
    if "error" in res:
        raise GttError(f"MCP tool {tool} failed: {res['error'].get('message')}", code="upstream")
    result = res.get("result") or {}
    text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
    return {"text": text, "is_error": bool(result.get("isError"))}
