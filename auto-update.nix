# Upgrade CLIs in the background when they are used.
#
# A zsh hook queues a tool when you run it, and launchd starts the worker
# whenever the queue is non-empty. The command you typed never waits; the next
# launch gets the new version. Each tool is checked at most once per interval.
#
# Log: ~/Library/Logs/brew-auto-update.log
{ lib, pkgs, user, ... }:

let
  # Command -> Homebrew package. Only tools that are safe to move to a new major
  # version unattended: not databases, compilers, or pnpm/yarn (lockfiles).
  # herdr is left out because upgrading it under a running server would mismatch
  # client and server; use `herdr update`. GUI apps update themselves.
  tools = {
    claude = "claude-code@latest";
    omp = "can1357/tap/omp";
    gh = "gh";
    uv = "uv";
    uvx = "uv";
    ruff = "ruff";
    eas = "eas-cli";
    firebase = "firebase-cli";
    heroku = "heroku/brew/heroku";
    supabase = "supabase/tap/supabase";
  };
  intervalHours = 6;

  stateDir = "/Users/${user}/.local/state/brew-auto-update";

  worker = pkgs.writeShellApplication {
    name = "brew-auto-update";
    text = ''
      brew=/opt/homebrew/bin/brew
      export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_ENV_HINTS=1
      # Keep the version that is running right now: Node CLIs load files lazily
      # and would crash if their directory disappeared mid-command.
      export HOMEBREW_NO_INSTALL_CLEANUP=1

      # Empty the queue first, so a failure (e.g. offline) waits for the next use
      # instead of launchd restarting this in a loop.
      packages=()
      for request in ${stateDir}/queue/*; do
        [ -e "$request" ] || continue
        package="$(cat "$request")"
        rm -f "$request"
        stamp="${stateDir}/checked/''${package//\//_}"
        if [ -z "$(find "$stamp" -mmin -${toString (intervalHours * 60)} 2>/dev/null)" ]; then
          packages+=("$package")
        fi
      done
      [ "''${#packages[@]}" -gt 0 ] || exit 0

      echo "== $(date '+%F %T') ''${packages[*]}"
      # Drop versions older than the current one. Must come before the update:
      # brew skips packages that it knows are outdated.
      "$brew" cleanup "''${packages[@]}" || true
      "$brew" update --quiet
      for package in "''${packages[@]}"; do
        # --greedy covers casks that Homebrew assumes update themselves.
        if "$brew" upgrade --greedy "$package"; then
          touch "${stateDir}/checked/''${package//\//_}"
        fi
      done
    '';
  };
in

{
  # launchd can only watch directories that already exist.
  system.activationScripts.preActivation.text = ''
    sudo -H -u ${user} mkdir -p ${stateDir}/queue ${stateDir}/checked
  '';

  launchd.user.agents.brew-auto-update = {
    command = lib.getExe worker;
    serviceConfig = {
      QueueDirectories = [ "${stateDir}/queue" ];
      ProcessType = "Background";
      StandardOutPath = "/Users/${user}/Library/Logs/brew-auto-update.log";
      StandardErrorPath = "/Users/${user}/Library/Logs/brew-auto-update.log";
    };
  };

  home-manager.users.${user}.programs.zsh.initContent = ''
    # Queue background upgrades for the CLIs listed in auto-update.nix.
    typeset -gA _brew_auto_update_tools=(${
      lib.concatStringsSep " " (lib.mapAttrsToList (cmd: pkg: "${cmd} ${pkg}") tools)
    })
    _brew_auto_update() {
      local token package at_command=1
      local -a fresh
      # $3 is the command line with aliases (cc, omp-opus, ...) expanded.
      for token in ''${(z)3}; do
        case $token in
          '&&'|'||'|'|'|'|&'|';'|'&'|'('|'{') at_command=1; continue ;;
        esac
        (( at_command )) || continue
        # Skip over prefixes: FOO=bar claude, command claude
        [[ $token == [A-Za-z_]*=* || $token == (command|exec|env|time|noglob) ]] && continue
        at_command=0
        package=''${_brew_auto_update_tools[''${token:t}]}
        [[ -n $package ]] || continue
        fresh=(${stateDir}/checked/''${package//\//_}(Nmh-${toString intervalHours}))
        (( $#fresh )) || print -r -- $package 2>/dev/null >| ${stateDir}/queue/''${token:t}
      done
    }
    autoload -Uz add-zsh-hook
    add-zsh-hook preexec _brew_auto_update
  '';
}
