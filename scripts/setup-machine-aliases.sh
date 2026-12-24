#!/usr/bin/env bash
# Give every Mac the same SSH names (studio, air, mini) over Tailscale.
# Prints what it would write unless you pass --apply. It adds names only: it
# does not turn on SSH or add keys anywhere.
#
# usage: setup-machine-aliases.sh [--apply] [--mini-user NAME] [--air-host TAILSCALE-NAME]
set -euo pipefail

APPLY=0
MINI_USER=""
AIR_HOST=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --mini-user) MINI_USER="${2:?--mini-user needs a name}"; shift 2 ;;
    --air-host) AIR_HOST="${2:?--air-host needs a name}"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 1 ;;
  esac
done

entry() { # alias host user
  printf 'Host %s\n  HostName %s\n  User %s\n\n' "$1" "$2" "$3"
}

build() {
  echo "# Written by dotfiles/scripts/setup-machine-aliases.sh"
  entry studio jadens-mac-studio jaden
  if [ -n "$AIR_HOST" ]; then entry air "$AIR_HOST" jadenbehringer; fi
  if [ -n "$MINI_USER" ]; then entry mini angelias-mac-mini "$MINI_USER"; fi
}

SSH_DIR="$HOME/.ssh"
CONF="$SSH_DIR/config.d/ai-setup"
MAIN="$SSH_DIR/config"
INCLUDE="Include ~/.ssh/config.d/ai-setup"

if [ "$APPLY" -eq 0 ]; then
  echo "would write $CONF:"
  build
  echo "would make sure $MAIN starts with: $INCLUDE"
  exit 0
fi

mkdir -p "$SSH_DIR/config.d"
chmod 700 "$SSH_DIR" "$SSH_DIR/config.d"
build > "$CONF"
chmod 600 "$CONF"

if [ ! -f "$MAIN" ] || ! grep -qxF "$INCLUDE" "$MAIN"; then
  tmp="$(mktemp)"
  { echo "$INCLUDE"; echo; [ ! -f "$MAIN" ] || cat "$MAIN"; } > "$tmp"
  [ ! -f "$MAIN" ] || cp -p "$MAIN" "$MAIN.before-ai-setup"
  cat "$tmp" > "$MAIN"
  rm -f "$tmp"
  chmod 600 "$MAIN"
fi

echo "written. Test with: ssh studio true"
echo "then register with hc, for example: hc machine add studio --name studio"
