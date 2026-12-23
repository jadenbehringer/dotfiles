{ config, lib, user, ... }:

{
  # Additive host profile for the Mac mini (angelias-mac-mini).
  # Activate in flake.nix once Jaden confirms the mini's macOS username:
  #   mini = mkMini "<mini-macos-username>";
  #
  # Keep GUI bloat out of the mini profile; it runs always-on headless volume
  # workers (herdr-core, Pi, and later Hermes) over Tailscale.
  homebrew.casks = lib.mkAfter [ ];
}
