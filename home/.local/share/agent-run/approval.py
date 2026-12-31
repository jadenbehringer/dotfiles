#!/usr/bin/env python3
"""Pass risky commands from an agent-run job up to whoever started it.

Inside a job (AGENT_RUN_JOB=1), each agent asks here before a shell command:
  approval.py claude|agy   hook: tool call on stdin, decision on stdout
  approval.py pi           command on stdin, {"allow", "reason"} on stdout
Normal commands pass. Deploys, migrations, pushes to main and the like wait as a label on
the job's Herdr Core terminal, which also works for jobs on other machines.

For the orchestrator, used by agent-run:
  approval.py wait <job>                       until it ends (its exit code) or asks (3)
  approval.py decide <job> <id> yes|no [note]  answer a request, print what to wait for next
A team's job (teamctl) also passes on what its peers ask.
"""
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ANSWER_LIMIT = float(os.environ.get("AGENT_RUN_APPROVAL_MINUTES") or 15) * 60
NEEDS_APPROVAL = 3

# --- What counts as risky ----------------------------------------------------

SHELLS = {"bash", "sh", "zsh", "dash"}
SCRIPT_RUNNERS = SHELLS | {"python", "python3", "node", "tsx", "ts-node", "ruby", "deno", "source", "."}
TASK_RUNNERS = {"npm", "pnpm", "yarn", "bun", "make", "just", "task", "rake", "rails", "nx", "turbo", "gradle", "gradlew"}
# Commands that only run another command, with the words to skip.
WRAPPERS = [
    r"(command|exec|nohup|time|nice|builtin|caffeinate|xargs)( -\S+)*",
    r"timeout( -\S+)* \S+",
    r"env( -\S+| \w+=\S*)*",
    r"(npx|bunx|pnpx|uvx)( -\S+)*",
    r"(npm|pnpm|yarn) (exec|dlx)( -\S+)*",
    r"(uv|poetry|pipenv|bundle) (run|exec)",
    r"(doppler|op|infisical|dotenvx) run( -\S+)*",
    r"python3? -m",
    r"\w+=\S*",
]
RULES = [
    ("runs as administrator", r"(sudo|doas)\b"),
    ("deploy", r"(wrangler|cf|vercel|netlify|firebase|fly|flyctl|railway|render|heroku|sst|serverless|sls|amplify|eb|dokku|kamal|cap|convex|modal|gcloud|aws|az|sam|copilot|supabase|pulumi|cdk|npm|gh)\b.* (deploy|promote|publish|rollback|redeploy)\b"),
    ("deploy", r"(wrangler|serverless|sls|cap|kamal|modal|railway) (up|publish|delete|rollback|triggers|versions)\b"),
    ("deploy", r"vercel( --\S+)*$"),
    ("deploy", r"(fastlane|eas (submit|update)|xcrun altool|ansible-playbook)\b"),
    ("infrastructure change", r"(terraform|tofu|terragrunt|pulumi|cdk)\b.* ?\b(apply|destroy|up|import|taint)\b"),
    ("infrastructure change", r"kubectl\b.* (apply|create|delete|replace|patch|scale|rollout|edit|drain|set)\b"),
    ("infrastructure change", r"helm\b.* (install|upgrade|uninstall|rollback)\b"),
    ("cloud deletion", r"(aws|gcloud|az|gsutil|wrangler|fly|flyctl|heroku|cf)\b.* (delete\S*|destroy|terminate\S*|remove|rm|rb|purge)\b"),
    ("secret change", r"(wrangler|gh|fly|flyctl|supabase|vercel|heroku)\b.* (secrets?|env|config:set)( (put|set|add|rm|remove|delete|bulk|import|unset)\b|$)"),
    ("publish", r"(npm|pnpm|yarn|bun|cargo|poetry|uv|gem) (publish|push)\b|twine upload|docker\b.* push\b|gh release (create|delete)\b"),
    ("database migration", r"prisma\b.* (migrate (deploy|reset|dev|resolve)|db push|db execute)\b"),
    ("database migration", r"supabase\b.* (db (push|reset)|migration (up|down|repair))\b"),
    ("database migration", r"wrangler\b.* d1 (migrations apply|execute|delete|time-travel)\b"),
    ("database migration", r"drizzle-kit\b.* (push|migrate|drop)\b"),
    ("database migration", r"(alembic|flask db) (upgrade|downgrade|stamp)\b"),
    ("database migration", r"(knex|sequelize|sequelize-cli|typeorm|node-pg-migrate|dbmate|goose|migrate|flyway|liquibase|atlas|sqlx)\b.*\b(migrate|migrations?:run|migrations?:revert|up|down|latest|rollback|update|apply|clean|drop)\b"),
    ("database migration", r"(python3? )?\S*manage\.py (migrate|flush)\b|(rails|rake) db:(migrate|drop|reset|rollback|schema:load)"),
    ("database change", r"(?i:(psql|mysql|mongosh|turso|sqlcmd)\b.*\b(drop|truncate|alter|delete from|update \S+ set|dropDatabase|deleteMany)\b)"),
    ("merges into the base branch", r"gh pr merge\b"),
    ("approval of another job", r"agent-run approve\b|hc label\b|\S*approval\.py decide\b"),
]
MAIN_BRANCHES = {"main", "master"}
HARMLESS = re.compile(r" (--dry-run\S*|--help|-h|--version|help|status|--local)( |$)")
RISKY_NAME = re.compile(r"(?i)(^|[^a-z])(deploy\w*|migrat\w*|rollback|publish|release)([^a-z]|$)")
SAFE_NAME = re.compile(r"(?i)test|spec|generate|create|new|status|check|lint|build|plan|dry|preview")


