#!/usr/bin/env python3
"""Run Claude Code or Antigravity (agy) in its live UI for one task, then close it.

Used by agent-run so a job can be watched and steered (Heeler, hc attach) without
lingering. Usage: live-run-once.py claude|agy <binary> [options...] <task>

It closes when the work is done and no background helper is left. Claude's hooks
report that; agy reports it to Herdr Core itself. Waiting on a person (a permission
prompt, Escape) has a time limit. Any early stop ends everything it started.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def minutes(name, default):
    return float(os.environ.get(name) or default) * 60


PERSON_LIMIT = minutes("LIVE_RUN_ONCE_PERSON_MINUTES", 10)
HELPER_LIMIT = minutes("LIVE_RUN_ONCE_HELPER_MINUTES", 120)
SETTLE = 3  # after a turn ends, time for a queued message to start another
STATUS_EVERY = 1.5
AGY_HOME = Path.home() / ".gemini/antigravity-cli"
APPROVAL = Path(__file__).resolve().with_name("approval.py")
# Nobody may be there to approve things, so Claude is refused instead of asked. It
# hears why and carries on. Risky commands go to the orchestrator (approval.py).
CLAUDE_SETTINGS = {
    "permissions": {"denyInsteadOfPrompting": True, "deny": ["AskUserQuestion"]},
    "autoMode": {
        "allow": [
            "$defaults",
            ("Git and files in the working repository: force pushes, history rewrites, git reset --hard, git clean,"
             " and deleting files are ordinary here. Jobs run in worktrees, so this is recoverable."),
        ]
    },
}
EVENTS = ("UserPromptSubmit", "Stop", "StopFailure")


def select_claude(binary):
    """Choose on the machine running the job, before checking folder trust."""
    account = os.environ.get("AGENT_RUN_CLAUDE_ACCOUNT", "auto")
    if account == "auto":
        result = subprocess.run([Path.home() / ".local/bin/ai-usage", "--claude-account"],
                                stdout=subprocess.PIPE, text=True, check=False)
        if result.returncode:
            sys.exit(result.returncode)
        account = result.stdout.strip()
    if account == "2":
        os.environ["CLAUDE_CONFIG_DIR"] = str(Path.home() / ".claude-2")
        os.environ.pop("CLAUDE_RATE_LIMITS_CACHE", None)
    elif account == "1":
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
    else:
        sys.exit("[agent-run] Invalid Claude account")
    print(f"[agent-run] Claude {account}", flush=True)
    if subprocess.run([binary, "auth", "status"], stdout=subprocess.DEVNULL, check=False).returncode:
        command = "claude2" if account == "2" else "claude"
        sys.exit(f"[agent-run] Sign in with {command} auth login")


def trusted_folders(agent):
    """Folders the person has accepted in the agent's own trust question."""
    try:
        if agent == "agy":
            return json.loads((AGY_HOME / "settings.json").read_text())["trustedWorkspaces"]
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
        projects = json.loads(config.read_text())["projects"]
        return [path for path, project in projects.items() if project.get("hasTrustDialogAccepted")]
    except (OSError, ValueError, KeyError):
        return []


def hc(command, *args):
    """Ask Herdr Core about this terminal."""
    binary = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
    terminal = os.environ.get("HC_TERMINAL_ID", "")
    try:
        return subprocess.run([binary, command, terminal, *args], capture_output=True, text=True, timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def hc_status(field="state"):
    """The status Herdr Core (and so Heeler) shows for this terminal, or None."""
    try:
        return (json.loads(hc("get", "--json")).get("status") or {}).get(field)
    except ValueError:
        return None


def accept_trust(accepted):
    """Answer Claude's folder trust question when a parent folder is trusted.

    Claude asks again at every git repository, and has no option to extend trust.
    Anything unexpected on screen is left for a person.
    """
    lines = [line.strip() for line in hc("read").splitlines()]
    inside = any(line.startswith("/") and any(str(p) in accepted for p in Path(line).parents) for line in lines)
    if "Trust this folder?" not in lines or not inside:
        return
    if "❯ Yes, I trust this folder" in lines:
        hc("keys", "enter")
    elif "❯ No, exit" in lines:
        hc("keys", "down")


def install_agy_guard():
    """agy only reads hooks from its config folder. This one does nothing outside a job."""
    ours, theirs = APPROVAL.with_name("agy-hooks.json"), Path.home() / ".gemini/config/hooks.json"
    if theirs.exists() and theirs.samefile(ours):
        return
    if theirs.exists():
        sys.exit(f"[agent-run] {theirs} already exists; add the hook from {ours} to it")
    theirs.unlink(missing_ok=True)
    theirs.parent.mkdir(parents=True, exist_ok=True)
    theirs.symlink_to(ours)


def descendants(root):
    out = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True, check=True).stdout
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


