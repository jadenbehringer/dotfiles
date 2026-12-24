// Passes risky shell commands in an agent-run job up to the orchestrator
// (home/.local/share/agent-run/approval.py). run-once.ts loads it into Pi and every
// pi-subagents helper.

import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";

const APPROVAL = `${homedir()}/.dotfiles/home/.local/share/agent-run/approval.py`;

function review(command: string, cwd: string): Promise<{ allow: boolean; reason: string }> {
  return new Promise((resolve) => {
    const child = spawn("python3", [APPROVAL, "pi"], { cwd, stdio: ["pipe", "pipe", "inherit"] });
    let output = "";
    child.stdout.on("data", (chunk) => (output += chunk));
    child.on("error", (error) => resolve({ allow: false, reason: `approval check failed: ${error.message}` }));
    child.on("close", () => {
      try {
        resolve(JSON.parse(output));
      } catch {
        resolve({ allow: false, reason: "approval check failed" });
      }
    });
    child.stdin.end(command);
  });
}

export default function (pi: ExtensionAPI) {
  if (!process.env.AGENT_RUN_JOB) return;
  pi.on("tool_call", async (event, ctx) => {
    if (!isToolCallEventType("bash", event)) return;
    const { allow, reason } = await review(event.input.command, ctx.cwd);
    if (!allow) return { block: true, reason };
  });
}
