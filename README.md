# dotfiles

nix-darwin + home-manager configuration for Jaden Behringer's Macs.

## Profiles

Profiles in `flake.nix` are keyed by macOS username (`whoami`), with optional `--no-zap` variants:

- Desktop (`jaden`): `jaden`, `jaden-full`, `jaden-nozap`, `jaden-full-nozap`
- Laptop / MacBook Air (`jadenbehringer`): `jadenbehringer`, `jadenbehringer-full`, `jadenbehringer-nozap`, `jadenbehringer-full-nozap`
- Mac mini: parameterized helper `mkMini` in `flake.nix` and `mini.nix` (activate once the mini's macOS username is confirmed)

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
     - Run `pi-vibe` and `/login opencode-go` (repeat for `pi-ios` and `pi-robotics`, or place `auth.json` mode `0600` in each `~/.pi/profiles/<name>/agent/`).
     - Create `~/.config/ai-setup/opencode-go.env` (mode `0600`) containing `export OPENCODE_GO_API_KEY='...'`.

6. **Post-rebuild checks (open a fresh terminal first):**
   ```bash
   which agy && agy --version
   claude --version
   pi --version
   hc --version && hc ls
   alias cc pi-vibe pi-ios pi-robotics
   ai-usage
   ```
   If running `Herdr.app`, open it once so it attaches to `herdr-core` (`hc`) and loads `~/.config/herdr-app/{settings.json,keys.json,themes/rose-pine-moon-selection.json}` and the `AI Usage` mod.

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

## Notes

- Never commit API keys, tokens, `auth.json`, or `*.env` files.
- `home.activation.piExtensions` pins `pi-subagents@0.91.0` (`pi-vibe`) and `simvyn@2.7.4` (`pi-ios`).
- `home.activation.herdrCore` installs `herdr-core` (`hc`) into `~/.local/bin/hc` if absent.
- `home.activation.uvTools` installs `mlx-whisper` and `trafilatura` via `uv`.
