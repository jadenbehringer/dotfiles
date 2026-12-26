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
- Delegate with `agent-run`, so jobs show live in Heeler. In-session Claude subagents do not, so use those only when the work needs this conversation's context.
- Pick by difficulty first:
  - Pi is the default and takes everything not listed below: `agent-run pi-vibe` (Hy4.1 Flash, model ID `hy4-flash`), or `pi-ios`, `pi-robotics`, `pi-desktop` (Mac apps and websites by hand) by job. That includes features of any size, UI, research, long documents, code review, ordinary bugs, refactors and tests.
  - Gemini gets only architecture and really hard bugs: `agent-run agy` (Gemini Helium High). A bug counts as really hard when the cause is unclear after a proper look, or it is a race, memory or cross-system problem.
  - Ultra critical only goes to Claude: `agent-run claude` (Opus on medium effort). Mistakes that are costly and hard to undo: production incidents, payments, auth, migrations or loss of real data, or hard work Gemini has already failed.
- Then check the budget with `ai-usage --plan` before delegating. It covers the current 5 hour session as well as the week (Claude, Gemini) and month (OpenCode). The aim is to finish each week and month with little left over.
  - If a task suits both Pi and Gemini, take the one listed higher.
  - `USE MORE` means it will not use up its week or month at this rate, so move work up to it, hardest first, and more of it the closer the reset. Gemini takes the harder Pi tasks. Claude takes Gemini's tasks, then the harder Pi tasks if it still has room. Leave easy work on Pi. `USE LESS`: move only borderline tasks, between Pi and Gemini. `SESSION LOW` or `WEEK LOW`: finish what is running, start only small jobs. `WAIT`, `KEEP BACK` or `USED UP`: start nothing on it.
  - When Pi or Gemini is out, the other takes its work. When both are out, wait for the earlier reset; use Claude only if the work cannot wait.
  - Do not move work up to Claude just because it has room, unless it says `USE MORE`. Never move ultra critical work down: hold it and tell the user when Claude resets. Never invent work to use budget up.
- If a job comes back wrong twice, move it up a level instead of retrying.
- Jobs run without permission prompts. A risky command (push or merge to `main`, deploy, migration, publish, infrastructure or secret change) pauses the job and `agent-run` exits with code 3, showing the command. You decide: `agent-run approve` it if the user's request calls for it and the target is right, otherwise `agent-run deny` it with a reason. Jobs should work and push on a branch or worktree, so expect to deny pushes to `main` unless the user asked for one. Ask the user only if you cannot tell. For `--bg` jobs, run `agent-run wait <job>` to receive these; unanswered ones are refused after 15 minutes.
- OpenCode models (Pi, omp) always run at high thinking.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