def split(command):
    """The simple commands in a shell command line, each as a list of words."""
    # Text written to a file is not run, unless a shell or database reads it.
    command = re.sub(r"(?ms)^(?!.*\b(?:bash|sh|zsh|ssh|psql|mysql)\b)(.*<<-?\s*(['\"]?)(\w+)\2.*?)\n.*?^\s*\3$", r"\1", command)
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    try:
        tokens = list(lexer)
    except ValueError:  # unbalanced quotes: fall back to a rough split
        tokens = re.findall(r"[;&|()\n]+|[^\s;&|()]+", command)
    commands, words = [], []
    for token in tokens + [";"]:
        if token and set(token) <= set(";&|()\n"):
            commands.append(words)
            words = []
        else:
            words.append(token)
    return [words for words in commands if words]


class Place:
    """The folder and branch a command runs on, followed through cd and git switch."""

    def __init__(self, folder):
        self.folder, self.branch = Path(folder or ".").expanduser(), None

    def git(self, *args):
        try:
            result = subprocess.run(["git", "-C", str(self.folder), *args], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return ""
        return result.stdout.strip() if result.returncode == 0 else ""

    def follow(self, words):
        if words[0] == "cd" and len(words) > 1:
            self.folder, self.branch = self.folder / Path(words[1]).expanduser(), None
        elif words[:2] in (["git", "checkout"], ["git", "switch"]) and "--" not in words:
            names = [word for word in words[2:] if not word.startswith("-")]
            if names:
                self.branch = names[0]


def pushes_to_main(args, place):
    """Whether git with these arguments updates main (or master) on a remote."""
    here = Place(place.folder)
    here.branch = place.branch
    while args and args[0].startswith("-"):
        if args[0] == "-C" and len(args) > 1:
            here = Place(place.folder / Path(args[1]).expanduser())
        args = args[2:] if args[0] in ("-C", "-c", "--git-dir", "--work-tree") else args[1:]
    if args[:1] != ["push"]:
        return False
    names, options, args = [], set(), args[1:]
    while args:
        if args[0].startswith("-"):
            options.add(args[0])
            args = args[2:] if args[0] in ("-o", "--push-option", "--repo", "--receive-pack", "--exec") else args[1:]
        else:
            names.append(args[0])
            args = args[1:]
    if options & {"--all", "--branches", "--mirror"}:
        return True
    current = here.branch or here.git("symbolic-ref", "--short", "HEAD")
    targets = []
    for ref in names[1:]:
        target = ref.lstrip("+").split(":")[-1]
        if target in ("HEAD", "@") or "git branch --show-current" in target or "--abbrev-ref HEAD" in target:
            target = current
        targets.append(target)
    if not targets:
        if "--tags" in options:
            return False
        remote = here.git("rev-parse", "--abbrev-ref", f"{current}@{{push}}")
        targets = [remote.partition("/")[2] or current]
    # An unknown target is worth a look; an ordinary branch is not.
    return any(not t or "$" in t or t.removeprefix("refs/heads/") in MAIN_BRANCHES for t in targets)


def risk(command, folder=None):
    """Why a shell command needs approval, or None."""
    return risk_in(command, Place(folder), 0)


def risk_in(command, place, depth):
    if depth > 4:
        return None
    for words in split(command):
        for word in words:
            for inner in re.findall(r"\$\((.+?)\)|`(.+?)`", word, re.S):
                if reason := risk_in(inner[0] or inner[1], place, depth + 1):
                    return reason
        if reason := risk_of(words, place, depth):
            return reason
        place.follow(words)
    return None


def risk_of(words, place, depth):
    while words and words[0] in {"!", "{", "}", "if", "then", "else", "do", "while", "until"}:
        words = words[1:]
    line = " ".join(words)
    for wrapper in WRAPPERS:
        if match := re.match(rf"(?:{wrapper}) +(--( |$))?", line):
            skip = len(match.group().split())
            return risk_of(words[skip:], place, depth) if words[skip:] else None
    if not words:
        return None
    program = os.path.basename(words[0])
    args = words[1:]
    line = " ".join([program, *args])
    plain = [arg for arg in args if not arg.startswith("-")]

    if program in SHELLS and any(re.fullmatch(r"-\w*c", arg) for arg in args):
        return risk_in(plain[0], place, depth + 1) if plain else None
    if program == "eval":
        return risk_in(" ".join(args), place, depth + 1)
    if program == "ssh" and len(plain) > 1:
        return risk_in(" ".join(plain[1:]), place, depth + 1)
    if program in {"docker", "docker-compose", "kubectl"} and {"exec", "run"} & set(args):
        for start in range(1, len(args)):
            if reason := risk_of(args[start:], place, depth):
                return reason
    if program == "rm" and any(re.match(r"-\w*[rR]", arg) or arg == "--recursive" for arg in args):
        home = str(Path.home())
        whole = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", "$HOME/*", home, home + "/", home + "/projects", "~/projects"}
        if whole & set(args):
            return "deletes a whole home or system folder"
    if HARMLESS.search(line + " "):
        return None
    if program == "git" and pushes_to_main(args, place):
        return "pushes to main"
    for reason, pattern in RULES:
        if re.match(pattern, line):
            return reason

    names = []
    if program in TASK_RUNNERS:
        names = [arg for arg in plain if arg != "run"][:1]
    elif program in SCRIPT_RUNNERS:
        names = plain[:1]
    elif "/" in words[0]:
        names = [program]
    for name in map(os.path.basename, names):
        if RISKY_NAME.search(name) and not SAFE_NAME.search(name):
            return f"runs {name}"
    return None


# --- Asking and answering, through labels on the job's terminal --------------


def hc(*args):
    binary = shutil.which("hc") or str(Path.home() / ".local/bin/hc")
    return subprocess.run([binary, *args], capture_output=True, text=True, timeout=30)


def info(job):
    result = hc("get", job, "--json")
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise RuntimeError(result.stderr.strip() or f"cannot read {job}") from None


def ask(command, reason, cwd):
    """Wait for the orchestrator. Returns (allowed, explanation)."""
    job, request = os.environ.get("HC_TERMINAL_ID", ""), secrets.token_hex(3)
    label, answer = f"ask-{request}", f"answer-{request}"
    try:
        hc("label", job, f"{label}=" + json.dumps({"reason": reason, "cwd": cwd, "command": command[:3000]})).check_returncode()
        deadline = time.monotonic() + ANSWER_LIMIT
        while time.monotonic() < deadline:
            verdict = info(job)["labels"].get(answer)
            if verdict:
                hc("label", job, f"{label}=", f"{answer}=")
                yes, _, note = verdict.partition(":")
                return yes == "yes", note
            time.sleep(2)
        hc("label", job, f"{label}=")
        return False, "the orchestrator did not answer in time"
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        return False, f"could not reach the orchestrator ({error})"


def review(command, cwd=""):
    """None if the command is not risky, else (allowed, message for the agent)."""
    reason = risk(command, cwd)
    if not reason:
        return None
    allowed, note = ask(command, reason, cwd)
    if allowed:
        return True, "The orchestrator approved this command. " + note
    return False, (
        f"The orchestrator did not approve this command ({reason}): {note or 'no reason given'}. "
        "Do not try to get the same effect another way. Finish what you can and report this."
    )


def hook(agent):
    event = json.load(sys.stdin)
    if agent == "claude":
        command = event["tool_input"].get("command", "")
    else:
        command = event["toolCall"]["args"].get("CommandLine", "")
        event["cwd"] = event["toolCall"]["args"].get("Cwd") or event.get("cwd", "")
    verdict = review(command, event.get("cwd", ""))
    if verdict is None:
        return
    decision, reason = "allow" if verdict[0] else "deny", verdict[1]
    if agent == "claude":
        output = {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}
        print(json.dumps({"hookSpecificOutput": output}))
    else:
        print(json.dumps({"decision": decision, "reason": reason}))


def result(job):
    """What a finished job reported."""
    # The screen holds the whole session; the answer follows the last marker.
    screen = hc("read", job, "--lines", "2000").stdout
    marker = max(screen.rfind("\n[agent-run] "), 0)
    return re.sub(r"\n{3,}", "\n\n", screen[marker:]).strip()


def peers(job):
    """The live jobs of a team, by address."""
    rows = json.loads(hc("ls", "--json").stdout or "{}").get("terminals", [])
    return [row["address"] for row in rows if row.get("parent") == job and row["state"] == "live"]


def open_requests(job, state):
    labels = state["labels"]
    return [(job, state["name"], k[4:], json.loads(v)) for k, v in labels.items()
            if k.startswith("ask-") and f"answer-{k[4:]}" not in labels]


def wait(job):
    while True:
        state = info(job)
        if state["state"] != "live":
            break
        asks = open_requests(job, state)
        for peer in peers(state["address"]) if "team" in state["labels"] else ():
            asks += open_requests(peer, info(peer))
        if asks:
            for asker, name, request, ask_ in asks:
                print(f"[agent-run] {name} needs approval: {ask_['reason']}\n  folder:  {ask_['cwd']}\n  command: {ask_['command']}")
                print(f"  agent-run approve {asker} {request}\n  agent-run deny {asker} {request} \"why\"")
            print("The job is paused. Each of these answers it, then waits for the job again.")
            return NEEDS_APPROVAL
        time.sleep(2)
    print(result(job))
    return 1 if state["exit_code"] is None or state["reason"] == "killed" else state["exit_code"]


def decide(job, request, verdict, note=""):
    labels = info(job)["labels"]
    if f"ask-{request}" not in labels:
        raise RuntimeError(f"{job} has no open request {request}")
    hc("label", job, f"answer-{request}={verdict}:{note}").check_returncode()
    print(labels.get("team-of", job))


def main():
    mode, *args = sys.argv[1:]
    if mode in ("claude", "agy"):
        hook(mode)
    elif mode == "pi":
        verdict = review(sys.stdin.read(), os.getcwd()) or (True, "")
        print(json.dumps({"allow": verdict[0], "reason": verdict[1]}))
    elif mode == "wait":
        sys.exit(wait(*args))
    elif mode == "decide":
        decide(*args)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(f"agent-run: {error}")
