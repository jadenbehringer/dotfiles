#!/usr/bin/env python3
"""Run Claude Code in its live UI for one task, then close it.

Used by agent-run so a Claude job can be watched and steered (Heeler, hc attach)
without lingering. Usage: claude-run-once.py <claude> [args...] <task>

Hooks report when a turn ends and which background subagents are still running.
Claude closes when a turn ends with none left. Waiting on a person (a permission
prompt, Escape) has a time limit. Any early stop ends everything it started.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def minutes(name, default):
    return float(os.environ.get(name) or default) * 60


PERSON_LIMIT = minutes("CLAUDE_RUN_ONCE_PERSON_MINUTES", 10)
HELPER_LIMIT = minutes("CLAUDE_RUN_ONCE_HELPER_MINUTES", 120)
SETTLE = 3  # after a turn ends, time for a queued message to start another
STATUS_EVERY = 3
EVENTS = ("UserPromptSubmit", "Stop", "StopFailure")


def trusted(folder):
    """Whether Claude would open here without its folder trust question."""
    try:
        projects = json.loads((Path.home() / ".claude.json").read_text())["projects"]
    except (OSError, ValueError, KeyError):
        return False
    return any(projects.get(str(p), {}).get("hasTrustDialogAccepted") for p in (folder, *folder.parents))


def hc_status():
    """What Herdr Core (and so Heeler) shows for this terminal, or None."""
    terminal = os.environ.get("HC_TERMINAL_ID")
    hc = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
    if not terminal:
        return None
    try:
        out = subprocess.run([hc, "get", terminal, "--json"], capture_output=True, timeout=5).stdout
        return (json.loads(out).get("status") or {}).get("state")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def descendants(root):
    out = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout
    children = {}
    for line in out.splitlines():
        pid, ppid = map(int, line.split())
        children.setdefault(ppid, []).append(pid)
    found = [root]
    for pid in found:
        found += children.get(pid, [])
    return found[1:]


def kill(pid, sig):
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        pass


def read_events(folder):
    for path in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime_ns):
        try:
            event = json.loads(path.read_text())
        except ValueError:
            return  # still being written
        path.unlink()
        yield event


def supervise(claude, events):
    """Wait until Claude should close. Returns (failure or "", answer)."""
    answer, failure = "", ""
    state, since = "starting", time.monotonic()
    status, status_at, waiting_at = None, 0.0, None
    while True:
        if claude.poll() is not None:
            return "closed before it finished", answer
        for event in read_events(events):
            name, since = event["hook_event_name"], time.monotonic()
            if name == "UserPromptSubmit":
                state = "working"
            else:
                answer = event.get("last_assistant_message") or answer
                failure = f"{event.get('error')}" if name == "StopFailure" else ""
                helpers = event.get("background_tasks") or event.get("session_crons")
                state = "helpers" if helpers else "done"
        now = time.monotonic()
        if now - status_at > STATUS_EVERY:
            status, status_at = hc_status(), now
            # Escape ends a turn without a hook; Claude then shows as no longer working.
            waiting = status == "blocked" or (state == "working" and status not in ("working", None))
            waiting_at = (waiting_at or now) if waiting else None
        idle = now - since
        if state == "done" and idle > SETTLE and status != "working":
            return failure, answer
        if state == "helpers" and idle > HELPER_LIMIT:
            return "background subagents did not finish in time", answer
        if state == "starting" and idle > PERSON_LIMIT:
            return "never started", answer
        if waiting_at and now - waiting_at > PERSON_LIMIT:
            return "interrupted, or a question was not answered in time", answer
        time.sleep(0.5)


def main():
    command = sys.argv[1:]
    if not trusted(Path.cwd().resolve()):
        print("[agent-run] folder not trusted in Claude yet, so no live view for this run", flush=True)
        os.execvp(command[0], [command[0], "--print", *command[1:]])

    events = Path(tempfile.mkdtemp(prefix="claude-run-once."))
    hook = {"type": "command", "command": f'cat >"$(mktemp "{events}/XXXXXXXX")"', "timeout": 10}
    settings = json.dumps({"hooks": {name: [{"hooks": [hook]}] for name in EVENTS}})

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    # Own process group in the foreground, as a shell would start it.
    claude = subprocess.Popen([command[0], "--settings", settings, *command[1:]], preexec_fn=os.setpgrp)
    os.tcsetpgrp(0, claude.pid)
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)

    failure, answer = "closed before it finished", ""
    try:
        failure, answer = supervise(claude, events)
    finally:
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        started = descendants(claude.pid)
        kill(claude.pid, signal.SIGTERM)
        try:
            claude.wait(8)
        except subprocess.TimeoutExpired:
            claude.kill()
            claude.wait()
        for pid in started if failure else ():
            kill(pid, signal.SIGTERM)
        shutil.rmtree(events, ignore_errors=True)
        try:
            os.tcsetpgrp(0, os.getpgrp())
            print(f"\n[agent-run] {'stopped: ' + failure if failure else 'answer'}\n{answer}", flush=True)
        except OSError:
            pass
        os._exit(1 if failure else 0)


main()
