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

Which agent gets which task is set in `home/AGENTS.md` (Model routing): difficulty first, then budget. `ai-usage --plan` compares Claude, Gemini, OpenCode Go, and ChatGPT usage against time to reset. Claude's target runs a little behind even pace; its figures only update while a Claude session is open on that Mac. The OpenCode Go row covers `pi-vibe`, `pi-ios`, `pi-robotics`, and `pi-desktop`.

Dispatch to another machine:

```bash
agent-run pi-vibe "Reply with only: ok" --on studio
```

Studio first on the laptop: `export AGENT_RUN_ON=studio` in the laptop shell. Use `--local` to override once. `--cwd` is a path on the target machine.

Add named memory to a task: `agent-run claude "..." --project agent-system` (needs `~/projects/agent-memory-vault`).

### ChatGPT Sol and Claude fallback

On each machine that runs Sol, use `/login openai` in `pi-vibe` and choose **Sign in with ChatGPT**. Do not store a pay-as-you-go key under `openai` for this setup. Check worker access with `pi --agent-dir ~/.pi/profiles/vibe/agent auth check --provider openai --json`. Expect ready with OAuth. If refresh fails, check connectivity and sign in again if needed.

- Run `codex login` with ChatGPT, then `codex-sol` for GPT-6.2 Sol high orchestration. Bring the goal, decisions, worktrees, live job addresses and remaining checks into the new session. Like `cc`, it runs without prompts or a sandbox; the workers it starts still pause on risky commands. Plain `codex` keeps its usual model and prompts.
- Run `agent-run pi-sol "<bounded hard task>"` for a Heeler worker or `/run sol "<bounded hard task>"` inside `pi-vibe`. Ordinary workers use OpenCode Go at high thinking.

`ai-usage --plan` and the sidebar use the latest five-hour and weekly Codex limits from local session logs under `$CODEX_HOME/sessions` (default `~/.codex/sessions`). The reading updates with Codex activity. It is a budgeting signal for Pi, whose separate OAuth connection may have different limits. No transcript is sent. For a manual reading use the [ChatGPT Usage dashboard](https://chatgpt.com/settings/usage). If it shows usage percentages and reset times, record the visible windows together (percent **used**, not left, and actual reset time with time zone):

```bash
ai-usage --record-chatgpt 5h 24 "<session reset ISO timestamp>" \
         --record-chatgpt 7d 42 "<weekly reset ISO timestamp>"
ai-usage --plan
```

Use `month` instead of `7d` if the dashboard gives a monthly window. Omit windows the dashboard does not show and don't guess figures or treat `UNKNOWN` as headroom. The newer of the manual and Codex readings wins without combining windows; it expires after one hour or when any recorded window resets. `--refresh` does not fetch ChatGPT usage. The Heeler dispatch and native subagent commands are explicit; check the plan or dashboard before launching a worker. Like Gemini, ChatGPT is paced to be used up by its reset, with nothing held back.

## 8. Hermes jobs and memory

Jobs live in the private vault repo, so they need no rebuild: see `~/projects/agent-memory-vault/README.md`.
