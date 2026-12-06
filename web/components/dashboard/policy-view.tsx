"use client";

import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/dashboard/shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { getSettings, updateSettings } from "@/lib/api";
import type { RoutingSettings } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const PROVIDER_LABELS: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google: "Google",
  deepseek: "DeepSeek",
  meta: "Meta (Llama)",
  mistral: "Mistral",
  xai: "xAI",
  alibaba: "Alibaba (Qwen)",
};

function PolicyForm({ initial }: { initial: RoutingSettings }) {
  const [s, setS] = useState<RoutingSettings>(initial);
  const [saving, setSaving] = useState(false);
  const set = (patch: Partial<RoutingSettings>) => setS((prev) => ({ ...prev, ...patch }));
  const dirty = JSON.stringify(s) !== JSON.stringify(initial);

  async function save() {
    setSaving(true);
    try {
      await updateSettings(s);
      toast.success("Routing policy saved. It applies to the next request.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Quality floor</CardTitle>
          <CardDescription>
            The chosen model must reach this share of the best model&apos;s score for the task. Easy requests use 10
            points less, hard requests 5 points more (capped at 100%).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-4">
            <Slider
              className="flex-1"
              min={70}
              max={100}
              step={1}
              value={[Math.round(s.qualityFloor * 100)]}
              onValueChange={([v]) => set({ qualityFloor: v / 100 })}
              aria-label="Quality floor"
            />
            <span className="w-14 text-right text-lg font-semibold tabular-nums">{Math.round(s.qualityFloor * 100)}%</span>
          </div>
          <p className="text-xs text-muted-foreground">
            In the backtest, 90% kept 94.7% of the quality and avoided 59.3% of CO₂; 80% avoided 78%.
          </p>
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Objective</CardTitle>
            <CardDescription>What RightSize minimizes among the models above the floor.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-1.5">
              <Label>Optimize for</Label>
              <Select value={s.objective} onValueChange={(v) => set({ objective: v as RoutingSettings["objective"] })}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="carbon">Lowest footprint</SelectItem>
                  <SelectItem value="cost">Lowest cost</SelectItem>
                  <SelectItem value="balanced">Balanced (footprint and cost)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Footprint metric</Label>
              <Select value={s.metric} onValueChange={(v) => set({ metric: v as RoutingSettings["metric"] })}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="carbon">Carbon (g CO₂e)</SelectItem>
                  <SelectItem value="energy">Energy (Wh)</SelectItem>
                  <SelectItem value="water">Water (ml)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-center justify-between gap-4 rounded-lg border p-3">
              <div>
                <Label htmlFor="short">Ask for short answers</Label>
                <p className="text-xs text-muted-foreground">Adds a brevity hint when the client did not set max tokens.</p>
              </div>
              <Switch id="short" checked={s.shortAnswers} onCheckedChange={(v) => set({ shortAnswers: v })} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Monthly budget</CardTitle>
            <CardDescription>
              Above it, requests get HTTP 402 until next month. Leave empty for no cap. Tokens are billed by your
              provider.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5">
            <Label htmlFor="budget">Budget (USD)</Label>
            <Input
              id="budget"
              type="number"
              min={0}
              step={1}
              value={s.monthlyBudgetUsd ?? ""}
              onChange={(e) => set({ monthlyBudgetUsd: e.target.value === "" ? null : Number(e.target.value) })}
              placeholder="No cap"
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Allowed providers</CardTitle>
          <CardDescription>RightSize only routes to models from the providers you allow.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Object.keys(PROVIDER_LABELS).map((p) => (
            <label key={p} className="flex items-center gap-2 rounded-lg border p-3 text-sm">
              <Checkbox
                checked={s.providers[p] ?? false}
                onCheckedChange={(v) => set({ providers: { ...s.providers, [p]: v === true } })}
              />
              {PROVIDER_LABELS[p]}
            </label>
          ))}
        </CardContent>
      </Card>

      <div className="flex justify-end gap-2">
        <Button variant="outline" disabled={!dirty || saving} onClick={() => setS(initial)}>
          Reset
        </Button>
        <Button disabled={!dirty || saving} onClick={save}>
          Save policy
        </Button>
      </div>
    </div>
  );
}

export function PolicyView() {
  const { data } = useApi(getSettings, "settings");
  return (
    <>
      <PageHeader title="Routing policy" description="How RightSize chooses a model for your organization's requests." />
      {data ? <PolicyForm initial={data} /> : <p className="text-sm text-muted-foreground">Loading…</p>}
    </>
  );
}
