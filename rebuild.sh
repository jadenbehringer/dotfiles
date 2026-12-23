#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ln -sfn "$DIR" ~/.dotfiles

# Configs are named after the macOS user (see forUser in flake.nix), or passed
# explicitly by host profile name.
# ./rebuild.sh            -> light profile (#<user>)
# ./rebuild.sh full       -> full profile  (#<user>-full)
# ./rebuild.sh <profile>  -> explicit profile (#<profile>, e.g. mini)
# ./rebuild.sh --no-zap   -> keep Homebrew packages not listed in config
MODE=light
EXPLICIT=""
NO_ZAP=0
for arg in "$@"; do
  case "$arg" in
    light|full) MODE="$arg" ;;
    --no-zap) NO_ZAP=1 ;;
    -h|--help)
      echo "usage: $0 [light|full|<profile>] [--no-zap]" >&2
      exit 0 ;;
    *) EXPLICIT="$arg" ;;
  esac
done

USER_NAME="$(whoami)"
if [ -n "$EXPLICIT" ]; then
  HOST="$EXPLICIT"
else
  case "$MODE" in
    light) HOST="$USER_NAME" ;;
    full)  HOST="$USER_NAME-full" ;;
  esac
fi
if (( NO_ZAP )); then
  HOST="$HOST-nozap"
fi

# Homebrew .pkg casks (e.g. Office, MacTeX) call sudo mid-run, and every brew
# command clears the cached sudo login, so expect Touch ID prompts during the
# rebuild (see security.pam in configuration.nix). The first run on a new Mac,
# before Touch ID for sudo is set up, asks for the password instead.

# First run on a new Mac: darwin-rebuild isn't installed yet, so run it from nix-darwin.
# Check the installed path, not PATH: a shell opened before nix-darwin's first
# activation lacks /run/current-system/sw/bin and would needlessly take this branch.
DARWIN_REBUILD=/run/current-system/sw/bin/darwin-rebuild
if [ -x "$DARWIN_REBUILD" ]; then
  sudo "$DARWIN_REBUILD" switch --flake ~/.dotfiles#"$HOST"
else
  sudo nix run nix-darwin/nix-darwin-26.05#darwin-rebuild -- switch --flake ~/.dotfiles#"$HOST"
fi
