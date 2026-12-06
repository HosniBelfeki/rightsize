"use client";

import { useState } from "react";
import { CodeBlock } from "@/components/code-block";
import { PageHeader } from "@/components/dashboard/shell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  anthropicPython,
  claudeCodeEnv,
  curlTest,
  cursorSteps,
  hostedTarget,
  localTarget,
  openaiNode,
  openaiPython,
  opencodeConfig,
} from "@/lib/snippets";
import { cn } from "@/lib/utils";

export function IntegrationsView() {
  const [mode, setMode] = useState<"hosted" | "local">("hosted");
  const [key, setKey] = useState("");
  const t = mode === "hosted" ? hostedTarget(key.trim() || undefined) : localTarget;

  return (
    <>
      <PageHeader
        title="Integrations"
        description="Copy the configuration for your tool. Paste a key below to fill it in (it stays in this page)."
      />
      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-4">
          <div className="space-y-1.5">
            <Label>Proxy</Label>
            <div className="flex rounded-lg border p-0.5">
              {(["hosted", "local"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMode(m)}
                  className={cn(
                    "rounded-md px-3 py-1 text-sm",
                    m === mode ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted",
                  )}
                >
                  {m === "hosted" ? "Hosted" : "Local (127.0.0.1:8787)"}
                </button>
              ))}
            </div>
          </div>
          {mode === "hosted" && (
            <div className="min-w-64 flex-1 space-y-1.5">
              <Label htmlFor="int-key">Your rs_live_ key</Label>
              <Input
                id="int-key"
                type="password"
                autoComplete="off"
                placeholder="rs_live_…"
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
            </div>
          )}
          <p className="basis-full text-xs text-muted-foreground">
            Base URL: <code>{t.baseUrl}</code> · Model: <code>rightsize/auto</code> (or <code>rightsize/agentic</code>,{" "}
            <code>rightsize/coding</code>… to force a task)
          </p>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Claude Code</CardTitle>
            <CardDescription>
              Claude Code speaks the Anthropic format; the proxy answers on <code>/v1/messages</code> with tools and
              streaming.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="bash">
              <TabsList>
                <TabsTrigger value="bash">macOS / Linux</TabsTrigger>
                <TabsTrigger value="ps">Windows</TabsTrigger>
              </TabsList>
              <TabsContent value="bash">
                <CodeBlock code={claudeCodeEnv(t, "bash")} title="bash / zsh" />
              </TabsContent>
              <TabsContent value="ps">
                <CodeBlock code={claudeCodeEnv(t, "powershell")} title="PowerShell" />
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>OpenCode</CardTitle>
            <CardDescription>
              Save as <code>opencode.jsonc</code> in your project, then <code>opencode run -m rightsize/agentic</code>.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={opencodeConfig(t)} title="opencode.jsonc" className="max-h-80 overflow-y-auto" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Cursor</CardTitle>
            <CardDescription>Use the OpenAI base URL override in Cursor&apos;s model settings.</CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={cursorSteps(t)} title="Cursor settings" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Quick test</CardTitle>
            <CardDescription>Check the proxy answers before you configure a tool.</CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={curlTest(t)} title="curl" />
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>SDKs</CardTitle>
            <CardDescription>Any OpenAI- or Anthropic-compatible client works: change the base URL and the model.</CardDescription>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="openai-py">
              <TabsList>
                <TabsTrigger value="openai-py">OpenAI · Python</TabsTrigger>
                <TabsTrigger value="openai-node">OpenAI · Node</TabsTrigger>
                <TabsTrigger value="anthropic-py">Anthropic · Python</TabsTrigger>
              </TabsList>
              <TabsContent value="openai-py">
                <CodeBlock code={openaiPython(t)} title="python" />
              </TabsContent>
              <TabsContent value="openai-node">
                <CodeBlock code={openaiNode(t)} title="typescript" />
              </TabsContent>
              <TabsContent value="anthropic-py">
                <CodeBlock code={anthropicPython(t)} title="python" />
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
