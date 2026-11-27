"""Booking emails and calendar, read-only, through Google's official `gwscli` (the route Google requires for agents).

Two human steps Google enforces, which this code never bypasses:
  1. Sign-in: `gwscli auth login gmail --bundle=readonly` (and calendar) must be run by the user once.
  2. Per-item approval: reading mail from an outside sender asks "allow once?". gtt returns needs_user_approval
     with the subjects; only after the user says yes does the agent re-run with --user-approved.
Only extracted facts are returned (dates, codes, amounts); full bodies are never kept.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .util import GttError

BOOKING_QUERY = ('(subject:(booking OR booked OR confirmation OR confirmed OR "e-ticket" OR eticket OR itinerary OR PNR OR '
                 'reservation OR voucher) OR from:(irctc OR makemytrip OR goibibo OR booking.com OR agoda OR airbnb OR '
                 'goindigo OR airindia OR akasaair OR cleartrip OR ixigo OR redbus OR expedia OR yatra OR easemytrip OR '
                 'zostel OR trip.com)) -category:promotions')
CODE = re.compile(r"\b(?:PNR|booking (?:id|no\.?|number|reference)|confirmation (?:no\.?|number|code)|reservation (?:no\.?|number)|"
                  r"itinerary (?:no\.?|number))\s*[:#-]?\s*([A-Z0-9]{5,14})\b", re.I)
AMOUNT = re.compile(r"(?:₹|rs\.?|inr)\s?([\d,]+(?:\.\d{1,2})?)", re.I)
DATE = re.compile(r"\b(\d{1,2}\s(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*,?\s\d{2,4}|\d{4}-\d{2}-\d{2}|"
                  r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s\d{1,2}\s(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\b", re.I)
TIME = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d\s?(?:hrs|am|pm)?\b", re.I)
CANCEL = re.compile(r"(?:free cancell?ation|cancel(?:lation)? (?:free|before|until|by))[^.\n]{0,80}", re.I)


def _gwscli() -> str:
    path = shutil.which("gwscli") or str(Path("~/.local/bin/gwscli").expanduser())
    if not Path(path).exists():
        raise GttError("gwscli is not installed", "curl -fsSL https://dl.google.com/workspace-cli/install.sh | bash "
                       "(read the script first), then see references/tools-and-setup.md", "missing_tool")
    return path


def _call(args: list[str], approved: bool) -> dict:
    proc = subprocess.run([_gwscli()] + args, input="ALLOW_ONCE\n" * 50 if approved else "", capture_output=True,
                          text=True, timeout=120)
    out = proc.stdout + proc.stderr
    if "needs permission" in out or "Do you want to allow" in out or "approval_choice" in out:
        err = GttError("Google asks the user to approve reading mail from outside senders",
                       "show the user the items below; re-run with --user-approved ONLY after they say yes",
                       "needs_user_approval")
        err.items = re.findall(r'\*\*"([^"]{1,140})"\*\*', out)
        raise err
    if "No logged in user" in out or "unauthenticated" in out.lower() or "invalid_grant" in out:
        raise GttError("not signed in to Google Workspace", "ask the user to run in their own terminal: "
                       "gwscli auth login gmail --bundle=readonly ; gwscli auth login calendar --bundle=readonly", "needs_login")
    i = out.find("{")
    if proc.returncode != 0 or i < 0:
        raise GttError(f"gwscli failed: {out.strip()[-300:]}", code="upstream")
    return json.loads(out[i:out.rfind("}") + 1])


def mail_search(query: str | None = None, newer_than_days: int = 365, limit: int = 20, approved: bool = False) -> dict:
    q = f"({query or BOOKING_QUERY}) newer_than:{newer_than_days}d"
    try:
        res = _call(["gmail", "search_threads", "--query", q, "--pageSize", str(min(limit, 50))], approved)
    except GttError as e:
        return _approval(e)
    rows = []
    for t in res.get("threads", []):
        m = (t.get("messages") or [{}])[0]
        rows.append({"thread_id": t.get("id"), "date": m.get("date"), "from": (m.get("sender") or "").split("@")[-1],
                     "subject": m.get("subject"), "snippet": (m.get("snippet") or "")[:160]})
    return {"ok": True, "query": q, "threads": rows, "next": "extract facts with `gtt mail facts <thread_id>`"}


def mail_facts(thread_id: str, approved: bool = False) -> dict:
    try:
        res = _call(["gmail", "get_thread", "--threadId", thread_id], approved)
    except GttError as e:
        return _approval(e)
    msgs = res.get("messages", [])
    body = "\n".join((m.get("plaintextBody") or m.get("snippet") or "") for m in msgs)
    first = msgs[0] if msgs else {}
    return {"ok": True, "thread_id": thread_id, "subject": first.get("subject"), "date": first.get("date"),
            "sender_domain": (first.get("sender") or "").split("@")[-1],
            "codes": sorted(set(CODE.findall(body)))[:6], "amounts": sorted(set(AMOUNT.findall(body)))[:6],
            "dates": list(dict.fromkeys(DATE.findall(body)))[:8], "times": list(dict.fromkeys(m.group(0) for m in TIME.finditer(body)))[:8],
            "cancellation": [c.strip() for c in CANCEL.findall(body)][:3],
            "privacy": "Only these extracted fields are returned. Store them in the trip folder, never in agent memory."}


def calendar_events(start: str, end: str) -> dict:
    try:
        res = _call(["calendar", "list_events", "--startTime", f"{start}T00:00:00", "--endTime", f"{end}T23:59:00",
                     "--pageSize", "100"], approved=False)
    except GttError as e:
        return _approval(e)
    rows = []
    for ev in res.get("events", []):
        s, e2 = ev.get("start") or {}, ev.get("end") or {}
        rows.append({"title": ev.get("summary"), "start": s.get("dateTime") or s.get("date"),
                     "end": e2.get("dateTime") or e2.get("date"), "location": ev.get("location"),
                     "busy": ev.get("transparency") != "transparent"})
    return {"ok": True, "window": [start, end], "events": rows}


def _approval(e: GttError) -> dict:
    if e.code != "needs_user_approval":
        raise e
    items = getattr(e, "items", [])
    return {"ok": False, "error": "needs_user_approval", "items": items, "message": e.message, "hint": e.hint}


def register(sub) -> None:
    m = sub.add_parser("mail", help="booking emails (read-only, via gwscli): search, extract facts")
    ms = m.add_subparsers(dest="action", required=True)
    s = ms.add_parser("search")
    s.add_argument("--query", help="Gmail query (default: booking/confirmation mail)")
    s.add_argument("--days", type=int, default=365)
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--user-approved", action="store_true", help="ONLY after the user approved reading these items")
    s.set_defaults(fn=lambda a: mail_search(a.query, a.days, a.limit, a.user_approved))
    f = ms.add_parser("facts")
    f.add_argument("thread_id")
    f.add_argument("--user-approved", action="store_true", help="ONLY after the user approved reading this thread")
    f.set_defaults(fn=lambda a: mail_facts(a.thread_id, a.user_approved))
    c = sub.add_parser("calendar", help="calendar events in a date window (read-only, via gwscli)")
    c.add_argument("--start", required=True)
    c.add_argument("--end", required=True)
    c.set_defaults(fn=lambda a: calendar_events(a.start, a.end))