def supervise_claude(claude, events, accepted):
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
            if state == "starting" and status == "blocked":
                accept_trust(accepted)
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


def supervise_agy(agy):
    """Wait until agy should close. Returns why it failed, or ""."""
    # agy stays "working" while background commands or subagents run, and goes
    # "idle", not "done", after Escape.
    state, since = None, time.monotonic()
    while agy.poll() is None:
        now, status = time.monotonic(), hc_status()
        if status != state:
            state, since = status, now
        idle = now - since
        if state in ("done", "error") and idle > SETTLE:
            return "" if state == "done" else hc_status("msg") or "agy reported an error"
        if state != "working" and idle > PERSON_LIMIT:
            return "never started, interrupted, or a question was not answered in time"
        time.sleep(1)
    return "closed before it finished"


def agy_answer(options):
    """agy's last reply, from the conversation it names on exit."""
    found = re.findall(r"--conversation=([0-9a-f-]{36})", hc("read", "--lines", "20"))
    if not found:
        return "(answer not found; read the screen above)"
    path = AGY_HOME / "brain" / found[-1] / ".system_generated/logs/transcript_full.jsonl"
    try:
        steps = [json.loads(line) for line in path.read_text().splitlines()]
    except (OSError, ValueError):
        return "(answer not found; read the screen above)"
    replies = [s for s in steps if s.get("type") == "PLANNER_RESPONSE" and s.get("content")]
    answer = replies[-1]["content"] if replies else ""
    # agy silently picks another model when it does not have the one asked for.
    wanted = options[options.index("--model") + 1] if "--model" in options else None
    used = {s["model"] for s in steps if s.get("model")}
    if wanted and used - {wanted}:
        answer += f"\n[ran on {', '.join(sorted(used))}, not only {wanted}]"
    return answer


def main():
    agent, binary, *options, task = sys.argv[1:]
    if agent == "claude":
        select_claude(binary)
    prompt = ["--", task] if agent == "claude" else ["-i", task]
    folder, accepted = Path.cwd().resolve(), trusted_folders(agent)
    live = any(str(path) in accepted for path in (folder, *folder.parents))
    guard = {"type": "command", "command": f"python3 '{APPROVAL}' claude", "timeout": 1000}
    settings = {}
    if agent == "claude":
        settings = {**CLAUDE_SETTINGS, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [guard]}]}}
    else:
        install_agy_guard()
    if not live:
        print(f"[agent-run] {agent} does not trust this folder yet, so no live view for this run", flush=True)
        prompt = ["--print", "--", task] if agent == "claude" else ["-p", task]
        os.execvp(binary, [binary, "--settings", json.dumps(settings), *options, *prompt])

    events = Path(tempfile.mkdtemp(prefix="live-run-once."))
    if agent == "claude":
        hook = {"type": "command", "command": f'cat >"$(mktemp "{events}/XXXXXXXX")"', "timeout": 10}
        settings["hooks"].update({name: [{"hooks": [hook]}] for name in EVENTS})
    else:
        # Unlike Claude, agy asks again inside a trusted folder. Extend that trust
        # to this folder, for this session only.
        settings["trustedWorkspaces"] = [*accepted, str(folder)]
    options = ["--settings", json.dumps(settings), *options]

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    # Own process group in the foreground, as a shell would start it.
    # macOS also ships Python 3.9, before Popen supported process_group.
    group = {"process_group": 0} if sys.version_info >= (3, 11) else {"preexec_fn": os.setpgrp}
    child = subprocess.Popen([binary, *options, *prompt], **group)
    os.tcsetpgrp(0, child.pid)
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)

    failure, answer = "closed before it finished", ""
    try:
        if agent == "claude":
            failure, answer = supervise_claude(child, events, accepted)
        else:
            failure = supervise_agy(child)
    finally:
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        started = descendants(child.pid)
        kill(child.pid, signal.SIGTERM)
        try:
            child.wait(8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        for pid in started if failure else ():
            kill(pid, signal.SIGTERM)
        shutil.rmtree(events, ignore_errors=True)
        try:
            os.tcsetpgrp(0, os.getpgrp())
            if agent == "agy" and not failure:
                answer = agy_answer(options)
            print(f"\n[agent-run] {'stopped: ' + failure if failure else 'answer'}\n{answer}", flush=True)
        except OSError:
            pass
        os._exit(1 if failure else 0)


main()
