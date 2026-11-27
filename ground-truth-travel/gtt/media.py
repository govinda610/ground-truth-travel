"""Flights (Google Flights via `fli`) and YouTube (search, transcripts, comments via `yt-dlp`).

Both tools are installed on demand with uv (`uvx`) when not on PATH. They read public pages, so they can break when
the sites change; when they do, fall back to the agent's web search or the logged-in browser.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from .util import GttError, run


def _tool(binary: str, package: str) -> list[str]:
    if shutil.which(binary):
        return [binary]
    if shutil.which("uvx"):
        return ["uvx", "--quiet", "--from", package, binary]
    raise GttError(f"{binary} not found and uv is not installed", f"install uv, or pipx install {package}", "missing_tool")


# ---------------------------------------------------------------- flights

def flights(origin: str, dest: str, date: str, ret: str | None = None, adults: int = 1, currency: str = "INR",
            stops: str = "ANY", limit: int = 8) -> dict:
    cmd = _tool("fli", "flights") + ["flights", origin.upper(), dest.upper(), date, "--format", "json",
                                     "--currency", currency, "--passengers", str(adults), "--stops", stops]
    if ret:
        cmd += ["--return", ret]
    r = run(cmd, timeout=150)
    try:
        data = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError as e:
        raise GttError(f"fli gave no JSON: {(r.stderr or r.stdout)[-300:]}", "Google Flights may have changed; use the browser fallback", "upstream") from e
    if not data.get("success"):
        raise GttError(f"fli: {(data.get('error') or {}).get('message')}", code="upstream")
    rows = []
    for f in data.get("flights", [])[:limit]:
        legs = f.get("legs", [])
        rows.append({"price": f.get("price"), "currency": f.get("currency"), "stops": f.get("stops"),
                     "hours": round((f.get("duration") or 0) / 60, 1),
                     "depart": legs[0].get("departure_time") if legs else None, "arrive": legs[-1].get("arrival_time") if legs else None,
                     "flights": [f"{l.get('airline', {}).get('code')}{l.get('flight_number')} {l.get('departure_airport', {}).get('code')}"
                                 f"-{l.get('arrival_airport', {}).get('code')}" for l in legs]})
    rows.sort(key=lambda r: r["price"] is None)
    unpriced = sum(1 for r in rows if r["price"] is None)
    return {"ok": True, "source": "Google Flights via fli", "unpriced": unpriced,
            "unpriced_note": "Google showed these itineraries without a fare: check the airline or an OTA" if unpriced else None, "fetched_note": "live fares at fetch time; confirm at checkout",
            "query": data.get("query"), "results": rows, "booking_url": data.get("booking_url")}


# ---------------------------------------------------------------- youtube

def yt_search(query: str, limit: int = 8) -> dict:
    r = run(_tool("yt-dlp", "yt-dlp") + [f"ytsearch{min(limit, 20)}:{query}", "--flat-playlist", "-J", "--no-warnings"], timeout=90)
    try:
        data = json.loads(r.stdout)
    except ValueError as e:
        raise GttError(f"yt-dlp search failed: {r.stderr[-300:]}", code="upstream") from e
    vids = [{"id": e.get("id"), "title": e.get("title"), "channel": e.get("channel") or e.get("uploader"),
             "minutes": round((e.get("duration") or 0) / 60, 1), "views": e.get("view_count"),
             "url": f"https://www.youtube.com/watch?v={e.get('id')}"} for e in data.get("entries", [])]
    return {"ok": True, "query": query, "videos": vids,
            "next": "comments are often more honest than the video: `gtt youtube comments <url>`"}


def _vtt_text(path: Path) -> str:
    lines, last = [], None
    for line in path.read_text(errors="replace").splitlines():
        if "-->" in line or not line.strip() or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        clean = re.sub(r"<[^>]+>", "", line).strip()
        if clean and clean != last:
            lines.append(clean)
            last = clean
    return " ".join(lines)


def yt_transcript(url: str, langs: str = "en.*,hi.*", max_chars: int = 6000) -> dict:
    with tempfile.TemporaryDirectory(prefix="gtt-yt-") as tmp:
        run(_tool("yt-dlp", "yt-dlp") + ["--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", langs,
                                         "--sub-format", "vtt", "-o", f"{tmp}/%(id)s.%(ext)s", "--no-warnings", url], timeout=120)
        files = sorted(Path(tmp).glob("*.vtt"), key=lambda p: ("orig" not in p.name, p.name))
        if not files:
            return {"ok": True, "url": url, "transcript": None, "note": "no captions; use a speech-to-text tool or skip"}
        text = _vtt_text(files[0])
    return {"ok": True, "url": url, "language_file": files[0].name.split(".", 1)[-1], "transcript": text[:max_chars],
            "truncated": len(text) > max_chars}


def yt_comments(url: str, limit: int = 40) -> dict:
    r = run(_tool("yt-dlp", "yt-dlp") + ["--skip-download", "--write-comments", "-J", "--no-warnings", "--extractor-args",
                                         f"youtube:max_comments={limit},all,0,0;comment_sort=top", url], timeout=180)
    try:
        data = json.loads(r.stdout)
    except ValueError as e:
        raise GttError(f"yt-dlp comments failed: {r.stderr[-300:]}", code="upstream") from e
    from .fetch import DOWNSIDES
    com = [{"likes": c.get("like_count"), "text": (c.get("text") or "")[:400], "downside_words": len(DOWNSIDES.findall(c.get("text") or ""))}
           for c in (data.get("comments") or [])[:limit]]
    return {"ok": True, "url": url, "title": data.get("title"), "upload_date": data.get("upload_date"), "comments": com}


def register(sub) -> None:
    f = sub.add_parser("flights", help="Google Flights fares via fli (live)")
    f.add_argument("origin")
    f.add_argument("dest")
    f.add_argument("date")
    f.add_argument("--return", dest="ret")
    f.add_argument("--adults", type=int, default=1)
    f.add_argument("--currency", default="INR")
    f.add_argument("--stops", default="ANY", help="ANY, NON_STOP, ONE_STOP, TWO_PLUS_STOPS")
    f.add_argument("--limit", type=int, default=8)
    f.set_defaults(fn=lambda a: flights(a.origin, a.dest, a.date, a.ret, a.adults, a.currency, a.stops, a.limit))
    y = sub.add_parser("youtube", help="YouTube search, transcripts and comments via yt-dlp")
    ys = y.add_subparsers(dest="action", required=True)
    s = ys.add_parser("search")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=8)
    s.set_defaults(fn=lambda a: yt_search(a.query, a.limit))
    t = ys.add_parser("transcript")
    t.add_argument("url")
    t.add_argument("--langs", default="en.*,hi.*")
    t.add_argument("--max-chars", type=int, default=6000)
    t.set_defaults(fn=lambda a: yt_transcript(a.url, a.langs, a.max_chars))
    c = ys.add_parser("comments")
    c.add_argument("url")
    c.add_argument("--limit", type=int, default=40)
    c.set_defaults(fn=lambda a: yt_comments(a.url, a.limit))
