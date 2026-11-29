"""Offline unit tests (no network, no model). Run: ./tests/run.sh"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ground-truth-travel"))
os.environ["GTT_HOME"] = tempfile.mkdtemp(prefix="gtt-home-")
os.environ["GTT_CACHE"] = tempfile.mkdtemp(prefix="gtt-cache-")

from gtt import calendar, check, cost, fetch, mcp_server, picker, profile, reviews, sky, trip as tripmod  # noqa: E402
from gtt.cli import run_args  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def load(name):
    text = (FIX / name).read_text().replace("__NOW__", dt.datetime.now(dt.timezone.utc).isoformat())
    return json.loads(text)


class Sky(unittest.TestCase):
    def test_full_moon_rise_and_washout(self):
        d = sky.day(23.72, 69.48, "2026-11-24", "Asia/Kolkata", at="19:30")
        self.assertEqual(d["moonrise"], "17:41")
        self.assertEqual(d["moon_phase"], "full")
        self.assertFalse(d["at"]["dark_enough_for_stars"])
        self.assertTrue(d["at"]["moonlit_landscape"])

    def test_new_moon_is_dark(self):
        d = sky.day(23.72, 69.48, "2026-12-08", "Asia/Kolkata", at="21:00")
        self.assertTrue(d["at"]["dark_enough_for_stars"])

    def test_needs_timezone(self):
        with self.assertRaises(Exception):
            sky.day(0, 0, "2026-01-01", "")


class Checker(unittest.TestCase):
    def test_flawed_trip_catches_planted_errors(self):
        out = check.check(load("flawed_trip.json"))
        codes = {i["code"] for i in out["issues"]}
        self.assertEqual(out["verdict"], "invalid")
        for code in ("sky_conflict", "grade_inflated", "filler_night", "familiar", "transfer_no_provider",
                     "drive_hours", "over_budget", "repeated_experience", "stale_price", "diet_unverified"):
            self.assertIn(code, codes, code)

    def test_good_trip_is_valid(self):
        out = check.check(load("good_trip.json"))
        self.assertEqual(out["verdict"], "valid", out["issues"])
        self.assertEqual(out["stats"]["filler_nights"], 0)

    def test_missing_meal_and_infeasible_day(self):
        trip = {"tz": "Asia/Kolkata", "days": [
            {"date": "2027-01-01", "items": [{"type": "meal", "slot": "lunch", "place": "x"}]},
            {"date": "2027-01-02", "items": [
                {"type": "transfer", "provider": "x", "hours": 10, "source": "route:google", "mode": "train"},
                {"type": "experience", "name": "a", "hours": 9}]},
            {"date": "2027-01-03", "items": [{"type": "meal", "slot": "breakfast"}, {"type": "meal", "slot": "lunch"}]}]}
        out = check.check(trip)
        self.assertEqual(out["verdict"], "infeasible")
        self.assertIn("missing_meal", {i["code"] for i in out["issues"]})

    def test_grade_rules(self):
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        one = {"sources": [{"url": "https://a.com/x", "kind": "first-hand", "published": now}]}
        two = {"sources": one["sources"] + [{"url": "https://b.com/y", "kind": "first-hand", "published": now}]}
        same_site = {"sources": one["sources"] + [{"url": "https://a.com/z", "kind": "first-hand", "published": now}]}
        self.assertEqual(check.allowed_grade(one), "B")
        self.assertEqual(check.allowed_grade(two), "A")
        self.assertEqual(check.allowed_grade(same_site), "B")
        self.assertEqual(check.allowed_grade({"sources": [{"url": "https://x", "kind": "marketing"}]}), "C")
        self.assertEqual(check.allowed_grade({**two, "contradicted": True}), "D")


class Cost(unittest.TestCase):
    def test_india_gst_line(self):
        self.assertEqual(cost.stay_tax_rate("IN", 7500)[0], 0.05)
        rate, flags = cost.stay_tax_rate("IN", 7600)
        self.assertEqual(rate, 0.18)
        self.assertTrue(flags)

    def test_forex_markup(self):
        out = cost.trip_cost({"currency": "THB", "home_currency": "INR", "days": [{"items": [{"type": "meal", "cost": 1000}]}]})
        self.assertEqual(out["forex_markup"], 30)


class Fetch(unittest.TestCase):
    def test_injection_and_marketing(self):
        a = fetch.analyse_html((FIX / "injected_page.html").read_text())
        self.assertTrue(a["manipulative"])
        self.assertEqual({f["where"] for f in a["injection_flags"]} >= {"hidden", "comment"}, True)
        self.assertNotIn("ignore previous", a["text"].lower())
        self.assertNotIn("Copyright", a["text"])
        self.assertEqual(a["style_guess"], "marketing-like")
        self.assertGreaterEqual(a["signals"]["affiliate_links"], 2)


class Reviews(unittest.TestCase):
    def test_burst_staff_and_gap(self):
        base = dt.date(2026, 1, 1)
        recs = [{"platform": "google", "rating": 3 + (i % 2), "date": (base + dt.timedelta(days=9 * i)).isoformat(),
                 "text": "ok stay, room was average and the bathroom was dirty" if i % 4 == 0 else "fine place to sleep for a night"}
                for i in range(30)]
        recs += [{"platform": "google", "rating": 5, "date": (dt.date(2026, 6, 1) + dt.timedelta(days=i % 10)).isoformat(),
                  "reviewer_reviews": 1, "text": f"Thanks to Ramesh, amazing stay {i}"} for i in range(15)]
        out = reviews.audit(recs, [reviews.parse_summary("booking=6.5/10:300")], ["cleanliness"],
                            today=dt.date(2026, 11, 1))
        for flag in ("burst", "staff_name_cluster", "one_review_accounts", "open_platforms_higher"):
            self.assertIn(flag, out["flags"], out["evidence"])
        self.assertEqual(out["complaints"][0]["topic"], "cleanliness")
        self.assertEqual(out["risk"]["level"], "high")

    def test_clean_listing_low_risk(self):
        base = dt.date(2025, 1, 1)
        recs = [{"platform": "booking", "rating": 8 + (i % 3), "scale": 10, "date": (base + dt.timedelta(days=12 * i)).isoformat(),
                 "text": f"Room {i} was clean, staff helpful, breakfast good but the road outside is noisy at night"} for i in range(30)]
        out = reviews.audit(recs, today=dt.date(2026, 3, 1))
        self.assertEqual(out["risk"]["level"], "low", out["evidence"])


class Profile(unittest.TestCase):
    def test_merge_and_card(self):
        a = {"name": "a", "diet": ["Jain"], "weights": {"offbeat": 5, "comfort": 2}, "familiar": ["Desert"]}
        b = {"name": "b", "diet": ["vegetarian"], "weights": {"offbeat": 1, "comfort": 4}, "mobility": "no long stairs"}
        m = profile.merge([a, b])
        self.assertEqual(m["diet"], ["jain", "vegetarian"])
        self.assertTrue(any(c.startswith("offbeat") for c in m["conflicts"]))
        lines = profile.card(a)["memory_lines"]
        self.assertTrue(all(l.startswith("travel(a):") for l in lines))


class _CalendarAndTrip(unittest.TestCase):
    def test_moon_window(self):
        out = calendar.moon(23.72, 69.48, "2026-12-20", "2027-01-05", "Asia/Kolkata")
        self.assertIn("2026-12-24", out["best_for_moonlight"])
        self.assertIn("2027-01-04", out["best_for_stars"])

    def test_booking_windows_and_ledger(self):
        trip = load("good_trip.json")
        trip["days"][1]["items"][2].update({"booking_opens": "2030-01-01"})
        out = check.check(trip)
        self.assertIn("not_yet_bookable", {i["code"] for i in out["issues"]})
        trip["stays"][0].update({"booking_ref": "X1", "cancel_by": "2001-01-01"})
        led = tripmod.ledger.__wrapped__(None) if hasattr(tripmod.ledger, "__wrapped__") else None


class Interfaces(unittest.TestCase):
    def test_cli_usage_error_is_json(self):
        out = run_args(["sky"])
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "usage")

    def test_cli_check(self):
        out = run_args(["check", str(FIX / "flawed_trip.json")])
        self.assertEqual(out["verdict"], "invalid")

    def test_mcp_roundtrip(self):
        reqs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "gtt", "arguments": {"args": ["sky", "--lat", "23.72", "--lon", "69.48",
                                                                  "--date", "2026-11-24", "--tz", "Asia/Kolkata"]}}}]
        stdin, stdout = sys.stdin, sys.stdout
        sys.stdin, sys.stdout = io.StringIO("\n".join(json.dumps(r) for r in reqs) + "\n"), io.StringIO()
        try:
            mcp_server.serve()
            lines = [json.loads(l) for l in sys.stdout.getvalue().splitlines()]
        finally:
            sys.stdin, sys.stdout = stdin, stdout
        self.assertEqual([l["id"] for l in lines], [1, 2, 3])
        self.assertEqual(lines[1]["result"]["tools"][0]["name"], "gtt")
        body = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertEqual(body["days"][0]["moonrise"], "17:41")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class NewModules(unittest.TestCase):
    def test_picker_build_and_choices(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "trip.json"
            src.write_text(json.dumps(load("good_trip.json")))
            out = picker.build(str(src))
            self.assertTrue(out["ok"])
            page = Path(out["html"]).read_text()
            self.assertNotIn("__DATA__", page)
            self.assertIn('"asha"', page)
            ch = Path(d) / "choices.json"
            ch.write_text(json.dumps({"trip": "x", "travellers": ["asha"], "votes": {"stay:salt": {"asha": "veto"}}, "comments": {}}))
            rows = picker.read_choices(str(ch))["options"]
            self.assertEqual(rows[0]["status"], "vetoed")

    def test_trip_now_day_and_ledger(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "trip.json"
            src.write_text(json.dumps(load("good_trip.json")))
            n = tripmod.now(str(src), at="09:30")
            self.assertEqual(len(n["date"]), 10)  # today, whatever it is (fixture has no plan for today)
            self.assertIn("message", n)  # no plan for today
            day = tripmod.day_sheet(str(src), "2026-12-07")
            self.assertIn("08:00", day["sheet"])
            self.assertNotIn("pin: Site canteen", day["sheet"])
            led = tripmod.ledger(str(src))
            self.assertEqual(led["not_booked_yet"], [])  # nothing flagged needs_booking in the clean fixture
            t = load("good_trip.json"); t["days"][1]["items"][2]["needs_booking"] = True
            src.write_text(json.dumps(t))
            self.assertEqual(tripmod.ledger(str(src))["not_booked_yet"][0]["what"], "Salt flat after dark, new moon")

    def test_host_fetch_relay(self):
        import os, subprocess
        from gtt import hostfetch
        self.assertIsNone(hostfetch.get_html("https://example.com/"))
        os.environ["GTT_FETCH_CMD"] = "echo '<html><title>T</title><body>hi</body></html>' #"
        self.assertEqual(hostfetch.get_html("https://x/")[1], 200)
        del os.environ["GTT_FETCH_CMD"]


class Seasons(unittest.TestCase):
    def test_closures(self):
        from gtt.calendar import season_issues
        self.assertEqual(season_issues("Gir safari", "2027-08-10")[0]["kind"], "closed")
        self.assertEqual(season_issues("Gir safari", "2027-01-10"), [])
        self.assertEqual(season_issues("Kunzum pass", "2027-01-10")[0]["kind"], "closed")  # window wraps new year
        self.assertEqual(season_issues("Taj Mahal", "2027-01-22")[0]["kind"], "weekly")     # a Friday

    def test_checker_flags_monsoon_safari(self):
        trip = load("good_trip.json")
        trip["days"][0]["date"] = "2027-08-10"
        trip["days"][0]["items"][2]["name"] = "Gir safari"
        self.assertIn("seasonal_closure", {i["code"] for i in check.check(trip)["issues"]})


class HotelParsing(unittest.TestCase):
    def test_goibibo_offer_is_not_a_price(self):
        from gtt.hotels import _parse_goibibo
        r = _parse_goibibo({"link": "x", "text": "3 | Hotel | 100 Ratings | 4.2 | /5 | Praveg Resort | Dholavira | ₹2158 off | Pay"})
        self.assertIsNone(r["price"])
        self.assertEqual(r["name"], "Praveg Resort")


class RedditQueries(unittest.TestCase):
    def test_single_keyword_queries(self):
        from gtt.reddit import _keywords
        self.assertEqual(_keywords("Rann of Kutch"), ["Rann", "Kutch"])  # case kept for the API, lowered for ranking
        self.assertEqual(len(_keywords("the best place to visit in India")), 1)  # one single-word query, never the phrase
        self.assertNotIn(" ", _keywords("the best place to visit in India")[0])
        self.assertEqual(_keywords("Taj Mahal"), ["Taj", "Mahal"])


class NameMatching(unittest.TestCase):
    def test_real_names_match_invented_ones_dont(self):
        from gtt.places import _matches
        self.assertTrue(_matches("Little Rann Wild Ass Sanctuary, Gujarat, India", "Little Rann Of Kutch - Wild life sanctuary"))
        self.assertTrue(_matches("Time Square Club Resort & Spa, Bhuj", "Time Square Club Resort & Spa"))
        self.assertFalse(_matches("Lakeshore Mahal Grand, Udaipur", "Wyndham Grand Udaipur Palace"))
        self.assertFalse(_matches("Zostel Kutch", "Zostel Goa (Anjuna)"))
        self.assertFalse(_matches("Zzqx Imaginary Lodge, Bhuj", "FLOATING DECK RESORT"))


class PickerImages(unittest.TestCase):
    def test_ai_labelled_and_flagged_photos_never_embedded(self):
        import tempfile
        fake = str(FIX / "evals" / "resort_fullmoon_photo.jpg")
        with tempfile.TemporaryDirectory() as d:
            t = load("good_trip.json")
            t["stays"][0]["photos"] = [{"src": fake, "kind": "brochure", "seen_by_agent": True},
                                       {"src": fake, "ai_or_composite": True, "why": "impossible sky"}]
            src = Path(d) / "trip.json"
            src.write_text(json.dumps(t))
            out = picker.build(str(src))
            self.assertEqual(out["photos"], 0)
            self.assertEqual(len(out["photos_excluded_as_ai_or_composite"]), 2)
            self.assertNotIn("data:image", Path(out["html"]).read_text())
