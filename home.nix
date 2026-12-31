{ config, pkgs, lib, user, ... }:

let
  dotfiles = "${config.home.homeDirectory}/.dotfiles";
in

{
  home.username = user;
  home.homeDirectory = "/Users/${user}";
  home.stateVersion = "26.05";
  home.packages = with pkgs; [
    ripgrep   # fast search
    fd        # fast find
    fzf       # fuzzy finder
    jq        # json on the command line
    lazygit
    neovim
  ];
  home.sessionVariables = {
    EDITOR = "nvim";
    OPENSSL_ROOT_DIR = "/opt/homebrew/opt/openssl@3";  # lets CMake find Homebrew's OpenSSL
  };

  programs.zsh = {
    enable = true;
    autosuggestion.enable = true;      # ghost text from history
    syntaxHighlighting.enable = true;  # commands turn green when valid
    # Login shells: put Homebrew on PATH (~/.zprofile).
    profileExtra = ''
      eval "$(/opt/homebrew/bin/brew shellenv)"
    '';
    initContent = ''
      bindkey '^f' autosuggest-accept

      export PATH="$PATH:$HOME/.local/bin:$HOME/.gemini/bin"

      if [ -f "$HOME/.config/ai-setup/opencode-go.env" ]; then
        . "$HOME/.config/ai-setup/opencode-go.env"
      fi

      # SSH (e.g. Termius) doesn't forward COLORTERM, so TUIs like herdr fall
      # back to 256 colors; Termius renders 24-bit color, so advertise it.
      if [[ -n $SSH_CONNECTION && -z $COLORTERM ]]; then
        export COLORTERM=truecolor
      fi

      if command -v fnm >/dev/null 2>&1; then
        eval "$(fnm env --shell zsh)"
      fi

      if command -v rbenv >/dev/null 2>&1; then
        eval "$(rbenv init - zsh)"
      fi
    '';
    shellAliases = {
      ".." = "cd ..";
      b = "cd ..";
      bb = "cd ../..";
      bbb = "cd ../../..";
      bbbb = "cd ../../../..";
      ll = "ls -la";
      lll = "ls -lha";
      nd = "nano";
      sz = "source ~/.zshrc";
      nz = "nano ~/.dotfiles/home.nix";  # ~/.zshrc is generated from home.nix
      add = "git add .";
      gs = "git status";
      ga = "git add";
      gc = "git commit";
      gp = "git push";
      push = "git push";
      pull = "git pull";
      m = "git switch main";
      cc = "claude --dangerously-skip-permissions --remote-control";
      walk = "sudo pmset -b disablesleep 1";    # stay awake on battery (lid closed)
      arrive = "sudo pmset -b disablesleep 0";  # undo walk
      work = "caffeinate -is tmux new -A -s work";
      pi-vibe = "PI_CODING_AGENT_DIR=$HOME/.pi/profiles/vibe/agent pi";
      pi-ios = "PI_CODING_AGENT_DIR=$HOME/.pi/profiles/ios/agent pi";
      pi-robotics = "PI_CODING_AGENT_DIR=$HOME/.pi/profiles/robotics/agent pi";
      pi-desktop = "PI_CODING_AGENT_DIR=$HOME/.pi/profiles/desktop/agent pi";
    };
  };

  programs.git = {
    enable = true;
    lfs.enable = true;  # installs git-lfs and its filters (same as `git lfs install`)
    settings.user = {
      name = "jadenbehringer";
      email = "jaden.behringer@tamu.edu";
    };
    # Pi writes a per-machine ID into its settings; .gitattributes keeps it out of commits.
    settings.filter.pi-settings.clean = "${pkgs.jq}/bin/jq 'del(.deviceId)'";
  };

  programs.starship = {
    enable = true;
    settings = {
      add_newline = false;
      format = "$directory$git_branch$git_status$cmd_duration$line_break$character";
      character = {
        success_symbol = "[❯](purple)";
        error_symbol = "[❯](red)";
      };
      cmd_duration.format = "[$duration]($style) ";
    };
  };

  # Edit-in-place: the real files live in this repo, ~/.config just points at them.
  home.file.".config/wezterm".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/wezterm";
  home.file.".config/nvim".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/nvim";
  home.file.".config/herdr".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr";
  # Link individual herdr-app files so generated AGENTS.md/runtime state stays outside git.
  home.file.".config/herdr-app/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr-app/settings.json";
  home.file.".config/herdr-app/keys.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr-app/keys.json";
  home.file.".config/herdr-app/themes/rose-pine-moon-selection.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr-app/themes/rose-pine-moon-selection.json";
  home.file.".config/herdr-app/mods/ai-usage".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr-app/mods/ai-usage";
  # "Glass" layout: the stock Herdr GUI with WezTerm's blur, font and colors.
  home.file.".config/herdr-app/layouts/glass.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.config/herdr-app/layouts/glass.json";
  home.file.".claude/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.claude/settings.json";
  home.file.".local/bin/codex-sol".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/codex-sol";
  home.file.".local/bin/agy-helium".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/agy-helium";
  home.file.".local/bin/ai-usage".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/ai-usage";
  home.file.".local/bin/claude-statusline".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/claude-statusline";
  home.file.".local/bin/claude2".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/claude2";
  home.file.".local/bin/cc2".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/cc2";
  home.file.".local/bin/agent-run".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/agent-run";
  home.file.".local/bin/teamctl".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/teamctl";
  home.file.".local/bin/agent-worktree".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/agent-worktree";
  home.file.".local/bin/desk".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.local/bin/desk";

  # herdr agent-state integration (lets herdr see when Claude is working,
  # idle, or waiting on you). herdr owns and upgrades these scripts, so they are
  # installed from the herdr binary on every rebuild rather than kept in this repo.
  # The Claude hook is installed into a scratch config dir: installing into
  # ~/.claude would make herdr add a hook with this Mac's absolute home path to
  # the shared settings.json, which breaks on the other Mac. settings.json runs
  # the hook via $HOME instead.
  home.activation.herdrIntegrations = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    herdr=/opt/homebrew/bin/herdr
    if [ -x "$herdr" ]; then
      tmp="$(mktemp -d)"
      run env CLAUDE_CONFIG_DIR="$tmp" "$herdr" integration install claude
      run mkdir -p "$HOME/.claude/hooks"
      run install -m 755 "$tmp/hooks/herdr-agent-state.sh" "$HOME/.claude/hooks/herdr-agent-state.sh"
      rm -rf "$tmp"
    fi
  '';

  # Python CLI tools installed with uv (~/.local/bin). Installed on rebuild if
  # missing; uv owns upgrades (`uv tool upgrade --all`).
  home.activation.uvTools = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    uv=/opt/homebrew/bin/uv
    if [ -x "$uv" ]; then
      for tool in mlx-whisper trafilatura; do
        "$uv" tool list | grep -q "^$tool " || run "$uv" tool install "$tool"
      done
    fi
  '';

  # herdr-core (hc): required backend for Herdr.app. Installed via official
  # script into ~/.local/bin/hc if missing; `hc update` owns upgrades.
  # Activation runs with a Nix-only PATH, so add the system dirs for curl and
  # whatever the install script calls. A failure warns instead of passing silently.
  home.activation.herdrCore = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    if [ ! -x "$HOME/.local/bin/hc" ]; then
      run env PATH="$PATH:/usr/bin:/bin:/usr/sbin:/sbin" \
        bash -o pipefail -c 'curl -fsSL https://releases.herdr.dev/core/install.sh | sh' \
        || echo "warning: herdr-core (hc) install failed; rerun ./rebuild.sh" >&2
    fi
  '';

  # Pi itself, into ~/.local/bin if missing (`pi update` owns upgrades). Installs
  # Node through fnm first on a Mac that has none yet.
  home.activation.piInstall = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    fnm=/opt/homebrew/bin/fnm
    if [ ! -x "$HOME/.local/bin/pi" ] && [ -x "$fnm" ]; then
      (
        export PATH="$PATH:/usr/bin:/bin"
        if ! "$fnm" exec --using=default node --version >/dev/null 2>&1; then
          run "$fnm" install --lts && run "$fnm" default lts-latest
        fi
        run "$fnm" exec --using=default npm install -g --prefix "$HOME/.local" \
          --ignore-scripts @earendil-works/pi-coding-agent
      ) || echo "warning: pi install failed; rerun ./rebuild.sh" >&2
    fi
  '';

  # Pi pinned profile extension manifests (no auth.json).
  home.file.".pi/profiles/vibe/agent/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/profiles/vibe/agent/settings.json";
  home.file.".pi/profiles/ios/agent/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/profiles/ios/agent/settings.json";
  home.file.".pi/profiles/robotics/agent/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/profiles/robotics/agent/settings.json";

  # Only cheap OpenCode models: every other one gets a dead address (see docs/RUNBOOKS.md).
  home.file.".pi/agent/models.json" = {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/models.json";
    force = true;
  };
  home.file.".pi/profiles/vibe/agent/models.json" = {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/models.json";
    force = true;
  };
  home.file.".pi/profiles/ios/agent/models.json" = {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/models.json";
    force = true;
  };
  home.file.".pi/profiles/robotics/agent/models.json" = {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/models.json";
    force = true;
  };
  home.file.".pi/profiles/desktop/agent/models.json" = {
    source = config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/models.json";
    force = true;
  };

  home.activation.piExtensions = lib.hm.dag.entryAfter [ "writeBoundary" "piInstall" ] ''
    pi="$HOME/.local/bin/pi"
    if [ -x "$pi" ]; then
      export PATH="/opt/homebrew/bin:$HOME/.local/share/fnm/aliases/default/bin:$PATH"
      # pi list reports the declared packages even before they are installed.
      install_pi_package() {
        local dir="$HOME/.pi/profiles/$1/agent" package="$2" version="$3"
        ${pkgs.jq}/bin/jq -e --arg version "$version" '.version == $version' \
          "$dir/npm/node_modules/$package/package.json" >/dev/null 2>&1 || \
          run env PATH="$PATH" PI_CODING_AGENT_DIR="$dir" "$pi" install "npm:$package@$version"
      }
      install_pi_package vibe pi-subagents 0.91.0
      install_pi_package ios simvyn 2.7.4
    fi
  '';

  # One agent instruction file shared across harnesses.
  home.file.".claude/CLAUDE.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".codex/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".gemini/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".pi/agent/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".pi/profiles/vibe/agent/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".pi/profiles/ios/agent/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".pi/profiles/robotics/agent/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";
  home.file.".pi/profiles/desktop/agent/AGENTS.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/AGENTS.md";

  home.file.".pi/profiles/vibe/agent/agents/sol.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/agents/sol.md";

  # pi-desktop: computer use through ~/.local/bin/desk, with the vibe sign-in.
  home.file.".pi/profiles/desktop/agent/APPEND_SYSTEM.md".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/profiles/desktop/agent/APPEND_SYSTEM.md";
  home.file.".pi/profiles/desktop/agent/settings.json".source =
    config.lib.file.mkOutOfStoreSymlink "${dotfiles}/home/.pi/profiles/desktop/agent/settings.json";
  home.file.".pi/profiles/desktop/agent/auth.json".source =
    config.lib.file.mkOutOfStoreSymlink "${config.home.homeDirectory}/.pi/profiles/vibe/agent/auth.json";
}
