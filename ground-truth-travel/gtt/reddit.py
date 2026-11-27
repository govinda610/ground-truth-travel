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


STOP = {"the", "of", "in", "at", "on", "a", "an", "and", "or", "to", "vs", "trip", "travel", "visit", "visiting", "tour",
        "tourism", "place", "places", "guide", "tips", "help", "plan", "planning", "itinerary", "india", "best", "good"}


def _keywords(place: str) -> list[str]:
    """Arctic Shift times out on multi-word/phrase searches; single keywords work. Query each, rank locally."""
    words = [w for w in re.findall(r"[\w']+", place) if w.lower() not in STOP and len(w) > 2]
    if words:
        return list(dict.fromkeys(words))[:4]
    # every word was a stopword: use the longest words rather than the whole phrase (phrases time out upstream)
    return sorted(set(re.findall(r"[\w']+", place)), key=len, reverse=True)[:1]


def _get(path: str, params: dict) -> list:
    for attempt in range(4):
        throttle("arctic", 2.0)
        try:
            res = http_json(f"{API}/{path}?{qs(params)}", timeout=45)
        except GttError as e:
            if attempt == 3:
                raise
            if "422" in e.code or "429" in e.code or "timeout" in e.message.lower():
                time.sleep(3 * (attempt + 1))
                continue
            raise
        if res.get("error"):
            if "slow down" in str(res["error"]).lower() and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            raise GttError(f"Arctic Shift: {res['error']}", "narrow the query (one place name) or retry in a minute", "upstream")
        return res.get("data") or []
    return []


def search(place: str, subreddits: list[str] | None = None, region: str = "IN", downside: bool = False,
           after: str | None = None, limit: int = 15) -> dict:
    subs = subreddits or DEFAULT_SUBS.get(region.upper(), DEFAULT_SUBS["*"])
    posts, errors, seen = [], [], set()
    for sub in subs:
        for kw in _keywords(place):
            try:
                rows = _get("posts/search", {"subreddit": sub, "title": kw, "limit": 100, "after": after,
                                             "fields": "id,title,selftext,created_utc,subreddit"})
            except GttError as e:
                errors.append(f"r/{sub} '{kw}': {e.message}")
                continue
            for r in rows:
                if r.get("id") not in seen:
                    seen.add(r.get("id"))
                    posts.append(r)
    out = []
    kws = [k.lower() for k in _keywords(place)]
    for p in posts:
        body = (p.get("selftext") or "").replace("\n", " ")
        if body.strip() in ("[removed]", "[deleted]"):
            body = ""
        text = f"{p.get('title', '')} {body}"
        title = p.get("title", "").lower()
        if sum(k in title for k in kws) < min(2, len(kws)):
            continue  # want posts about the place, not one loose keyword
        down = len(DOWNSIDES.findall(text))
        verdict = bool(VERDICT.search(text))
        if downside and not (down or verdict):
            continue
        created = dt.datetime.fromtimestamp(p.get("created_utc", 0), dt.timezone.utc).date()
        out.append({"id": p["id"], "subreddit": p.get("subreddit"), "date": created.isoformat(), "title": p.get("title"),
                    "excerpt": body[:240], "downside_words": down, "verdict_language": verdict,
                    "url": f"https://www.reddit.com/r/{p.get('subreddit')}/comments/{p['id']}/"})
    out.sort(key=lambda x: (-(x["downside_words"] > 0 or x["verdict_language"]), -int(x["date"].replace("-", ""))))
    return {"ok": bool(out), "source": "arctic-shift (Reddit archive), one keyword per query", "query": place, "keywords": kws,
            "subreddits": subs, "posts": out[:limit], "errors": errors[:4],
            "next": "read promising threads with `gtt reddit comments <id>`; if nothing, use the host's web search with site:reddit.com"}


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
