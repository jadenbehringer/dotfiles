import datetime as dt
import json
import runpy
import tempfile
import unittest
from pathlib import Path

usage = runpy.run_path(str(Path(__file__).resolve().parents[1] / "home/.local/bin/ai-usage"))
NOW = dt.datetime(2026, 12, 26, 18, tzinfo=dt.timezone.utc)
SESSION_RESET = "2026-12-26T21:00:00Z"
WEEK_RESET = "2026-12-29T18:00:00Z"


class ClaudeBudgetTest(unittest.TestCase):
    def lane(self, weekly, session=0, reset=WEEK_RESET):
        return {
            "available": True,
            "seven_day": {"remaining_percent": 100 - weekly, "resets_at": reset},
            "five_hour": {"remaining_percent": 100 - session, "resets_at": SESSION_RESET},
        }

    def test_prefers_account_behind_its_own_reset_schedule(self):
        lanes = {"claude": self.lane(20, reset="2027-01-02T18:00:00Z"), "claude2": self.lane(35)}
        self.assertEqual(usage["choose_claude"](lanes, NOW), "2")
        lanes["claude2"] = self.lane(90)
        self.assertEqual(usage["choose_claude"](lanes, NOW), "1")

    def test_short_window_and_weekly_limits(self):
        lanes = {"claude": self.lane(80), "claude2": self.lane(10, session=95)}
        self.assertEqual(usage["choose_claude"](lanes, NOW), "1")
        lanes["claude"] = self.lane(100)
        with self.assertRaises(SystemExit):
            usage["choose_claude"](lanes, NOW)
        self.assertEqual(usage["choose_claude"](lanes, NOW + dt.timedelta(hours=4)), "2")

    def test_unsigned_second_account_keeps_default(self):
        self.assertEqual(usage["choose_claude"]({"claude": {}, "claude2": {}}, NOW), "1")


class LiveReadingTest(unittest.TestCase):
    def read(self, text, ref=NOW):
        return usage["parse_claude_usage"](text, ref)

    def test_claude_usage_text(self):
        got = self.read(
            "Current session: 81% used \u00b7 4h 10m of 5h \u00b7 resets Dec 26 at 10:40pm (America/Denver)\n"
            "Current week (all models): 82% used \u00b7 day 6 of 7 \u00b7 resets Dec 30 at 11am (America/Denver)\n"
            "Current week (Opus): 5% used \u00b7 resets Dec 30 at 11am (America/Denver)\n")
        self.assertEqual(got["five_hour"], {"used_percentage": 81.0, "resets_at": "2026-12-27T05:40:00Z"})
        self.assertEqual(got["seven_day"], {"used_percentage": 82.0, "resets_at": "2026-12-30T18:00:00Z"})

    def test_session_not_begun_and_new_year(self):
        got = self.read("Current session: 0% used\nCurrent week (all models): 9% used \u00b7 resets Jan 2 at 12am (UTC)\n")
        self.assertEqual(got["five_hour"]["used_percentage"], 0)
        self.assertEqual(got["seven_day"]["resets_at"], "2027-01-02T00:00:00Z")

    def test_other_text_gives_no_reading(self):
        self.assertEqual(self.read("Please run /login"), {})


class ChatGPTBudgetTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "chatgpt.json"

    def line(self, ref=NOW):
        lanes = {name: {"available": False} for name, *_ in usage["BUDGETS"]}
        lanes["chatgpt"] = usage["collect_chatgpt"](self.path, ref)
        return next(line for line in usage["plan"]({"lanes": lanes}, ref).splitlines() if "pi-sol" in line)

    def record(self, weekly=20, session=30):
        usage["record_chatgpt"](self.path, [
            ["5h", str(session), SESSION_RESET],
            ["7d", str(weekly), WEEK_RESET],
        ], NOW)

    def test_fresh_snapshot_uses_longer_window_and_reports_session(self):
        self.record()
        line = self.line()
        self.assertIn("USE MORE", line)
        self.assertIn("week: 20% used", line)
        self.assertIn("session: 70% left", line)
        self.assertIn("dashboard snapshot", line)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_no_reserve_is_held_back(self):
        self.record(weekly=80)
        self.assertIn("USE LESS", self.line())
        self.record(weekly=100)
        self.assertIn("USED UP", self.line())
        self.record(session=80)
        self.assertIn("SESSION LOW", self.line())
        self.record(session=100)
        self.assertIn("WAIT", self.line())

    def test_missing_stale_or_reset_snapshot_is_unknown(self):
        self.assertIn("UNKNOWN", self.line())
        self.record()
        self.assertIn("UNKNOWN", self.line(NOW + dt.timedelta(hours=1)))
        usage["record_chatgpt"](self.path, [["5h", "50", "2026-12-26T18:15:00Z"]], NOW)
        self.assertIn("UNKNOWN", self.line(NOW + dt.timedelta(minutes=15)))

    def test_new_snapshot_replaces_old_windows_and_rejects_bad_input(self):
        self.record()
        usage["record_chatgpt"](self.path, [["5h", "15", SESSION_RESET]], NOW)
        self.assertIn("session: 15% used", self.line())
        self.assertNotIn("week:", self.line())
        for entry in (["7d", "nan", WEEK_RESET], ["7d", "101", WEEK_RESET],
                      ["7d", "10", "2026-12-29T18:00:00"], ["wrong", "10", WEEK_RESET]):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                usage["record_chatgpt"](self.path, [entry], NOW)
        with self.assertRaises(ValueError):
            usage["record_chatgpt"](self.path, [["5h", "15", SESSION_RESET]] * 2, NOW)
        self.assertIn("session: 15% used", self.line())

    def rollout(self, percent=80, limit="codex", minutes=0):
        folder = self.path.parent / "2026/12/26"
        folder.mkdir(parents=True, exist_ok=True)
        limits = {
            "limit_id": limit,
            "primary": {"window_minutes": 300, "used_percent": percent, "resets_at": SESSION_RESET},
            "secondary": {"window_minutes": 10080, "used_percent": 10, "resets_at": WEEK_RESET},
        }
        event = {"type": "event_msg", "timestamp": (NOW + dt.timedelta(minutes=minutes)).isoformat(),
                 "payload": {"type": "token_count", "rate_limits": limits}}
        with (folder / "rollout-test.jsonl").open("a") as stream:
            print(json.dumps(event), file=stream)
            print('{"incomplete":', file=stream)

    def automatic(self, minutes=0):
        return usage["collect_chatgpt"](self.path, NOW + dt.timedelta(minutes=minutes), self.path.parent)

    def test_codex_ignores_other_buckets_and_expires(self):
        self.rollout()
        self.rollout(0, "other", 1)
        lane = self.automatic(2)
        self.assertEqual(lane["source"], "codex")
        self.assertEqual(lane["five_hour"]["remaining_percent"], 20)
        self.assertEqual(lane["weekly"]["remaining_percent"], 90)
        self.assertFalse(self.automatic(60)["available"])

    def test_newest_source_wins_without_mixing(self):
        self.rollout()
        usage["record_chatgpt"](self.path, [["5h", "5", SESSION_RESET]], NOW + dt.timedelta(minutes=1))
        self.assertNotIn("weekly", self.automatic(1))
        self.rollout(60, minutes=2)
        self.assertEqual(self.automatic(2)["five_hour"]["remaining_percent"], 40)
