{ config, lib, user, ... }:

{
  # Lightweight headless host profile for the Mac mini (angelias-mac-mini, 16GB M4).
  # Activate in flake.nix once Jaden confirms the mini's macOS username:
  #   mini = mkMini "<mini-macos-username>";
  #   mini-nozap = mkMiniNoZap "<mini-macos-username>";
  #
  # Uses lib.mkForce on homebrew.* to drop desktop/dev bloat from configuration.nix
  # while keeping the shared Nix/home-manager base (ripgrep, fd, fzf, jq, nvim,
  # herdr-core, Pi aliases/profiles/pinned extensions, ai-usage, AGENTS.md).
  # Note: Antigravity.app is omitted to keep this 16GB headless host lean; the
  # PATH entry for ~/.gemini/bin in home.nix is harmless if absent.

  homebrew.taps = lib.mkForce [ ];

  homebrew.brews = lib.mkForce [
    "herdr"      # TUI fallback alongside herdr-core (hc)
    "git"
    "fnm"        # Node runtime for Pi
    "gh"         # GitHub CLI
    "uv"         # Python tools + Hermes prerequisite
    "tmux"
    "tree"
    "ollama"     # Primary always-on small-model runtime (includes mlx-c backend)
  ];

  homebrew.casks = lib.mkForce [
    "claude-code@latest"
    "tailscale-app"
  ];

  # Always-on headless power policy.
  power = {
    sleep = {
      computer = "never";
      display = "never";
      harddisk = "never";
    };
    restartAfterPowerFailure = true;
    restartAfterFreeze = true;
  };

  # Enable SSH (Remote Login) declaratively.
  services.openssh.enable = true;

  # Wake on network access (not exposed directly under nix-darwin power.*).
  system.activationScripts.postActivation.text = lib.mkAfter ''
    if [ -x /usr/bin/pmset ]; then
      /usr/bin/pmset -a womp 1 >/dev/null 2>&1 || true
    fi
  '';

  # Manual macOS System Settings steps (cannot be set reliably by nix-darwin):
  # - Tailscale: run `tailscale set --ssh` (approve ACL if prompted) or add
  #   Studio/phone public keys to ~/.ssh/authorized_keys.
  # - Screen Sharing: System Settings -> General -> Sharing -> Screen Sharing
  #   (enable only over Tailscale if GUI recovery is ever needed).
  # - FileVault / Auto-login: keep FileVault enabled; note a power outage
  #   reboot will pause at pre-boot unlock unless `fdesetup authrestart` is used
  #   for planned restarts (do not store unlock passwords in dotfiles).
  # - Hermes bounded worker: install separately via official install.sh
  #   (`--non-interactive`) and provision OPENCODE_GO_API_KEY in ~/.hermes/.env
  #   (mode 0600, never committed).
  # - Ollama service: run `brew services start ollama` and pull only models from
  #   docs/MINI-MODELS.md (no model downloads during rebuild).
}
