# AI Setup Runbooks

Short, copy-paste operational procedures. Never commit secrets.

## 1. Deploy MacBook Air (`jadenbehringer`)

```bash
xcode-select --install
curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
# Open a new shell, then:
mkdir -p ~/projects
git clone git@github.com:jadenbehringer/dotfiles.git ~/projects/dotfiles
cd ~/projects/dotfiles
./rebuild.sh full --no-zap
# Verify, then run full pass if comfortable with zap removals:
./rebuild.sh full
```

Post-checks: `which agy`, `claude --version`, `pi --version`, `hc --version`, `ai-usage`.

## 2. Deploy Mac mini (`angelias-mac-mini`, once username known)

On the mini:

```bash
whoami; hostname; sw_vers; sysctl -n machdep.cpu.brand_string hw.memsize
tailscale set --ssh
```

On Studio, uncomment in `flake.nix` (replace `<user>` with `whoami`), commit, and push:

```nix
mini = mkMini "<user>";
mini-nozap = mkMiniNoZap "<user>";
```

Back on the mini:

```bash
xcode-select --install
curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
mkdir -p ~/projects
git clone git@github.com:jadenbehringer/dotfiles.git ~/projects/dotfiles
cd ~/projects/dotfiles
./rebuild.sh mini --no-zap
./rebuild.sh mini
brew services start ollama
```

See `docs/MINI-MODELS.md` for model pulls (keep resident <= 8 GB).

## 3. Phone Pairing (Herdr & Heeler over Tailscale)

Run on the Mac the phone should connect to, as the account it should sign in to.

1. Turn on System Settings -> General -> Sharing -> Remote Login.
2. Sign in to Tailscale on the Mac and the iPhone with the same account.
3. Keep Tailscale SSH off. It answers port 22 on the Tailscale address and never reads `~/.ssh/authorized_keys`, so Heeler cannot enroll its key:

   ```bash
   tailscale set --ssh=false
   ```

   If you reach this Mac through Tailscale SSH, add that machine's public key to `~/.ssh/authorized_keys` first.
4. In a normal terminal window (at least 60x30):

   ```bash
   npx -y heeler-pair@latest --address "$(tailscale ip -4)"
   ```

Keep only the Tailscale address checked, press Enter, then in Heeler open Hosts -> Scan to Pair within 2 minutes. The Mac must be awake to accept connections.

## 4. Revoke Phone Key

On Studio (and mini, if added):

```bash
sed -i '' '/jaden-phone-steering-2026-12-23/d' ~/.ssh/authorized_keys
rm -f ~/.ssh/id_ed25519_phone ~/.ssh/id_ed25519_phone.pub
```

Also remove the device in the Tailscale admin console if lost.

## 5. Rotate OpenCode Go Key

1. Generate a new key on `opencode.ai` and revoke the old key after updating below.
2. Update local files (never commit, keep mode `0600`):
   - `~/.config/ai-setup/opencode-go.env` (`export OPENCODE_GO_API_KEY='...'`)
   - `~/.pi/profiles/{vibe,ios,robotics}/agent/auth.json` (or run `/login opencode-go` in each profile)
   - `~/.hermes/.env` (`OPENCODE_GO_API_KEY=...`)
3. Verify: `source ~/.config/ai-setup/opencode-go.env && ai-usage --refresh` and `agent-run pi-vibe "Reply with only: ok"`.

### Allowed OpenCode models

`home/.pi/models.json` is linked into every Pi agent folder. It sends the OpenCode providers to a dead address and gives only Hy4 Flash and DeepSeek flash the real one, so every other model, also a new one, fails before it costs anything. To allow another, copy its entry from `~/.pi/profiles/vibe/agent/models-store.json` into `models`.

## 6. Recover `herdr-core` (`hc`)

```bash
hc server status
hc server restart   # keeps/recovers kept terminals
hc ls --all
```

If missing or corrupted, reinstall without touching running TUI `herdr`:

```bash
curl -fsSL https://releases.herdr.dev/core/install.sh | sh
hc --version
```

## 7. Machine mesh (studio, air, mini)

The Studio is the hub. Other machines send work to it.

