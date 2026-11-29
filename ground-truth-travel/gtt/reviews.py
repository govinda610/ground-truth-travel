"""Review audit for one listing: platform-agnostic, behaviour- and distribution-first.

Text classifiers can't reliably spot fake reviews (LLM-written fakes fool people and models), so the signals here are
the ones fakers find hard to hide: bursts, gaps between verified-stay and open platforms, one-review accounts,
staff-name clusters, near-duplicate texts, and recent decline. The output is evidence to weigh, not a verdict.

Common record: {platform, rating, scale, date, reviewer, reviewer_reviews, text, verified}
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from .util import GttError, load_json_file

VERIFIED = {"booking", "booking.com", "expedia", "hotels.com", "agoda", "makemytrip", "goibibo", "airbnb", "trip.com", "cleartrip"}
COMPLAINTS = {
    "cleanliness": r"dirty|unclean|smell|stink|stain|cockroach|bed ?bugs?|hygien|dust|mou?ldy?|ganda|gandi|gandagi",
    "bathroom": r"bathroom|toilet|washroom|shower|hot water|geyser|drain|flush",
    "noise": r"nois|loud|wedding|party|\bdj\b|music|banquet|shor\b",
    "food": r"\bfood|breakfast|dinner|stale|cold food|taste|tasteless|bland|menu|khana",
    "staff": r"rude|unhelpful|staff|behaviou?r|manager|arrogant|ignored",
    "upkeep": r"broken|\bac\b|air ?con|leak|damp|old|renovat|maintenance|worn|kharab|torn",
    "safety": r"unsafe|theft|stolen|harass|scam|cheat|fraud",
    "value": r"overpriced|expensive|not worth|waste of money|rip ?off|bekar|hidden charge",
    "location": r"far from|remote|hard to find|no road|bad road|isolated",
}
STAFF = re.compile(r"(?i:thanks?(?: you)?(?: so much)? to|special thanks|shout ?out to|kudos to|staff member|manager|mr\.?|ms\.?|mrs\.?|chef|"
                   r"thank you)\s+([A-Z][a-z]{2,})")
NOT_NAMES = {"The", "All", "Our", "You", "Team", "Staff", "Hotel", "Everyone", "Him", "Her", "Them", "God", "Sir", "Madam"}
RELATIVE = re.compile(r"(a|an|\d+)\s+(day|week|month|year)s?\s+ago", re.I)


def _norm(r: dict) -> float:
    scale = float(r.get("scale") or (10 if str(r.get("platform", "")).lower() in ("booking", "booking.com") else 5))
    lo = 1.0
    return max(0.0, min(1.0, (float(r["rating"]) - lo) / (scale - lo)))


def _date(s) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _verified(r: dict) -> bool:
    if r.get("verified") is not None:
        return bool(r["verified"])
    return str(r.get("platform", "")).lower() in VERIFIED


def _shingles(text: str) -> set:
    w = re.findall(r"\w+", text.lower())
    return {" ".join(w[i:i + 3]) for i in range(len(w) - 2)}


def parse_summary(s: str) -> dict:
    """'booking=7.1/10:412' -> platform score summary."""
    m = re.match(r"([\w.]+)=([\d.]+)/([\d.]+)(?::(\d+))?$", s.strip())
    if not m:
        raise GttError(f"bad --summary {s!r}; use platform=score/scale:count, e.g. google=4.6/5:1980", code="bad_input")
    return {"platform": m.group(1), "rating": float(m.group(2)), "scale": float(m.group(3)), "count": int(m.group(4) or 0)}


def audit(records: list[dict], summaries: list[dict] | None = None, priorities: list[str] | None = None,
          today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    recs = [r for r in records if r.get("rating") is not None]
    for r in recs:
        r["_n"] = _norm(r)
        r["_d"] = _date(r.get("date"))
        r["_v"] = _verified(r)
    flags, evidence, risk = [], [], 0

    # per-platform picture, plus score-only summaries
    plat = {}
    for p in sorted({str(r.get("platform", "?")).lower() for r in recs}):
        rs = [r for r in recs if str(r.get("platform", "?")).lower() == p]
        dates = [r["_d"] for r in rs if r["_d"]]
        recent = [r["_n"] for r in rs if r["_d"] and (today - r["_d"]).days <= 365]
        plat[p] = {"n": len(rs), "mean_0to1": round(mean(r["_n"] for r in rs), 3), "verified_stays": rs[0]["_v"],
                   "from": min(dates).isoformat() if dates else None, "to": max(dates).isoformat() if dates else None,
                   "last_12m_mean_0to1": round(mean(recent), 3) if recent else None}
    for s in summaries or []:
        n = (s["rating"] - 1) / (s["scale"] - 1)
        plat.setdefault(s["platform"].lower(), {}).update({"summary_score": f"{s['rating']}/{s['scale']:g}", "summary_count": s["count"],
                                                            "summary_0to1": round(n, 3), "verified_stays": s["platform"].lower() in VERIFIED})

    # verified vs open platforms
    def pmean(v):
        vals = [x.get("summary_0to1", x.get("mean_0to1")) for x in plat.values() if x.get("verified_stays") == v]
        vals = [x for x in vals if x is not None]
        return mean(vals) if vals else None
    ver, opn = pmean(True), pmean(False)
    if ver is not None and opn is not None and opn - ver >= 0.12:
        risk += 25
        flags.append("open_platforms_higher")
        evidence.append(f"open platforms average {opn:.2f} vs verified-stay platforms {ver:.2f} (0-1 scale): "
                        "the pattern seen where owners have an incentive to post fakes")

    top = [r for r in recs if r["_n"] >= 0.85]
    # bursts of top ratings
    dated = sorted((r for r in recs if r["_d"]), key=lambda r: r["_d"])
    if len(dated) >= 10:
        span = max(14, (dated[-1]["_d"] - dated[0]["_d"]).days)
        base = len(dated) / span * 14
        best = None
        for i, r in enumerate(dated):
            win = [x for x in dated[i:] if (x["_d"] - r["_d"]).days < 14]
            tops = sum(1 for x in win if x["_n"] >= 0.85)
            if len(win) >= max(5, 3 * base) and tops / len(win) >= 0.8 and (best is None or len(win) > best[1]):
                best = (r["_d"], len(win), tops)
        if best:
            risk += 30
            flags.append("burst")
            evidence.append(f"{best[1]} reviews ({best[2]} top-rated) in the 14 days from {best[0]}; normal rate is about {base:.1f}")

    # one-review accounts among top ratings
    known = [r for r in top if r.get("reviewer_reviews") is not None]
    if len(known) >= 8:
        share = sum(1 for r in known if int(r["reviewer_reviews"]) <= 1) / len(known)
        if share >= 0.4:
            risk += 15
            flags.append("one_review_accounts")
            evidence.append(f"{share:.0%} of top ratings come from accounts with a single review")

    # staff name-dropping
    names = Counter()
    for r in top:
        names.update({n for n in STAFF.findall(r.get("text") or "") if n not in NOT_NAMES})
    named = [(n, c) for n, c in names.most_common(3) if c >= 3 and c >= 0.1 * max(1, len(top))]
    if named:
        risk += 15
        flags.append("staff_name_cluster")
        evidence.append("top reviews keep naming the same staff: " + ", ".join(f"{n} ({c})" for n, c in named)
                        + " - usually reviews the hotel asked for")

    # near-duplicate texts
    texts = [(r, _shingles(r.get("text") or "")) for r in recs[:600] if len((r.get("text") or "").split()) >= 12]
    dup = 0
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i][1], texts[j][1]
            if a and b and len(a & b) / len(a | b) >= 0.6:
                dup += 1
    if dup:
        risk += 10
        flags.append("near_duplicates")
        evidence.append(f"{dup} pair(s) of near-identical review texts")

    short = [r for r in top if len((r.get("text") or "").split()) < 8]
    if len(top) >= 10 and len(short) / len(top) >= 0.5:
        risk += 10
        flags.append("short_generic_praise")
        evidence.append(f"{len(short)} of {len(top)} top ratings are under 8 words")

    # recent decline (a quality signal, not a fake signal)
    trend = None
    r90 = [r["_n"] for r in recs if r["_d"] and (today - r["_d"]).days <= 120]
    older = [r["_n"] for r in recs if r["_d"] and (today - r["_d"]).days > 120]
    if len(r90) >= 5 and older:
        trend = round(mean(r90) - mean(older), 3)
        if trend <= -0.1:
            flags.append("recent_decline")
            evidence.append(f"last 4 months average {mean(r90):.2f} vs {mean(older):.2f} before (0-1 scale)")

    # recurring complaints in recent low ratings, ordered by the party's priorities
    low = [r for r in recs if r["_n"] <= 0.5 and (not r["_d"] or (today - r["_d"]).days <= 730)]
    complaints = []
    for cat, pat in COMPLAINTS.items():
        hits = [r for r in low if re.search(pat, r.get("text") or "", re.I)]
        if hits:
            ex = sorted(hits, key=lambda r: r["_d"] or dt.date.min, reverse=True)[0]
            complaints.append({"topic": cat, "reviews": len(hits), "newest_example": (ex.get("text") or "")[:160],
                               "date": ex.get("date")})
    pri = [p.lower() for p in priorities or []]
    complaints.sort(key=lambda c: (c["topic"] not in pri, -c["reviews"]))

    trusted = [r["_n"] for r in recs if (r["_v"] or (r.get("reviewer_reviews") or 0) >= 3)
               and r["_d"] and (today - r["_d"]).days <= 365]
    adjusted = round(1 + mean(trusted) * 4, 2) if len(trusted) >= 5 else None
    risk = min(risk, 100)
    return {"ok": True, "reviews": len(recs), "platforms": plat,
            "risk": {"score": risk, "level": "high" if risk >= 50 else "medium" if risk >= 25 else "low"},
            "flags": flags, "evidence": evidence, "trend_0to1": trend, "complaints": complaints[:6],
            "adjusted_rating_5": adjusted,
            "adjusted_note": "from verified-stay platforms or reviewers with 3+ reviews, last 12 months" if adjusted
            else "too few trusted, dated reviews to adjust",
            "reminder": "Evidence, not a verdict: weigh with recent first-hand posts and live photos."}


def _when(s, scraped: dt.date) -> str | None:
    if not s:
        return None
    d = _date(s)
    if d:
        return d.isoformat()
    m = RELATIVE.search(str(s))
    if not m:
        return None
    n = 1 if m.group(1).lower() in ("a", "an") else int(m.group(1))
    days = {"day": 1, "week": 7, "month": 30, "year": 365}[m.group(2).lower()] * n
    return (scraped - dt.timedelta(days=days)).isoformat()


def import_gosom(path: str, scraped: str | None = None) -> dict:
    """gosom/google-maps-scraper -json output (JSON Lines, one business per line) -> common records per business."""
    when = _date(scraped) or dt.date.today()
    out = []
    for line in Path(path).expanduser().read_text().splitlines():
        if not line.strip():
            continue
        b = json.loads(line)
        revs = []
        for r in (b.get("user_reviews") or []) + (b.get("user_reviews_extended") or []):
            g = {k.lower(): v for k, v in r.items()}
            rating = g.get("rating")
            if rating is None:
                continue
            revs.append({"platform": "google", "rating": float(rating), "scale": 5, "date": _when(g.get("when") or g.get("date"), when),
                         "reviewer": g.get("name"), "text": g.get("description") or g.get("text") or "", "verified": False})
        out.append({"name": b.get("title"), "place_id": b.get("place_id"), "status": b.get("status"),
                    "rating": b.get("review_rating"), "review_count": b.get("review_count"),
                    "per_rating": b.get("reviews_per_rating"), "reviews": revs})
    return {"ok": True, "businesses": out}


def load_records(path: str) -> list[dict]:
    p = Path(path).expanduser()
    if p.suffix.lower() == ".csv":
        with p.open(newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            for k in ("rating", "scale"):
                if r.get(k):
                    r[k] = float(r[k])
            if r.get("reviewer_reviews"):
                r["reviewer_reviews"] = int(float(r["reviewer_reviews"]))
            if r.get("verified") not in (None, ""):
                r["verified"] = str(r["verified"]).lower() in ("1", "true", "yes")
            else:
                r.pop("verified", None)
        return rows
    data = load_json_file(path)
    if isinstance(data, dict) and "businesses" in data:
        return [r for b in data["businesses"] for r in b["reviews"]]
    return data.get("reviews", data) if isinstance(data, dict) else data


def register(sub) -> None:
    p = sub.add_parser("reviews", help="audit a listing's reviews (bursts, platform gaps, staff names, complaints)")
    ps = p.add_subparsers(dest="action", required=True)
    a = ps.add_parser("audit")
    a.add_argument("file", nargs="?", help="reviews as JSON list or CSV in the common record shape")
    a.add_argument("--summary", action="append", default=[], help="platform=score/scale:count, e.g. booking=7.1/10:412")
    a.add_argument("--priorities", default="", help="comma list, e.g. cleanliness,bathroom,food")
    a.set_defaults(fn=lambda x: audit(load_records(x.file) if x.file else [], [parse_summary(s) for s in x.summary],
                                      [s for s in x.priorities.split(",") if s]))
    f = ps.add_parser("fetch", help="newest + lowest-scored verified-stay reviews and score distribution (Booking.com)")
    f.add_argument("hotel", nargs="?")
    f.add_argument("--place", help="town, to find the property")
    f.add_argument("--url", help="Booking.com property URL (skips the search)")
    f.add_argument("--checkin", help="YYYY-MM-DD, used only to search")
    f.add_argument("--priorities", default="", help="comma list, e.g. cleanliness,bathroom")
    f.set_defaults(fn=lambda x: fetch(x.hotel, x.place, x.url, x.checkin, [s for s in x.priorities.split(",") if s]))
    g = ps.add_parser("import-gosom", help="convert google-maps-scraper -json output to common records")
    g.add_argument("file")
    g.add_argument("--scraped", help="date the scrape ran (for '2 months ago' dates)")
    g.set_defaults(fn=lambda x: import_gosom(x.file, x.scraped))


# ---------------------------------------------------------------- live review fetch (Booking.com, verified stays)

_READ = ("JSON.stringify([...document.querySelectorAll('[data-testid=review-card]')].map(c=>{const g=s=>{const e=c.querySelector("
         "'[data-testid='+s+']');return e?e.textContent.replace(/\\s+/g,' ').trim():null};return {date:g('review-date'),"
         "stay:g('review-stay-date'),who:g('review-traveler-type'),score:g('review-score'),title:g('review-title'),"
         "liked:g('review-positive-text'),disliked:g('review-negative-text')}}))")
_SORT = ("(v=>{const s=document.querySelector('select[name=reviewListSorters]');if(!s)return null;const set=Object."
         "getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;set.call(s,v);s.dispatchEvent(new Event('change',"
         "{bubbles:true}));return s.value})")
_HIST = ("JSON.stringify([...((document.querySelector('select[name=scoreRange]')||{}).options||[])].map(o=>o.text.trim()))")


def _clean_card(r: dict) -> dict:
    score = re.search(r"(\d+(?:\.\d)?)", r.get("score") or "")
    d = re.search(r"(\d{1,2} \w+ \d{4})", r.get("date") or "")
    date = None
    if d:
        try:
            date = dt.datetime.strptime(d.group(1), "%d %B %Y").date().isoformat()
        except ValueError:
            pass
    return {"date": date, "score_10": float(score.group(1)) if score else None, "who": r.get("who"),
            "title": (r.get("title") or "")[:120], "liked": (r.get("liked") or "")[:240], "disliked": (r.get("disliked") or "")[:300]}


def fetch_booking(url: str) -> dict:
    """Newest and lowest-scored reviews plus the score distribution from a Booking.com property page (verified stays)."""
    import time
    from .browser import _Session
    page = url.split("?")[0].split("#")[0]
    with _Session() as t:
        t.goto(page, wait=9)
        if not t.eval("!!document.querySelector('[data-testid=fr-read-all-reviews]')"):
            raise GttError("no reviews panel on that page", "check the URL is a Booking.com property page", "not_found")
        t.eval("document.querySelector('[data-testid=fr-read-all-reviews]').click()")
        time.sleep(5)
        hist = json.loads(t.eval(_HIST) or "[]")
        out = {}
        for key, sort in (("newest", "NEWEST_FIRST"), ("lowest", "SCORE_ASC")):
            t.eval(_SORT + f"('{sort}')")
            time.sleep(5)
            out[key] = [_clean_card(r) for r in json.loads(t.eval(_READ) or "[]")]
        title = t.eval("document.title")
    dist = {}
    for h in hist:
        m = re.match(r"(.+?)\s*\((\d+)\)$", h)
        if m:
            dist[m.group(1).strip()] = int(m.group(2))
    return {"url": page, "property": title.split(",")[0][:80], "distribution": dist, **out}


def fetch(hotel: str | None = None, place: str | None = None, url: str | None = None, checkin: str | None = None,
          priorities: list[str] | None = None) -> dict:
    if not url:
        if not (hotel and place):
            raise GttError("give --url, or a hotel name and --place", code="bad_input")
        from .hotels import hotels
        ci = checkin or (dt.date.today() + dt.timedelta(days=30)).isoformat()
        res = hotels(place, ci, 1, 2, ["booking"], limit=40)
        want = hotel.lower().split(",")[0].strip()
        for site in res["results"]:
            for h in site["hotels"]:
                name = (h.get("name") or "").lower()
                if h.get("link") and (want in name or name in want):
                    url = h["link"]
                    break
        if not url:
            return {"ok": True, "hotel": hotel, "listed_on_booking": False,
                    "note": "not found on Booking.com: use other verified-stay platforms (Agoda, MakeMyTrip, Airbnb) or grade "
                            "the evidence lower and ask the host for recent photos/video"}
    data = fetch_booking(url)
    today = dt.date.today()
    recent_low = [r for r in data["lowest"] if r["score_10"] is not None and r["score_10"] <= 5 and r["date"]
                  and (today - dt.date.fromisoformat(r["date"])).days <= 365]
    newest_scores = [r["score_10"] for r in data["newest"] if r["score_10"] is not None]
    texts = [f"{r['title']} {r['disliked']}" for r in data["lowest"] + data["newest"] if r["disliked"]]
    topics = []
    for cat, pat in COMPLAINTS.items():
        n = sum(1 for t in texts if re.search(pat, t, re.I))
        if n:
            topics.append({"topic": cat, "mentions": n})
    pri = [p.lower() for p in priorities or []]
    topics.sort(key=lambda c: (c["topic"] not in pri, -c["mentions"]))
    total = sum(data["distribution"].get(k, 0) for k in data["distribution"] if not k.lower().startswith("all"))
    low = sum(v for k, v in data["distribution"].items() if k.lower().startswith(("poor", "very poor")))
    return {"ok": True, "hotel": hotel or data["property"], "listed_on_booking": True, "platform": "booking.com (verified stays only)",
            **data, "newest_average_10": round(sum(newest_scores) / len(newest_scores), 1) if newest_scores else None,
            "low_share": round(low / total, 3) if total else None, "recent_low_reviews_12m": len(recent_low),
            "complaint_topics": topics[:6],
            "summary_rule": "Report: score/count, the newest reviews' average and the low-score share; what the recent low reviews "
                            "say (or that there are none in the last 12 months - a good sign, say how many you read)."}
