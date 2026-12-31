"""Run: python3 -m unittest discover home/.local/share/agent-run"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import approval

BIN = Path(__file__).resolve().parents[2] / "bin"
loader = importlib.machinery.SourceFileLoader("teamctl", str(BIN / "teamctl"))
team = importlib.util.module_from_spec(importlib.util.spec_from_loader("teamctl", loader))
loader.exec_module(team)
read_plan = team.usage_plan

PLAN = """Budget now, most room first:
Claude 2          {claude:12} week: 1% used (target 6%), 6% gone, resets in 6d 13h
agent-run pi-sol  {sol:12} week: 21% used (target 14%), 14% gone; session: 100% left
agent-run agy     {agy:12} week: 36% used (target 14%), 14% gone; session: 100% left
Claude 1          WAIT 3h      week: 9% used (target 5%), 5% gone; session: 2% left
agent-run pi-vibe {vibe:12} month: 76% used (target 31%), 31% gone; week: 30% left
"""


class TeamTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        self.plan(vibe="ON PACE")
        self.patch(team, "TEAMS", self.root / "teams")
        self.launched = self.patch(team, "launch", mock.Mock(side_effect=lambda run, name, *_: f"job-{name}"))
        self.hc = self.patch(approval, "hc", mock.Mock(return_value=mock.Mock(returncode=0, stdout="", stderr="")))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.work)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def plan(self, vibe="ON PACE", agy="USE LESS", sol="ON PACE", claude="ON PACE"):
        text = PLAN.format(vibe=vibe, agy=agy, sol=sol, claude=claude)
        with mock.patch.object(team.subprocess, "run", return_value=mock.Mock(stdout=text)):
            rows = read_plan()
        self.patch(team, "usage_plan", lambda: rows)
        return rows

    def run_with(self, peers=2, **options):
        run = team.create("Goal", cwd=self.work, name="t", **options)
        self.addCleanup(lambda: os.chflags(run.log, 0) if hasattr(os, "chflags") else None)
        for _ in range(peers):
            team.recruit(run, "you", "easy", "why", "handoff")
        return run

    def refused(self, words, action, *args, **kwargs):
        with self.assertRaisesRegex(team.Refused, words):
            action(*args, **kwargs)


class Board(TeamTest):
    def test_any_peer_corrects_and_retires_notes_but_history_stays(self):
        run = self.run_with()
        note = team.post(run, "p1", "decisions", "Use tabs")
        team.edit(run, "p2", note, "Use spaces")
        self.assertIn("- n1 p2: Use spaces", run.board())
        self.assertNotIn("Use tabs", run.board())
        team.retire(run, "p1", note, "settled")
        self.assertNotIn("Use spaces", run.board())
        self.assertIn("Use spaces [retired]", run.board(everything=True))
        self.assertIn("Use tabs", run.log.read_text())
        self.refused("no live note", team.edit, run, "p1", note, "again")
        self.assertEqual((run.folder / "board.md").read_text(), run.load().board())

    def test_has_the_five_sections(self):
        board = self.run_with(0).board()
        for title in ("Goal and acceptance tests", "Active claims", "Decisions", "Dead ends", "Open questions"):
            self.assertIn(f"## {title}\n", board)

    @unittest.skipUnless(hasattr(os, "chflags"), "macOS only")
    def test_log_cannot_be_rewritten(self):
        run = self.run_with(0)
        self.assertTrue(run.log.stat().st_flags & stat.UF_APPEND)
        with self.assertRaises(PermissionError):
            run.log.write_text("")

    def test_every_peer_gets_the_charter(self):
        run = self.run_with()
        for call in self.launched.call_args_list:
            for part in ("Goal: Goal", "At most 4 peers", str(run.folder), "teamctl recruit"):
                self.assertIn(part, call.args[3])


class Claims(TeamTest):
    def test_overlapping_claims_are_refused(self):
        run = self.run_with()
        team.claim(run, "p1", "api", ["src/api", "README.md"])
        for path in ("src/api/a.py", "src", ".", "readme.md", str(self.work / "src/api")):
            with self.subTest(path):
                self.refused("is taken: c1 p1", team.claim, run, "p2", "x", [path])
        self.assertEqual(team.claim(run, "p2", "other", ["src/api2"]), "c2")
        self.assertEqual(team.claim(run, "p1", "own files again", ["src/api/a.py"]), "c3")

    def test_paths_must_be_real_and_inside(self):
        run = self.run_with()
        self.refused("outside", team.claim, run, "p1", "x", ["../other"])
        self.refused("pattern", team.claim, run, "p1", "x", ["src/*.py"])

    def test_done_needs_evidence_and_the_owner(self):
        run = self.run_with()
        key = team.claim(run, "p1", "api", ["src"])
        self.refused("shows that it works", team.close_claim, run, "p1", key, "done", " ")
        self.refused("not an open claim of yours", team.close_claim, run, "p2", key, "done", "ok")
        team.close_claim(run, "p1", key, "done", "12 passed")
        self.assertIn("[done: 12 passed]", run.board(everything=True))
        team.claim(run, "p2", "next", ["src"])


class Recruit(TeamTest):
    def test_quota_states(self):
        run = self.run_with(1)
        for verdict in ("WAIT 3h", "KEEP BACK", "USED UP", "UNKNOWN"):
            with self.subTest(verdict):
                self.plan(agy=verdict)
                self.refused("no new jobs", team.recruit, run, "p1", "hard", "why", "handoff", small=True, lane="agy")
        for verdict in ("SESSION LOW", "WEEK LOW"):
            with self.subTest(verdict):
                self.plan(agy=verdict)
                self.refused("only a small job", team.recruit, run, "p1", "hard", "why", "handoff", lane="agy")
        self.assertEqual(len(run.live()), 1)
        team.recruit(run, "p1", "hard", "why", "handoff", small=True, lane="agy")
        self.assertIn("Keep this job small", self.launched.call_args.args[3])

    def test_unreadable_quota_is_refused(self):
        run = self.run_with(1)
        self.patch(team, "usage_plan", dict)
        self.refused("has room now: pi-vibe UNKNOWN", team.recruit, run, "p1", "easy", "why", "handoff")

    def test_claude_needs_one_account_with_room(self):
        team.check_quota("claude", False, team.usage_plan())
        self.refused("WAIT", team.check_quota, "claude", False, {"Claude 1": "WAIT", "Claude 2": "USED UP"})

    def test_concurrency_cap(self):
        run = self.run_with(2, max_peers=2)
        self.refused("already has 2 peers", team.recruit, run, "p1", "easy", "why", "handoff")
        with run.locked():
            run.add("supervisor", "ended", peer="p2", text="exit 0")
        self.assertEqual(team.recruit(run, "p1", "easy", "why", "handoff"), ("p3", "pi-vibe"))

    def test_lane_fits_the_work_and_what_is_left(self):
        for difficulty, small, plan, lane in (
            ("medium", False, {}, "pi-vibe"),
            ("medium", False, {"vibe": "WEEK LOW", "agy": "ON PACE"}, "agy"),
            ("medium", False, {"vibe": "WEEK LOW", "agy": "WEEK LOW"}, "claude-sonnet"),
            ("medium", False, {"vibe": "WEEK LOW", "claude": "USED UP"}, "pi-sol"),
            ("medium", False, {"vibe": "WEEK LOW", "claude": "USE LESS", "sol": "USE LESS"}, "claude-sonnet"),
            ("easy", False, {"vibe": "USE LESS"}, "claude-sonnet"),
            ("hard", False, {}, "pi-sol"),
            ("hard", False, {"sol": "USED UP"}, "claude"),
            ("hard", False, {"sol": "USED UP", "claude": "WAIT 2h"}, "agy"),
            ("critical", False, {}, "claude"),
            ("easy", True, {"vibe": "WEEK LOW", "agy": "USED UP", "claude": "WAIT 2h", "sol": "USED UP"}, "pi-vibe"),
        ):
            with self.subTest(difficulty=difficulty, **plan):
                self.assertEqual(team.choose(difficulty, small, self.plan(**plan)), lane)
        self.refused("no lane for critical", team.choose, "critical", False, self.plan(claude="USED UP"))

    def test_first_lane_falls_back(self):
        self.assertEqual(team.first_lane("claude-sonnet"), "claude-sonnet")
        self.plan(claude="USED UP")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(team.first_lane("claude-sonnet"), "pi-vibe")

    def test_failed_start_frees_the_place(self):
        run = self.run_with(1)
        self.launched.side_effect = team.Refused("no hc")
        self.refused("no hc", team.recruit, run, "p1", "easy", "why", "handoff")
        self.assertEqual(run.live(), ["p1"])

    def test_own_worktree(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "one"], check=True)
        self.run_with(2, worktrees=True)
        first, second = (call.args[4] for call in self.launched.call_args_list)
        self.assertEqual((Path(first), Path(second)), (self.work, self.root / "work-t-p2"))
        self.assertTrue(Path(second).is_dir())

    def test_agent_run_refuses_a_direct_start_inside_a_team(self):
        result = subprocess.run([BIN / "agent-run", "pi-vibe", "x"], env={**os.environ, "AGENT_TEAM": "x"}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("use teamctl recruit", result.stderr)


class Peers(TeamTest):
    def test_retire_ends_the_job_and_frees_its_claims(self):
        run = self.run_with()
        team.claim(run, "p2", "api", ["src"])
        team.retire(run, "p1", "p2", "stuck")
        self.hc.assert_called_with("kill", "job-p2")
        self.assertIn("p2", run.live())  # counts until its terminal is gone
        team.claim(run, "p1", "api", ["src"])
        self.patch(approval, "info", lambda job: {"state": "live" if job == "job-p1" else "finished"})
        team.notice_ended(run)
        self.assertEqual(run.live(), ["p1"])
        self.refused("not a live peer", team.retire, run, "p1", "p2", "again")

    def test_retiring_yourself_leaves_your_terminal(self):
        run = self.run_with()
        self.assertIn("End your turn", team.retire(run, "p1", "p1", "finished"))
        self.hc.assert_not_called()

    def test_wait_and_wake(self):
        run = self.run_with()
        other = team.Run(run.folder)

        def sleep(_):
            self.assertEqual(other.load().peers["p1"]["state"], "waiting")
            self.refused_wait = team.wait(other, "p2", 1)
            team.wake(other, "p2", "p1", "api is ready")

        with mock.patch.object(team.time, "sleep", sleep):
            self.assertEqual(team.wait(run, "p1", 1), "p2 woke you: api is ready")
        self.assertIn("Nobody else is working", self.refused_wait)
        self.assertEqual(run.peers["p1"]["state"], "active")
        self.hc.assert_not_called()  # a waiting peer needs no typed message
        team.pause(run, "p1", "p2", "shared file")
        self.assertEqual(self.hc.call_args.args[:2], ("send", "job-p2"))


class Supervise(TeamTest):
    def supervise(self, run, info):
        self.patch(approval, "info", info)
        self.patch(team.signal, "signal", mock.Mock())
        with mock.patch.dict(os.environ, HC_TERMINAL_ID="t1"), contextlib.redirect_stdout(io.StringIO()) as out:
            return team.supervise(run, "claude-sonnet"), out.getvalue()

    def test_carries_on_until_the_goal_is_reached(self):
        run = self.run_with(0)

        def info(job):  # each peer closes one claim and leaves; the third reaches the goal
            peer = job.removeprefix("job-") if hasattr(str, "removeprefix") else job[4:]
            team.close_claim(run, peer, team.claim(run, peer, "x", ["x"]), "done", "ok")
            if peer == "p3":
                team.finish(run, peer, "3 passed")
            return {"state": "finished", "exit_code": 0}

        code, output = self.supervise(run, info)
        self.assertEqual((code, len(run.peers)), (0, 3))
        self.assertIn("[agent-run] answer", output)
        self.assertIn("Goal reached: 3 passed", output)
        self.assertEqual({call.args[2] for call in self.launched.call_args_list}, {"claude-sonnet"})

    def test_stops_when_a_peer_leaves_without_progress(self):
        run = self.run_with(0)
        code, output = self.supervise(run, lambda job: {"state": "finished", "exit_code": 0})
        self.assertEqual((code, len(run.peers)), (1, 1))
        self.assertIn("stopped: the last peer left without", output)

    def test_stopping_the_run_ends_every_peer(self):
        run = self.run_with(0)
        with mock.patch.object(team.time, "sleep", side_effect=SystemExit("stopped from outside")):
            code, output = self.supervise(run, lambda job: {"state": "live"})
        self.assertEqual(code, 1)
        self.hc.assert_any_call("kill", "job-p1")
        self.assertEqual(run.live(), [])

    def test_finish_needs_evidence_and_no_open_claims(self):
        run = self.run_with(1)
        self.refused("goal is reached", team.finish, run, "p1", "")
        key = team.claim(run, "p1", "x", ["x"])
        self.refused("still open: c1", team.finish, run, "p1", "ok")
        team.close_claim(run, "p1", key, "done", "ok")
        team.finish(run, "p1", "ok")


class TeamApproval(TeamTest):
    def test_risky_commands_of_peers_reach_whoever_waits_for_the_team(self):
        ask = json.dumps({"reason": "deploy", "cwd": "/x", "command": "wrangler deploy"})
        jobs = {
            "t1": {"address": "t1", "name": "team", "state": "live", "labels": {"team": "team"}},
            "t2": {"address": "t2", "name": "team-p1", "state": "live", "labels": {"team-of": "t1", "ask-abc": ask}},
        }
        self.patch(approval, "info", jobs.get)
        self.hc.return_value.stdout = json.dumps({"terminals": [{"address": "t2", "parent": "t1", "state": "live"}, {"address": "t3", "state": "live"}]})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(approval.wait("t1"), approval.NEEDS_APPROVAL)
            approval.decide("t2", "abc", "no", "not now")
        self.assertIn("agent-run approve t2 abc", out.getvalue())
        self.assertTrue(out.getvalue().endswith("\nt1\n"))  # then wait for the team again
        self.hc.assert_called_with("label", "t2", "answer-abc=no:not now")


if __name__ == "__main__":
    unittest.main()
