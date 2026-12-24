// Loaded by agent-run (pi -e). Runs Pi in its normal live UI for one task, then
// closes it, so the session can be watched and steered but never lingers.
//
// Pi closes once it has settled, no pi-subagents helper is running or waiting to
// report back, and nobody is typing. Anything that would leave it waiting for a
// person (Escape, a half-typed message, a prompt, no task start) has a time limit.

import { spawnSync } from "node:child_process";
import { existsSync, writeSync } from "node:fs";
import { createRequire } from "node:module";
import {
  type ExtensionAPI,
  type ExtensionContext,
  getAgentDir,
  ProjectTrustStore,
} from "@earendil-works/pi-coding-agent";

const minutes = (name: string, fallback: number) => {
  const value = Number(process.env[name]);
  return (value > 0 ? value : fallback) * 60_000;
};
// How long to wait for a person before closing.
const PERSON_LIMIT_MS = minutes("PI_RUN_ONCE_PERSON_MINUTES", 10);
// How long an idle Pi waits for background helpers.
const HELPER_LIMIT_MS = minutes("PI_RUN_ONCE_HELPER_MINUTES", 120);
const GUARD = `${import.meta.dirname}/approval-guard.ts`;
const UNFINISHED = "closed before it finished";
const POLL_MS = 1_000;
const FORCE_EXIT_MS = 10_000;

// pi-subagents reports live helpers and undelivered results to a host that
// provides this registry (its docs/extension-api.md, "Host session lifetime").
type Provider = { isActive(): boolean };
const providers = new Set<Provider>();
(globalThis as Record<symbol, unknown>)[Symbol.for("@agegr/pi-web/session-liveness/v1")] ??= {
  version: 1,
  register(provider: Provider) {
    providers.add(provider);
    return () => providers.delete(provider);
  },
};

// Commands and helpers run in their own process groups, so they outlive Pi when it
// is stopped midway. End everything still descended from this process.
function endDescendants() {
  const { stdout } = spawnSync("/bin/ps", ["-axo", "pid=,ppid="], { encoding: "utf8" });
  const children = new Map<number, number[]>();
  for (const line of (stdout ?? "").trim().split("\n")) {
    const [pid, ppid] = line.trim().split(/\s+/).map(Number);
    children.set(ppid, [...(children.get(ppid) ?? []), pid]);
  }
  const found = [process.pid];
  for (const pid of found) found.push(...(children.get(pid) ?? []));
  for (const pid of found.slice(1)) {
    try {
      process.kill(pid, "SIGTERM");
    } catch {} // already gone, such as ps itself
  }
}

export default function (pi: ExtensionAPI) {
  let idleSince: number | null = Date.now();
  let finished = false; // the last run settled without being aborted
  let prompts = 0;
  let closing = false;
  let failure = UNFINISHED; // cleared only by a normal close
  let runError = "";
  let answer = "";
  let timer: ReturnType<typeof setInterval> | undefined;

  // Runs after Pi has restored the terminal, so the answer is the last thing on it.
  // Covers every way out, including hc kill and a person quitting Pi.
  process.on("exit", () => {
    if (failure) {
      process.exitCode = 1;
      endDescendants();
    }
    try {
      writeSync(1, `\n[agent-run] ${failure ? `stopped: ${failure}` : "answer"}\n${answer}\n`);
    } catch {}
  });

  function close(ctx: ExtensionContext, reason?: string) {
    closing = true;
    clearInterval(timer);
    failure = reason ?? runError;
    setTimeout(() => process.exit(), FORCE_EXIT_MS).unref();
    if (!ctx.isIdle()) ctx.abort();
    ctx.shutdown();
  }

  function check(ctx: ExtensionContext) {
    if (closing || idleSince === null) return;
    const idle = Date.now() - idleSince;
    if (prompts > 0) {
      if (idle > PERSON_LIMIT_MS) close(ctx, "a question was not answered in time");
      return;
    }
    if (!ctx.isIdle()) return;
    if ([...providers].some((provider) => provider.isActive())) {
      if (idle > HELPER_LIMIT_MS) close(ctx, "background helpers did not finish in time");
      return;
    }
    const typing = ctx.ui.getEditorText().trim() !== "";
    if (finished && !typing) close(ctx);
    else if (idle > PERSON_LIMIT_MS) close(ctx, finished ? undefined : "interrupted or never started");
  }

  // Print mode skips undecided project settings; the live UI would stop and ask.
  pi.on("project_trust", (event) => ({
    trusted: new ProjectTrustStore(getAgentDir()).get(event.cwd) === null ? "no" : "undecided",
  }));

  // Helpers do not load this session's extensions by themselves (pi-subagents
  // docs/agents.md, "Required host extensions").
  let guard: { dispose(): void } | undefined;
  pi.on("session_start", async (_event, ctx) => {
    const helpers = `${getAgentDir()}/npm/node_modules/pi-subagents/package.json`;
    if (!existsSync(helpers)) return;
    const { registerRequiredChildExtensions } = await import(
      createRequire(helpers).resolve("pi-subagents/required-child-extensions")
    );
    guard?.dispose();
    guard = registerRequiredChildExtensions({
      sessionId: ctx.sessionManager.getSessionId(),
      extensions: [{ id: "approval-guard", path: GUARD }],
      requireForAllRunners: true,
    });
  });
  pi.on("session_shutdown", () => guard?.dispose());

  pi.on("session_start", (_event, ctx) => {
    clearInterval(timer);
    idleSince = Date.now();
    timer = setInterval(() => check(ctx), POLL_MS);
  });
  pi.on("session_shutdown", () => clearInterval(timer));

  pi.on("agent_start", () => {
    idleSince = null;
    finished = false;
  });
  pi.on("agent_end", (event) => {
    const last = event.messages.findLast((message) => message.role === "assistant");
    if (last?.role !== "assistant") return;
    answer = last.content.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("\n");
    runError = last.stopReason === "error" ? (last.errorMessage ?? "model error") : "";
  });
  pi.on("agent_settled", (event) => {
    idleSince = Date.now();
    finished = !event.aborted;
  });

  pi.on("ui_prompt_start", () => {
    prompts++;
    idleSince = Date.now();
  });
  pi.on("ui_prompt_end", (_event, ctx) => {
    prompts = Math.max(0, prompts - 1);
    idleSince = ctx.isIdle() ? Date.now() : null;
  });
}
