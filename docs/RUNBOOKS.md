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

## 7. Restore `omp` Auth Backup

Latest backup dir: `~/.local/state/ai-setup-backups/omp-auth-20261223-140356` (mode `0600`).

```bash
BACKUP=~/.local/state/ai-setup-backups/omp-auth-20261223-140356
cp "$BACKUP/default-agent.db" ~/.omp/agent/agent.db
chmod 600 ~/.omp/agent/agent.db
rm -f ~/.omp/agent/agent.db-wal ~/.omp/agent/agent.db-shm
```

Same pattern for `spark-agent.db` -> `~/.omp/profiles/spark/agent/agent.db` if needed. Remember restoring `default-agent.db` re-enables the removed `anthropic` and `google-antigravity` OAuth entries.

## 8. Machine mesh (studio, air, mini)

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

Which agent gets which task is set in `home/AGENTS.md` (Model routing): difficulty first, then budget. `ai-usage --plan` shows the budget side: what is left of the 5 hour session, how much of each week (Claude, Gemini) or month (OpenCode) is used against how much of it has passed, and which agent to favour now. Claude's target runs a little behind an even pace to save some for late in the week; the curve is `BUDGETS` in `ai-usage`. Claude's figures come from its status line, so they only update while a Claude session is open on that Mac.

Dispatch to another machine:

```bash
agent-run pi-vibe "Reply with only: ok" --on studio
```

Studio first on the laptop: `export AGENT_RUN_ON=studio` in the laptop shell. Use `--local` to override once. `--cwd` is a path on the target machine.

Add named memory to a task: `agent-run claude "..." --project agent-system` (needs `~/projects/agent-memory-vault`).

## 9. Hermes jobs and memory

Jobs live in the private vault repo, so they need no rebuild: see `~/projects/agent-memory-vault/README.md`.