```bash
cd ~/projects/dotfiles
./scripts/setup-machine-aliases.sh --air-host <air-tailscale-name> --mini-user <mini-whoami>   # preview
./scripts/setup-machine-aliases.sh --air-host <air-tailscale-name> --mini-user <mini-whoami> --apply
ssh studio true                      # needs SSH already enabled and your key accepted
hc machine add studio --name studio  # on the laptop
```

Pi, Claude and Antigravity (`agy`) lanes run in their live UI, so you can watch and steer them from Heeler's Agents tab or `hc attach`. Each session closes when the task and its background helpers are done (`home/.pi/extensions/run-once.ts`, `home/.local/share/agent-run/live-run-once.py`). One waiting on a person (after Escape, say) closes after 10 minutes; `hc kill <name>` stops one now, helpers included.

- Claude and `agy` run without a live view in a folder they have not been told to trust. Accepting once in a parent such as `~/projects` covers everything inside it, git repositories included: `agent-run` answers the trust question for those.
- Jobs never ask you for permission. Pushes to branches, deletes and ordinary commands just run. Pushes and PR merges to `main` or `master`, deploys, migrations, publishing, infrastructure and secret changes, `sudo`, and deleting a whole home folder pause the job and go to whoever started it, normally Opus, to approve or deny. The rules are in `home/.local/share/agent-run/approval.py`; after changing them run `python3 -m unittest discover home/.local/share/agent-run`.
- The rules read shell commands. They do not see a deploy hidden inside another script, or one made through an MCP tool. Claude's own auto mode check still refuses some of those; Pi and `agy` have no second check.
- Subagents inside a session have no row of their own. Open the parent to see them (`/subagents-fleet` in Pi).
- Another machine needs this repo pulled and `~/.dotfiles` in place before it can take these jobs.

The routing rules in `home/AGENTS.md` prioritize difficulty, then budget. `ai-usage --plan` compares Claude, Gemini, OpenCode Go, and ChatGPT usage against time to reset. The OpenCode Go row covers `pi-vibe`, `pi-ios`, `pi-robotics`, and `pi-desktop`.

Dispatch to another machine:

```bash
agent-run pi-vibe "Reply with only: ok" --on studio
```

Studio first on the laptop: `export AGENT_RUN_ON=studio` in the laptop shell. Use `--local` to override once. `--cwd` is a path on the target machine.

Add named memory to a task: `agent-run claude "..." --project agent-system` (needs `~/projects/agent-memory-vault`).

### Team runs (experiment)

A few equal peers work on one goal without a boss: any peer may recruit, pause, wake or retire another and correct the shared board. The idea is from SMAT (arXiv:2612.34628), an unreviewed preprint. Use it for long work that splits up and has objective tests, not for small tasks, judgment calls or anything irreversible.

```bash
cd "$(agent-worktree <slug>)"    # start on a branch, with the files it needs committed
agent-run team "<goal, and how to tell it is reached>"
```

It starts one peer on Claude Sonnet at medium effort (`--lane` for another), on the account with the most room. There is no time or quota limit: it runs until a peer declares the goal reached with `teamctl finish`. If everyone leaves before that, a new peer carries on, unless the last one closed no claim. Then the run stops and says so. At most 4 peers work at once (`--max-peers`). Peers share the folder and may edit only what they claimed; `--worktrees` gives each recruit its own worktree instead (`agent-worktree --done <run>-<peer>` removes it afterwards).

A peer says how difficult a recruit's work is, and `teamctl` picks the lane from ability and `ai-usage --plan`. The first group with a lane at `USE MORE` or `ON PACE` wins, then the most room inside it (`ABLE` in `teamctl`):

| Work | First | Then | Last |
|---|---|---|---|
| easy | `pi-vibe` | `agy`, `claude-sonnet` | `pi-sol` |
| medium | `pi-vibe`, `agy` | `claude-sonnet`, `pi-sol` | `claude` (Opus) |
| hard | `agy`, `pi-sol` | `claude` | |
| critical | `claude` | | |

If all of them run short, the one with the most room is used. `teamctl lanes` shows the current choice.

