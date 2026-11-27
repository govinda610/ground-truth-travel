"""Host fetch relay: let the host app's own fetch tool (web-search MCP, Claude's WebFetch, Antigravity's web fetch)
do the HTTP when the sandbox or network blocks gtt's own requests.

Configuration (any one):
  GTT_FETCH_CMD   a shell command that prints the page HTML on stdout for a URL given as $1
                  e.g. GTT_FETCH_CMD='curl -sL -A Mozilla/5.0 --max-time 30'
  GTT_FETCH_FILE  a file path; the host writes the HTML there and gtt reads it (for agents that fetch as a tool call)
  GTT_FETCH_MCP   an MCP server URL whose fetch tool gtt calls directly (GTT_FETCH_MCP_TOOL, default fetch_page);
                  note: such tools return extracted text, so hidden-text injection checks see less

If neither is set, gtt fetches itself. Either way the same visible-text, injection and marketing analysis runs, and
the page is archived for `gtt cite`.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .util import GttError


def available() -> bool:
    return bool(os.environ.get("GTT_FETCH_CMD") or os.environ.get("GTT_FETCH_FILE") or os.environ.get("GTT_FETCH_MCP"))


def get_html(url: str) -> tuple[str, int] | None:
    """Return (html, status) using the host's fetcher, or None when gtt should fetch itself."""
    cmd = os.environ.get("GTT_FETCH_CMD", "").strip()
    if cmd:
        import shlex
        argv = [a.replace("$1", url) for a in shlex.split(cmd)] or []
        if "$1" not in cmd:
            argv.append(url)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        if r.returncode != 0 or not r.stdout.strip():
            raise GttError(f"host fetcher failed: {(r.stderr or '')[-200:]}", "unset GTT_FETCH_CMD so gtt fetches directly", "upstream")
        return r.stdout, 200
    mcp = os.environ.get("GTT_FETCH_MCP", "").strip()
    if mcp:
        from .mcp_client import call_tool
        tool = os.environ.get("GTT_FETCH_MCP_TOOL", "fetch_page")
        out = call_tool(mcp, tool, {"url": url, "max_chars": 60000})
        if out["is_error"] or not out["text"].strip():
            raise GttError(f"{tool} via MCP returned nothing: {out['text'][:200]}", "unset GTT_FETCH_MCP to fetch directly", "upstream")
        # these tools usually return clean text/markdown, not HTML: wrap it so the analysis still runs
        import html as _h
        text = out["text"]
        if "<html" not in text[:500].lower():
            text = "<html><body><main>" + "".join(f"<p>{_h.escape(l)}</p>" for l in text.split("\n")) + "</main></body></html>"
        return text, 200
    path = os.environ.get("GTT_FETCH_FILE", "").strip()
    if path:
        p = Path(path).expanduser()
        if not p.exists():
            raise GttError(f"GTT_FETCH_FILE {path} does not exist", "have the host fetch the page into that file, then retry", "bad_input")
        return p.read_text(errors="replace"), 200
    return None
