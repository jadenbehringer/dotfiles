# global agent instructions

- Never use the em dash "—". Use plain dash "-" instead
- When writing commit messages, NEVER auto-add your agent name as co-author
- Never manually modify CHANGELOG.md files or any files that are marked as auto-generated
- When making technical decisions, do not give much weight to development cost.
  Instead, prefer quality, simplicity, robustness, scalability, and long term maintainability.
- For one-off or infrequent operational work, start with the simplest direct end-to-end path. Do not build wrappers, control planes, policy layers, custom verifiers, or automation unless the direct path exposes a concrete blocker or repeated need that justifies the added machinery.
- When doing bug fixes, always start with reproducing the bug in an E2E setting as closely aligned with how an end user would experience it as possible.
  This makes sure you find the real problem so your fix will actually solve it.
- When end-to-end testing a product, be picky about the UI you see and be obsessed with pixel perfection.
  If something clearly looks off, even if it is not directly related to what you are doing, try to get it fixed along the way.
- Apply that same high standard to engineering excellence: lint, test failures, and test flakiness.
  If you see one, even if it is not caused by what you are working on right now, still get it fixed.
- Before using "dynamic workflows", "ultra code" or any harness feature that immediately spawns a large swarm of subagents, always explain the tradeoffs and ask the user for explicit approval.
- If a project has a VISION.md, read it before planning, adding features, or changing scope.
  If a request conflicts with it, say so and ask before continuing. Never change it without my approval.

## Model routing

- Claude Code orchestrates with Opus on medium effort by default (Sonnet is fine for lighter orchestration).
- Delegate bulk subagent work with `agent-run` to Pi profiles on OpenCode Go (`pi-vibe`, `pi-ios`, `pi-robotics` by job; `pi-desktop` to use Mac apps and websites by hand).
- When Pi is not suitable, use `agent-run claude "<task>"` (Opus on medium effort). Jobs started with `agent-run` show live in Heeler; in-session Claude subagents do not, so use those only when the work needs this conversation's context.
- For Gemini lane work, use `agent-run agy "<task>"` (Antigravity on Gemini Helium High).
- Jobs run without permission prompts. A risky command (push or merge to `main`, deploy, migration, publish, infrastructure or secret change) pauses the job and `agent-run` exits with code 3, showing the command. You decide: `agent-run approve` it if the user's request calls for it and the target is right, otherwise `agent-run deny` it with a reason. Jobs should work and push on a branch or worktree, so expect to deny pushes to `main` unless the user asked for one. Ask the user only if you cannot tell. For `--bg` jobs, run `agent-run wait <job>` to receive these; unanswered ones are refused after 15 minutes.
- OpenCode models (Pi, omp) always run at high thinking.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