- It waits like any other job, and exit code 3 means a peer is paused on a risky command. `--bg` returns at once; `agent-run wait <address>` picks it up again. `hc kill <address>` stops the whole team.
- Peers are ordinary `agent-run` jobs in Heeler. Look in with `teamctl --run <team-name> board` (`--all` for retired notes, `--log` for every change). You can also `post`, `edit`, `wake` and `retire`.
- Lanes at `WAIT`, `KEEP BACK`, `USED UP` or `UNKNOWN` are never used. A lane at `SESSION LOW` or `WEEK LOW` takes only a job marked `--small`.
- Claims are checked between peers, not against the files they really edit, and evidence is what the peer wrote. Read the diff and run the tests yourself.
- Runs stay on this machine, in `~/.local/state/agent-run/teams/<team-name>`. `log.jsonl` is append-only, by a macOS file flag too: to delete a run, first `chflags nouappend` it.

Tests: `python3 -m unittest discover home/.local/share/agent-run`.

### Two Claude accounts

Run `claude2 auth login` once per Mac and select the second subscription. Open `claude2` in a trusted project and send a message to populate its usage. Use `claude` or `cc` for account 1 and `claude2` or `cc2` for account 2. The `cc` shortcuts enable Remote Control and bypass tool permission prompts. Resume a session with the command that started it.

Both profiles share user settings, instructions and local skills. Each account has its own history, project memory, synced skills, plugins, connectors and folder trust. Start inside the project to save trust for that repository. Claude asks again every time you start in your home directory because trust there lasts for one session.

For new jobs, `agent-run claude "…"` chooses the account furthest behind its own weekly target on the machine running the job. Both targets reach 100% at reset. Automatic selection skips exhausted weeks and sessions below 10% remaining. Use `--account 1` or `--account 2` to pin a job. `ai-usage --claude-account` prints the automatic choice.

The Heeler sidebar and `ai-usage --plan` ask each account with `claude -p /usage`, which calls no model, at most every three minutes. If that fails they show the last reading from that account's status line, with its age.

### ChatGPT Sol and Claude fallback

On each machine that runs Sol, use `/login openai` in `pi-vibe` and choose **Sign in with ChatGPT**. Do not store a pay-as-you-go key under `openai` for this setup. Check worker access with `pi --agent-dir ~/.pi/profiles/vibe/agent auth check --provider openai --json`. Expect ready with OAuth. If refresh fails, check connectivity and sign in again if needed.

- Run `codex login` with ChatGPT, then `codex-sol` for GPT-6.2 Sol high orchestration. Bring the goal, decisions, worktrees, live job addresses and remaining checks into the new session. Like `cc`, it runs without prompts or a sandbox; the workers it starts still pause on risky commands. Plain `codex` keeps its usual model and prompts.
- Run `agy-helium` for Gemini Helium High orchestration when Claude and ChatGPT are low or unavailable (same handoff). It unsets `GEMINI_API_KEY` and `GOOGLE_API_KEY` and skips permission prompts, like `cc` and `codex-sol`; workers started via `agent-run` still pause on risky commands. Plain `agy` keeps its usual model and prompts.
- Run `agent-run pi-sol "<bounded hard task>"` for a Heeler worker or `/run sol "<bounded hard task>"` inside `pi-vibe`. Ordinary workers use OpenCode Go at high thinking.

`ai-usage --plan` and the sidebar ask the signed-in Codex for its five-hour and weekly limits (`codex app-server`, no model call), at most every three minutes. If that fails they use the latest limits in the session logs under `$CODEX_HOME/sessions` (default `~/.codex/sessions`). It is a budgeting signal for Pi, whose separate OAuth connection may have different limits. No transcript is sent. For a manual reading use the [ChatGPT Usage dashboard](https://chatgpt.com/settings/usage). If it shows usage percentages and reset times, record the visible windows together (percent **used**, not left, and actual reset time with time zone):

```bash
ai-usage --record-chatgpt 5h 24 "<session reset ISO timestamp>" \
         --record-chatgpt 7d 42 "<weekly reset ISO timestamp>"
ai-usage --plan
```

Use `month` instead of `7d` if the dashboard gives a monthly window. Omit windows the dashboard does not show and don't guess figures or treat `UNKNOWN` as headroom. The newer of the manual and Codex readings wins without combining windows; it expires after one hour or when any recorded window resets. `--refresh` does not fetch ChatGPT usage. The Heeler dispatch and native subagent commands are explicit; check the plan or dashboard before launching a worker. Like Gemini, ChatGPT is paced to be used up by its reset, with nothing held back.

## 8. Hermes jobs and memory

Jobs live in the private vault repo, so they need no rebuild: see `~/projects/agent-memory-vault/README.md`.
