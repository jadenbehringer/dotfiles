# Pi Project Settings Templates

Copy the matching template into a repository as `.pi/settings.json` to pin model, thinking level, and extensions per repo.

## Templates

- `vibe.settings.json`: lean bulk coding/delegation (`pi-subagents@0.91.0`, `opencode-go/deepseek-v4.1-flash`, thinking `high`).
- `ios.settings.json`: iOS / Expo simulator work (`simvyn@2.7.4`, `opencode-go/deepseek-v4.1-flash`, thinking `high`).
- `robotics.settings.json`: robotics / C++ / Python repos (no LSP/DAP package pinned yet; audit before adding, `opencode-go/deepseek-v4.1-flash`, thinking `high`).

## Usage

```bash
mkdir -p .pi
cp ~/projects/dotfiles/docs/pi-project-settings/vibe.settings.json .pi/settings.json
```

Replace `vibe` with `ios` or `robotics` as appropriate.
Pi loads `.pi/settings.json` after you grant project trust for the repository.
Do not place API keys or secrets in `.pi/settings.json`.
