"use client";

import { ArrowRight, Leaf } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** Static examples of what the router decides; real decisions come from rightsize/proxy.py. */
const EXAMPLES = [
  {
    prompt: "Fix the off-by-one error in this pagination helper",
    task: "Coding",
    difficulty: "medium",
    floor: "90%",
    model: "openai/gpt-5-mini",
    co2: 1.1,
    quality: "96%",
  },
  {
    prompt: "Run the test suite, find the failing test and patch it",
    task: "Agents and tool use",
    difficulty: "hard",
    floor: "95%",
    model: "deepseek/deepseek-v3.2",
    co2: 1.6,
    quality: "97%",
  },
  {
    prompt: "Rewrite this email so it sounds friendlier",
    task: "Writing",
    difficulty: "easy",
    floor: "80%",
    model: "google/gemini-2.5-flash",
    co2: 0.7,
    quality: "91%",
  },
  {
    prompt: "Prove that the sum of two even numbers is even",
    task: "Mathematics",
    difficulty: "medium",
    floor: "90%",
    model: "openai/gpt-oss-120b",
    co2: 0.6,
    quality: "93%",
  },
];

const REFERENCE_CO2 = 8.4;

export function RoutingDemo() {
  const [index, setIndex] = useState(0);
  const ex = EXAMPLES[index];
  const saved = 1 - ex.co2 / REFERENCE_CO2;
  return (
    <Card className="shadow-xl shadow-primary/5">
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((e, i) => (
            <button
              key={e.prompt}
              type="button"
              onClick={() => setIndex(i)}
              className={cn(
                "rounded-full border px-3 py-1 text-xs transition-colors",
                i === index ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted",
              )}
            >
              {e.task}
            </button>
          ))}
        </div>
        <div className="rounded-lg border bg-muted/40 p-3 font-mono text-sm">
          <span className="text-muted-foreground">model: </span>
          <span className="text-primary">&quot;rightsize/auto&quot;</span>
          <br />
          <span className="text-muted-foreground">prompt: </span>&quot;{ex.prompt}&quot;
        </div>
        <div className="grid grid-cols-3 gap-2 text-center text-xs">
          <div className="rounded-md border p-2">
            <p className="text-muted-foreground">Task</p>
            <p className="font-medium">{ex.task}</p>
          </div>
          <div className="rounded-md border p-2">
            <p className="text-muted-foreground">Difficulty</p>
            <p className="font-medium capitalize">{ex.difficulty}</p>
          </div>
          <div className="rounded-md border p-2">
            <p className="text-muted-foreground">Quality floor</p>
            <p className="font-medium">{ex.floor}</p>
          </div>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <div className="flex-1 rounded-md border border-dashed p-3">
            <p className="text-xs text-muted-foreground">Default</p>
            <p className="font-mono text-xs line-through decoration-muted-foreground/60">openai/gpt-5</p>
            <p className="text-xs text-muted-foreground">{REFERENCE_CO2} g CO₂e</p>
          </div>
          <ArrowRight className="size-4 shrink-0 text-muted-foreground" />
          <div className="flex-1 rounded-md border border-primary/40 bg-primary/5 p-3">
            <p className="text-xs text-muted-foreground">RightSize picks</p>
            <p className="font-mono text-xs font-medium">{ex.model}</p>
            <p className="text-xs text-muted-foreground">{ex.co2} g CO₂e</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge className="gap-1">
            <Leaf className="size-3" />
            {Math.round(saved * 100)}% less CO₂
          </Badge>
          <Badge variant="secondary">{ex.quality} of the best model&apos;s quality</Badge>
        </div>
      </CardContent>
    </Card>
  );
}
