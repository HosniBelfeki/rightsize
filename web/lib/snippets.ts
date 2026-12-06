/** Ready-to-copy agent configurations, for the local proxy or the hosted one. */
import { HOSTED_BASE_URL, LOCAL_BASE_URL } from "./config";

export interface SnippetTarget {
  /** Proxy root, without /v1 (Anthropic clients add /v1/messages themselves). */
  root: string;
  /** OpenAI-compatible base URL, with /v1. */
  baseUrl: string;
  apiKey: string;
}

export const localTarget: SnippetTarget = { root: LOCAL_BASE_URL, baseUrl: `${LOCAL_BASE_URL}/v1`, apiKey: "local" };

export function hostedTarget(apiKey = "rs_live_YOUR_KEY"): SnippetTarget {
  return { root: HOSTED_BASE_URL.replace(/\/v1$/, ""), baseUrl: HOSTED_BASE_URL, apiKey };
}

export function claudeCodeEnv(t: SnippetTarget, shell: "bash" | "powershell" = "bash"): string {
  if (shell === "powershell") {
    return [
      `$env:ANTHROPIC_BASE_URL = "${t.root}"`,
      `$env:ANTHROPIC_AUTH_TOKEN = "${t.apiKey}"`,
      `$env:ANTHROPIC_MODEL = "rightsize/auto"`,
      "claude",
    ].join("\n");
  }
  return [
    `export ANTHROPIC_BASE_URL="${t.root}"`,
    `export ANTHROPIC_AUTH_TOKEN="${t.apiKey}"`,
    `export ANTHROPIC_MODEL="rightsize/auto"`,
    "claude",
  ].join("\n");
}

/** Mirrors docs/opencode.example.jsonc in the repository. */
export function opencodeConfig(t: SnippetTarget): string {
  return `{
  "$schema": "https://opencode.ai/config.json",
  "model": "rightsize/agentic",
  "providers": {
    "rightsize": {
      "name": "RightSize",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "${t.baseUrl}",
        "apiKey": "${t.apiKey}"
      },
      "models": {
        // Coding agent work: quality scored on Terminal-Bench Hard and tau2-Bench.
        "agentic": {
          "modelID": "rightsize/agentic",
          "name": "RightSize agents (greenest qualifying model)",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 128000, "output": 16000 }
        },
        // Code questions and edits: quality scored on LiveCodeBench and SciCode.
        "coding": {
          "modelID": "rightsize/coding",
          "name": "RightSize coding",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 128000, "output": 16000 }
        },
        // Let the router detect the task from each request.
        "auto": {
          "modelID": "rightsize/auto",
          "name": "RightSize auto",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 128000, "output": 16000 }
        }
      }
    }
  }
}`;
}

export function cursorSteps(t: SnippetTarget): string {
  return [
    "Cursor > Settings > Models",
    `1. Turn on "Override OpenAI Base URL" and set it to: ${t.baseUrl}`,
    `2. Paste your key in "OpenAI API Key": ${t.apiKey}`,
    `3. Add a custom model named: rightsize/auto`,
    "4. Pick rightsize/auto in the chat model menu.",
  ].join("\n");
}

export function openaiPython(t: SnippetTarget): string {
  return `from openai import OpenAI

client = OpenAI(base_url="${t.baseUrl}", api_key="${t.apiKey}")
reply = client.chat.completions.create(
    model="rightsize/auto",
    messages=[{"role": "user", "content": "Write a Python function that reverses a string."}],
)
print(reply.model, reply.choices[0].message.content)`;
}

export function openaiNode(t: SnippetTarget): string {
  return `import OpenAI from "openai";

const client = new OpenAI({ baseURL: "${t.baseUrl}", apiKey: "${t.apiKey}" });
const reply = await client.chat.completions.create({
  model: "rightsize/auto",
  messages: [{ role: "user", content: "Write a TypeScript function that reverses a string." }],
});
console.log(reply.model, reply.choices[0].message.content);`;
}

export function anthropicPython(t: SnippetTarget): string {
  return `import anthropic

client = anthropic.Anthropic(base_url="${t.root}", api_key="${t.apiKey}")
message = client.messages.create(
    model="rightsize/auto",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Summarise this changelog in three bullet points."}],
)
print(message.model, message.content[0].text)`;
}

export function curlTest(t: SnippetTarget): string {
  return `curl ${t.baseUrl}/chat/completions \\
  -H "Authorization: Bearer ${t.apiKey}" \\
  -H "Content-Type: application/json" \\
  -d '{"model": "rightsize/auto", "messages": [{"role": "user", "content": "Say hello"}]}'`;
}
