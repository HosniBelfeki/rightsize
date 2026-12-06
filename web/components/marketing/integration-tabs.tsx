"use client";

import { CodeBlock } from "@/components/code-block";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  anthropicPython,
  claudeCodeEnv,
  cursorSteps,
  hostedTarget,
  localTarget,
  openaiPython,
  opencodeConfig,
  type SnippetTarget,
} from "@/lib/snippets";

export function integrationSnippets(t: SnippetTarget) {
  return [
    { id: "claude", label: "Claude Code", title: "terminal", code: claudeCodeEnv(t) },
    { id: "opencode", label: "OpenCode", title: "opencode.jsonc", code: opencodeConfig(t) },
    { id: "cursor", label: "Cursor", title: "Cursor settings", code: cursorSteps(t) },
    { id: "openai", label: "OpenAI SDK", title: "python", code: openaiPython(t) },
    { id: "anthropic", label: "Anthropic SDK", title: "python", code: anthropicPython(t) },
  ];
}

export function IntegrationTabs({ hosted = false, apiKey }: { hosted?: boolean; apiKey?: string }) {
  const target = hosted ? hostedTarget(apiKey) : localTarget;
  const snippets = integrationSnippets(target);
  return (
    <Tabs defaultValue="claude" className="w-full">
      <TabsList className="flex h-auto flex-wrap">
        {snippets.map((s) => (
          <TabsTrigger key={s.id} value={s.id}>
            {s.label}
          </TabsTrigger>
        ))}
      </TabsList>
      {snippets.map((s) => (
        <TabsContent key={s.id} value={s.id}>
          <CodeBlock code={s.code} title={s.title} className="max-h-[420px] overflow-y-auto" />
        </TabsContent>
      ))}
    </Tabs>
  );
}
