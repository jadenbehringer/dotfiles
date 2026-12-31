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

- Claude Code orchestrates with Opus on medium effort by default (Sonnet is fine for lighter orchestration). When Claude is unavailable, hand off the goal, decisions, worktrees, live jobs, and remaining checks to `codex-sol` (GPT-6.2 Sol, high) or `agy-helium` (Gemini Helium High), whichever has more headroom. This is a fresh session, not a Claude transcript import.
- As a Pi worker, complete the assigned task, verify it, and report evidence and remaining risks. Do not delegate further or switch models. The one exception is a team run (you were given a team charter): there, recruit only with `teamctl recruit`.
- As orchestrator, delegate with `agent-run` so jobs show live in Heeler. Use the native Pi `sol` subagent or an in-session Claude subagent only when the task benefits from staying in the current session.
- `agent-run team "<goal>"` is an experiment for long, decomposable, objectively testable work (rebuilds, migrations, broad refactors, bug sweeps, research plus prototype). Never for small tasks, email, judgment calls or irreversible work. It does not replace the orchestrator: you still answer risky commands and run the acceptance tests. It starts on Claude Sonnet and has no time or quota limit; recruits go to the able lane with the most room, Claude included. More than 4 peers needs my approval like any swarm. See `docs/RUNBOOKS.md` in the dotfiles.
- Pick by difficulty first:
  - OpenCode Pi is the workhorse: `agent-run pi-vibe` (Hy4.1 Flash), or `pi-ios`, `pi-robotics`, `pi-desktop` by job. Use it for features, UI, research, reviews, ordinary bugs, refactors, and tests.
  - Gemini Helium High (`agent-run agy`) handles architecture and really hard bugs: unclear causes after a proper look, races, memory issues, and cross-system problems.
  - GPT-6.2 Sol high (`agent-run pi-sol` or the Pi `sol` subagent) handles the hardest bounded investigations, changes, and reviews. Prefer it for the hardest eligible Gemini work when ChatGPT has room, especially at `USE MORE`.
  - Ultra-critical work stays with Claude Opus (`agent-run claude`): production incidents, payments, auth, migrations, real data loss, or critical decisions that are costly to undo. If Claude is out, hold irreversible work and tell the user when it resets; safe triage can continue.
- Run `ai-usage --plan` before delegating. Among suitable lanes prefer the one with more headroom. `USE MORE`: shift eligible work up, hardest first, especially near reset. `USE LESS`: favor the cheaper suitable lane. `SESSION LOW` or `WEEK LOW`: only small jobs. `WAIT`, `KEEP BACK`, or `USED UP`: no new worker jobs. Never invent work to spend quota.
  - Use the Codex reading as a conservative budget for Sol workers. It measures Codex limits and may differ from Pi usage. Check Pi OAuth readiness before dispatch. If ChatGPT is `UNKNOWN`, verify its [Usage dashboard](https://chatgpt.com/settings/usage) before routing work to Sol for budget reasons. Do not assume unknown means unused.
  - If OpenCode or Gemini is out, use the next suitable lane with room. If none has room, wait for the earliest reset or use Claude only if the work cannot wait. Move work up a tier if it comes back wrong twice rather than retrying again.
- Jobs run without permission prompts. A risky command (push or merge to `main`, deploy, migration, publish, infrastructure or secret change) pauses the job and `agent-run` exits with code 3, showing the command. You decide: `agent-run approve` it if the user's request calls for it and the target is right, otherwise `agent-run deny` it with a reason. Jobs should work and push on a branch or worktree, so expect to deny pushes to `main` unless the user asked for one. Ask the user only if you cannot tell. For `--bg` jobs, run `agent-run wait <job>` to receive these; unanswered ones are refused after 15 minutes.
- OpenCode models (Pi) always run at high thinking.
- On OpenCode use only `hy4-flash` or DeepSeek flash (`deepseek-v4.1-flash`, `deepseek-v4.1-flash-fast`), also for tests, judges and comparisons. Never Kimi, GLM, GPT, MiniMax or other models there: they are expensive. Pi blocks them; do not work around it. Give any job that makes many model calls a small call limit.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
