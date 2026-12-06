/** Display names for values the API returns. */
import type { ClientId, TaskId } from "./types";

export const TASK_LABELS: Record<TaskId, string> = {
  general: "General assistant",
  coding: "Coding",
  agentic: "Agents and tool use",
  reasoning: "Analysis and reasoning",
  math: "Mathematics",
  writing: "Writing and instructions",
  long_context: "Long documents",
};

export const CLIENT_LABELS: Record<ClientId, string> = {
  "claude-cli": "Claude Code",
  opencode: "OpenCode",
  cursor: "Cursor",
  "openai-python": "OpenAI SDK",
  "anthropic-sdk": "Anthropic SDK",
  other: "Other",
};
