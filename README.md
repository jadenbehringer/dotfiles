# dotfiles

nix-darwin + home-manager configuration for Jaden Behringer's Macs.

## Profiles

Profiles in `flake.nix` are keyed by macOS username (`whoami`), with optional `--no-zap` variants:

- Desktop (`jaden`): `jaden`, `jaden-full`, `jaden-nozap`, `jaden-full-nozap`
- Laptop / MacBook Air (`jadenbehringer`): `jadenbehringer`, `jadenbehringer-full`, `jadenbehringer-nozap`, `jadenbehringer-full-nozap`
- Mac mini (`jadenbehringer`): `mini`, `mini-nozap`, built from `mini.nix`. Pass the name (`./rebuild.sh mini`), or `rebuild.sh` picks the laptop profile.

All profiles include `configuration.nix`, `auto-update.nix`, and `home.nix` (zsh, git, starship, neovim, wezterm, herdr TUI, `herdr-app`, `herdr-core`, Claude Code, Pi aliases/profiles/pinned extensions, `agy` on `PATH`, `ai-usage`, `claude-statusline`, `AGENTS.md` symlinks). `full.nix` adds desktop/GUI apps and VS Code configs.

## Fresh Laptop Bootstrap (MacBook Air, user `jadenbehringer`)

1. **Install Xcode Command Line Tools and Determinate Nix:**
   ```bash
   xcode-select --install
   curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
   ```
   Open a new terminal so `nix` is on `PATH`.

2. **Clone this repository:**
   ```bash
   mkdir -p ~/projects
   git clone git@github.com:jadenbehringer/dotfiles.git ~/projects/dotfiles
   cd ~/projects/dotfiles
   ```

3. **First rebuild (recommended safe pass first with `--no-zap`):**
   ```bash
   ./rebuild.sh full --no-zap
   ```
   Once you confirm no manually installed Homebrew packages need to stay, run the full synced pass:
   ```bash
   ./rebuild.sh full
   ```
   `rebuild.sh` picks `jadenbehringer-full` (or `jadenbehringer-full-nozap`) automatically from `whoami`.

4. **What to expect during rebuild:**
   - **sudo / Touch ID prompts:** Homebrew `.pkg` casks (for example Office and MacTeX) clear cached `sudo`, so expect multiple password prompts on the first run before Touch ID for sudo activates.
   - **Zap removals (without `--no-zap`):** `homebrew.onActivation.cleanup = "zap"` removes any Homebrew formula or cask not declared in `configuration.nix` / `full.nix` (including `cursor` / `grok-build-app` if still present on the laptop). Always run `--no-zap` first on an existing machine.
   - **Backups:** Existing `~/.zshrc`, `~/.config/herdr-app/*`, etc. are renamed to `*.before-home-manager` rather than blocking activation.
   - **Manual installs (not managed by Homebrew):** Xcode, MATLAB, Muse, Notability, Easy Learn, TestFlight, and other App Store / vendor apps listed in `full.nix`.

5. **Provision local-only credentials (never committed):**
   - Claude Code: run `claude` and log in to your `claude.ai` Pro subscription.
   - Antigravity: sign in via `Antigravity.app` (provides `~/.gemini/bin/agy`).
   - OpenCode Go for Pi and `ai-usage`:
     - Run `pi-vibe` and `/login opencode-go` (repeat for `pi-ios` and `pi-robotics`; `pi-desktop` shares the `pi-vibe` login, or place `auth.json` mode `0600` in each `~/.pi/profiles/<name>/agent/`).
     - Create `~/.config/ai-setup/opencode-go.env` (mode `0600`) containing `export OPENCODE_GO_API_KEY='...'`.
   - ChatGPT for GPT-6.2 Sol: in `pi-vibe`, run `/login openai` and choose **Sign in with ChatGPT**, not the API key or Codex options. The `sol` subagent and `agent-run pi-sol` share this sign-in. For orchestration, install Codex with `npm install -g @openai/codex` (not managed by Homebrew here), then use `codex login` and `codex-sol`. See the [routing and quota runbook](docs/RUNBOOKS.md#chatgpt-sol-and-claude-fallback).

6. **Post-rebuild checks (open a fresh terminal first):**
   ```bash
   which agy && agy --version
   claude --version
   pi --version
   hc --version && hc ls
   alias cc pi-vibe pi-ios pi-robotics pi-desktop
   codex-sol --version
   ai-usage
   ```
   If running `Herdr.app`, open it once so it attaches to `herdr-core` (`hc`) and loads `~/.config/herdr-app/{settings.json,keys.json,themes/rose-pine-moon-selection.json}` and the `AI Usage` mod. Then pick the Glass layout once with `herdr-app do layout.switch --name glass` (or Settings -> Look); the app remembers it.

## Pulling Updates Later

```bash
cd ~/projects/dotfiles
git fetch origin
git status
git pull --ff-only origin main
./rebuild.sh full --no-zap   # or: ./rebuild.sh full
```

To rebuild a host-named profile explicitly:

```bash
./rebuild.sh <profile> [--no-zap]
```

## Mac mini Bootstrap (Lightweight Headless, `angelias-mac-mini`)

The mini uses `mini.nix` (core CLI, `herdr`, `herdr-core`, Pi, Claude Code, `tailscale-app`, `ollama`, always-on power policy, SSH enabled; no Office/CAD/browsers/heavy GUI apps). See `docs/MINI-MODELS.md` for the 16GB always-on small-model roster.

Once on the mini:

1. **Check username and enable SSH access:**
   ```bash
   whoami; hostname; sw_vers; sysctl -n machdep.cpu.brand_string hw.memsize
   tailscale set --ssh   # approve ACL if prompted
   # Or add the Studio/phone public keys to ~/.ssh/authorized_keys
   ```
2. **Install Xcode CLT + Determinate Nix, clone dotfiles, and rebuild (safe pass first):**
   ```bash
   xcode-select --install
   curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
   mkdir -p ~/projects
   git clone https://github.com/jadenbehringer/dotfiles.git ~/projects/dotfiles
   cd ~/projects/dotfiles
   ./rebuild.sh mini --no-zap   # then ./rebuild.sh mini once confirmed
   ```
3. **Manual macOS Settings checks:**
   - Screen Sharing: System Settings -> General -> Sharing -> Screen Sharing (only over Tailscale if needed).
   - FileVault: keep enabled; use `fdesetup authrestart` for planned reboots if unattended restart is needed.
   - Start Ollama (`brew services start ollama`) and pull only the models needed from `docs/MINI-MODELS.md`.
4. **Post-rebuild checks:**
   ```bash
   pmset -g | grep -E 'sleep|autorestart|womp'
   ollama --version && ollama list
   claude --version && pi --version && hc --version
   herdr --version && tailscale status
   ```

## Notes

- Never commit API keys, tokens, `auth.json`, or `*.env` files.
- `home.activation.piExtensions` pins `pi-subagents@0.91.0` (`pi-vibe`) and `simvyn@2.7.4` (`pi-ios`).
- `pi-desktop` drives Mac apps through `~/.local/bin/desk` (`desk help`). Its terminal needs Accessibility and Screen Recording under Privacy & Security.
- `home.activation.herdrCore` installs `herdr-core` (`hc`) into `~/.local/bin/hc` if absent.
- `home.activation.piInstall` installs Pi into `~/.local/bin/pi` if absent, adding Node through `fnm` first if needed.
- `home.activation.uvTools` installs `mlx-whisper` and `trafilatura` via `uv`.
