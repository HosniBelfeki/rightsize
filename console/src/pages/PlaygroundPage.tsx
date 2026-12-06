import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { DifficultyTicks, Markers } from "@/components/DecisionBits";
import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { GradeLadder } from "@/components/ui/grade";
import { Textarea } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import { fmtTokens, fmtUsd, taskLabel } from "@/lib/format";
import { useProject } from "@/lib/session";
import type { PlaygroundResult } from "@/lib/types";

const EXAMPLES = [
  "What's the capital of Australia?",
  "Fix the off-by-one error in this loop: for i in range(1, len(xs)): print(xs[i])",
  "Prove that the square root of 2 is irrational.",
  "Write a polite email declining a meeting next Tuesday.",
];

export function PlaygroundPage() {
  const { project, readOnly } = useProject();
  const [prompt, setPrompt] = useState("");
  const run = useMutation({ mutationFn: (p: string) => api.playground(project.id, p) });

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (prompt.trim()) run.mutate(prompt.trim());
  };

  return (
    <>
      <PageHeader kicker={project.name} title="Playground" />
      <div className="grid gap-12 py-8 lg:grid-cols-[1fr_1.1fr]">
        <form onSubmit={submit} className="space-y-4">
          <label htmlFor="prompt" className="label block">
            Prompt
          </label>
          <Textarea
            id="prompt"
            rows={9}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit();
            }}
            placeholder="Ask anything. RightSize detects the task and difficulty, then picks the greenest model that qualifies."
            className="min-h-56 text-lg"
          />
          <div className="flex items-center justify-between gap-4">
            <span className="text-xs text-muted">
              {readOnly ? "Demo: runs in dry-run, no model is called." : "Uses this project's settings. Ctrl+Enter to send."} Prompt text is never stored.
            </span>
            <Button type="submit" size="lg" disabled={!prompt.trim() || run.isPending}>
              {run.isPending ? "Routing…" : "Route it →"}
            </Button>
          </div>
          <div className="border-t border-rule pt-4">
            <p className="label mb-2">Try</p>
            <ul className="space-y-1">
              {EXAMPLES.map((ex) => (
                <li key={ex}>
                  <button type="button" onClick={() => setPrompt(ex)} className="text-left text-sm text-muted underline-offset-4 hover:text-ink hover:underline cursor-pointer">
                    {ex}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </form>

        <div>
          {run.error && <p className="border-l-2 border-grade-e pl-3 text-grade-e">{errorMessage(run.error)}</p>}
          {!run.data && !run.error && (
            <div className="hatch flex h-full min-h-72 items-center justify-center border border-dashed border-rule p-10 text-center text-muted">
              {run.isPending ? <div className="ramp h-1 w-40 animate-pulse" /> : "The routing decision will appear here."}
            </div>
          )}
          {run.data && <Result r={run.data} />}
        </div>
      </div>
    </>
  );
}

function Result({ r }: { r: PlaygroundResult }) {
  const d = r.decision;
  return (
    <div className="animate-slide-in">
      <div className="border border-ink">
        <div className="ramp h-1" />
        <div className="flex items-start justify-between gap-6 p-6">
          <div className="min-w-0">
            <p className="label mb-1">Decision</p>
            <p className="display text-5xl">{taskLabel(d.task)}</p>
            <DifficultyTicks difficulty={d.difficulty} className="mt-2" />
            <div className="mt-6">
              <p className="label mb-1">Routed to</p>
              <p className="truncate font-mono text-2xl font-medium">{d.model}</p>
              <p className="truncate font-mono text-muted">
                {d.replaced_model === d.model ? (
                  "no greener model met the quality floor"
                ) : (
                  <>
                    instead of <span className="line-through decoration-grade-e decoration-2">{d.replaced_model}</span>
                  </>
                )}
              </p>
            </div>
          </div>
          <GradeLadder active={d.grade} />
        </div>
        <dl className="grid grid-cols-4 border-t border-rule">
          <Fig k="Saving" v={<span className="text-grade-a">{d.saving_pct.toFixed(0)}%</span>} big />
          <Fig k="Cost" v={fmtUsd(d.cost_usd, { precise: true })} />
          <Fig k="Tokens" v={`${fmtTokens(d.tokens_in)} → ${fmtTokens(d.tokens_out)}`} />
          <Fig k="Length" v={d.length} />
        </dl>
        <div className="border-t border-rule px-6 py-3">
          <Markers d={d} />
        </div>
      </div>

      <div className="mt-8">
        <p className="label mb-2">{r.dry_run ? "Dry-run reply" : "Answer"}</p>
        {r.dry_run && r.reason && <p className="mb-3 border-l-2 border-grade-d pl-3 text-sm">{r.reason}</p>}
        <div className="whitespace-pre-wrap border-l border-ink pl-5 text-base leading-relaxed">{r.answer}</div>
      </div>
    </div>
  );
}

function Fig({ k, v, big }: { k: string; v: React.ReactNode; big?: boolean }) {
  return (
    <div className="border-r border-rule px-6 py-4 last:border-r-0">
      <dt className="label mb-1">{k}</dt>
      <dd className={big ? "display text-4xl" : "font-mono text-base"}>{v}</dd>
    </div>
  );
}
