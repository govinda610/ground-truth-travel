"""First-hand Reddit posts and comments through the Arctic Shift archive (Reddit's own JSON now refuses anonymous use).

Arctic Shift mirrors Reddit with a short lag; scores and comment counts are snapshots from ingest time, so rank by
content, not votes. Pace requests: it answers "slow down" when hit quickly.
"""
from __future__ import annotations

import datetime as dt
import re
import time

from .fetch import DOWNSIDES
from .util import GttError, http_json, qs, throttle

API = "https://arctic-shift.photon-reddit.com/api"
DEFAULT_SUBS = {"IN": ["IndiaTravel", "india", "travel", "solotravel"], "*": ["travel", "solotravel", "TravelHacks"]}
VERDICT = re.compile(r"\b(?:worth it|not worth|overrated|underrated|skip|vs\.?|versus|regret|disappoint\w*|tourist trap|honest)\b", re.I)


def _get(path: str, params: dict) -> list:
    for attempt in range(3):
        throttle("arctic", 1.5)
        try:
            res = http_json(f"{API}/{path}?{qs(params)}", timeout=40)
        except GttError as e:
            if attempt == 2:
                raise
            if "422" in e.code or "429" in e.code or "timeout" in e.message.lower():
                time.sleep(4 * (attempt + 1))
                continue
            raise
        if res.get("error"):
            if "slow down" in str(res["error"]).lower() and attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise GttError(f"Arctic Shift: {res['error']}", "narrow the query (one place name) or retry in a minute", "upstream")
        return res.get("data") or []
    return []


def search(place: str, subreddits: list[str] | None = None, region: str = "IN", downside: bool = False,
           after: str | None = None, limit: int = 15) -> dict:
    subs = subreddits or DEFAULT_SUBS.get(region.upper(), DEFAULT_SUBS["*"])
    posts, errors = [], []
    for sub in subs:
        try:
            rows = _get("posts/search", {"subreddit": sub, "title": place, "limit": 100, "after": after,
                                         "fields": "id,title,selftext,created_utc,subreddit,author"})
        except GttError as e:
            errors.append(f"r/{sub}: {e.message}")
            continue
        posts += rows
    out = []
    for p in posts:
        body = (p.get("selftext") or "").replace("\n", " ")
        if body.strip() in ("[removed]", "[deleted]"):
            body = ""
        text = f"{p.get('title', '')} {body}"
        down = len(DOWNSIDES.findall(text))
        verdict = bool(VERDICT.search(text))
        if downside and not (down or verdict):
            continue
        created = dt.datetime.fromtimestamp(p.get("created_utc", 0), dt.timezone.utc).date()
        out.append({"id": p["id"], "subreddit": p.get("subreddit"), "date": created.isoformat(), "title": p.get("title"),
                    "excerpt": body[:240], "downside_words": down, "verdict_language": verdict,
                    "url": f"https://www.reddit.com/r/{p.get('subreddit')}/comments/{p['id']}/"})
    out.sort(key=lambda x: (-(x["downside_words"] > 0 or x["verdict_language"]), -int(x["date"].replace("-", ""))))
    return {"ok": True, "source": "arctic-shift (Reddit archive)", "query": place, "subreddits": subs, "posts": out[:limit],
            "errors": errors, "next": "read promising threads with `gtt reddit comments <id>`"}


def comments(post_id: str, limit: int = 40) -> dict:
    pid = post_id if post_id.startswith("t3_") else f"t3_{post_id}"
    rows = _get("comments/search", {"link_id": pid, "limit": min(limit, 100), "fields": "id,body,created_utc,author,parent_id"})
    out = [{"date": dt.datetime.fromtimestamp(c.get("created_utc", 0), dt.timezone.utc).date().isoformat(),
            "top_level": str(c.get("parent_id", "")).startswith("t3_"), "text": (c.get("body") or "")[:500],
            "downside_words": len(DOWNSIDES.findall(c.get("body") or ""))}
           for c in rows if c.get("body") not in ("[deleted]", "[removed]")]
    return {"ok": True, "post": pid, "comments": out,
            "note": "Empty for very recent threads (archive lag) or threads without replies."}


def register(sub) -> None:
    p = sub.add_parser("reddit", help="first-hand Reddit posts/comments about a place (Arctic Shift archive)")
    ps = p.add_subparsers(dest="action", required=True)
    s = ps.add_parser("search")
    s.add_argument("place")
    s.add_argument("--sub", action="append", dest="subs", help="subreddit (repeatable); default by --region")
    s.add_argument("--region", default="IN")
    s.add_argument("--downside", action="store_true", help="only posts with complaints or verdict language")
    s.add_argument("--after", help="YYYY-MM-DD")
    s.add_argument("--limit", type=int, default=15)
    s.set_defaults(fn=lambda a: search(a.place, a.subs, a.region, a.downside, a.after, a.limit))
    c = ps.add_parser("comments")
    c.add_argument("post_id")
    c.add_argument("--limit", type=int, default=40)
    c.set_defaults(fn=lambda a: comments(a.post_id, a.limit))
