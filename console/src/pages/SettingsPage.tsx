import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { PageHeader, ReadOnlyNote, Section } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { api, errorMessage } from "@/lib/api";
import { fmtUsd, GRADE_COLOR } from "@/lib/format";
import { ME_KEY, READ_ONLY_HINT, useProject } from "@/lib/session";
import type { FloorMode, Metric, Objective, Project, UpstreamTest } from "@/lib/types";

const DEFAULT_UPSTREAM = "https://ai-gateway.vercel.sh/v1";

export function SettingsPage() {
  const { project, readOnly } = useProject();
  return (
    <>
      <PageHeader kicker={project.name} title="Settings" />
      <ReadOnlyNote show={readOnly} />
      <ProjectForm key={project.id} project={project} readOnly={readOnly} />
      <UpstreamSection readOnly={readOnly} />
      <HouseSection />
    </>
  );
}

function Row({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="grid gap-3 border-b border-rule py-6 md:grid-cols-[18rem_1fr] md:gap-10">
      <div>
        <p className="font-medium">{label}</p>
        {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
      </div>
      <div>{children}</div>
    </div>
  );
}

function ProjectForm({ project, readOnly }: { project: Project; readOnly: boolean }) {
  const qc = useQueryClient();
  const [name, setName] = useState(project.name);
  const [floorMode, setFloorMode] = useState<FloorMode>(project.floor_mode);
  // floor_value is a share (0–1); accept a percentage too, in case one was stored.
  const fv = project.floor_value ?? 0.9;
  const [floorPct, setFloorPct] = useState(Math.round(fv > 1 ? fv : fv * 100));
  const [objective, setObjective] = useState<Objective>(project.objective);
  const [metric, setMetric] = useState<Metric>(project.metric);
  const [ttft, setTtft] = useState(String(project.max_ttft_s));
  const [hasBudget, setHasBudget] = useState(project.monthly_budget_usd != null);
  const [budget, setBudget] = useState(String(project.monthly_budget_usd ?? 5));
  const [saved, setSaved] = useState(false);

  const save = useMutation({
    mutationFn: () =>
      api.patchProject(project.id, {
        name: name.trim() || project.name,
        floor_mode: floorMode,
        floor_value: floorMode === "fixed" ? floorPct / 100 : null,
        objective,
        metric,
        max_ttft_s: Number(ttft) || 30,
        monthly_budget_usd: hasBudget ? Math.max(0, Number(budget) || 0) : null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ME_KEY });
      qc.invalidateQueries({ queryKey: ["overview", project.id] });
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };

  return (
    <form onSubmit={submit}>
      <fieldset disabled={readOnly} className="contents">
        <Section title="Routing" className="pb-0 border-b-0">
          <div className="border-t border-ink">
            <Row label="Project name">
              <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} className="max-w-sm" />
            </Row>
            <Row
              label="Quality floor"
              hint="The share of the best usable model's quality a model must reach to be chosen."
            >
              <Segmented
                label="Quality floor mode"
                value={floorMode}
                onChange={setFloorMode}
                disabled={readOnly}
                options={[
                  { value: "difficulty", label: "By difficulty" },
                  { value: "fixed", label: "Fixed" },
                ]}
              />
              {floorMode === "difficulty" ? (
                <div className="mt-4 flex gap-8 font-mono text-sm">
                  {[
                    ["easy", 80],
                    ["medium", 90],
                    ["hard", 95],
                  ].map(([k, v]) => (
                    <div key={k} className="border-l border-rule pl-3">
                      <p className="label">{k}</p>
                      <p className="display text-3xl">{v}%</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-4 flex max-w-lg items-center gap-5">
                  <input
                    type="range"
                    min={50}
                    max={100}
                    step={1}
                    value={floorPct}
                    onChange={(e) => setFloorPct(Number(e.target.value))}
                    className="h-2 flex-1 cursor-pointer accent-[#15201A]"
                    aria-label="Fixed quality floor percent"
                  />
                  <span className="display w-20 text-right text-4xl">{floorPct}%</span>
                </div>
              )}
            </Row>
            <Row label="Objective" hint="How to pick among the models that pass the floor.">
              <Segmented
                label="Objective"
                value={objective}
                onChange={setObjective}
                disabled={readOnly}
                options={[
                  { value: "balanced", label: "Balanced" },
                  { value: "carbon", label: "Lowest carbon" },
                  { value: "cost", label: "Lowest cost" },
                ]}
              />
            </Row>
            <Row label="Footprint metric" hint="What the Console reports and the router minimises.">
              <Segmented
                label="Metric"
                value={metric}
                onChange={setMetric}
                disabled={readOnly}
                options={[
                  { value: "carbon", label: "Carbon · gCO₂e" },
                  { value: "energy", label: "Energy · Wh" },
                  { value: "water", label: "Water · mL" },
                ]}
              />
            </Row>
            <Row label="Max time to first token" hint="Models slower than this are skipped.">
              <div className="flex items-center gap-3">
                <Input type="number" min={1} max={600} step={1} value={ttft} onChange={(e) => setTtft(e.target.value)} className="w-28 font-mono" />
                <span className="text-sm text-muted">seconds</span>
              </div>
            </Row>
            <Row label="Monthly budget" hint="Requests get HTTP 402 once this month's spend reaches it. Banner at 80%.">
              <div className="flex flex-wrap items-center gap-4">
                <Segmented
                  label="Budget"
                  value={hasBudget ? "on" : "off"}
                  onChange={(v) => setHasBudget(v === "on")}
                  disabled={readOnly}
                  options={[
                    { value: "off", label: "No limit" },
                    { value: "on", label: "Limit" },
                  ]}
                />
                {hasBudget && (
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-muted">$</span>
                    <Input type="number" min={0} step={0.5} value={budget} onChange={(e) => setBudget(e.target.value)} className="w-32 font-mono" />
                    <span className="text-sm text-muted">USD / month</span>
                  </div>
                )}
                <span className="text-sm text-muted">
                  Spent this month: <span className="font-mono text-ink">{fmtUsd(project.month_spent_usd)}</span>
                </span>
              </div>
            </Row>
          </div>
        </Section>
        <div className="flex items-center gap-4 border-b border-rule py-6">
          <Button type="submit" disabled={readOnly || save.isPending} title={readOnly ? READ_ONLY_HINT : undefined}>
            {save.isPending ? "Saving…" : "Save project settings"}
          </Button>
          {saved && <span className="text-sm font-medium text-grade-a">✓ Saved</span>}
          {save.error && <span className="text-sm text-grade-e">{errorMessage(save.error)}</span>}
        </div>
      </fieldset>
    </form>
  );
}

function UpstreamSection({ readOnly }: { readOnly: boolean }) {
  const { me } = useProject();
  const up = me.org.upstream;
  const qc = useQueryClient();
  const [url, setUrl] = useState(up.url ?? DEFAULT_UPSTREAM);
  const [key, setKey] = useState("");
  const [test, setTest] = useState<UpstreamTest | null>(null);

  const refresh = () => qc.invalidateQueries({ queryKey: ME_KEY });
  const save = useMutation({
    mutationFn: () => api.putUpstream(url.trim() || DEFAULT_UPSTREAM, key.trim()),
    onSuccess: () => {
      setKey("");
      setTest(null);
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: api.deleteUpstream,
    onSuccess: () => {
      setTest(null);
      refresh();
    },
  });
  const tester = useMutation({ mutationFn: api.testUpstream, onSuccess: setTest });
  const err = save.error ?? remove.error ?? tester.error;

  return (
    <Section
      title="Upstream"
      aside={
        up.configured ? (
          <span>
            <span className="text-grade-a">●</span> Your own key <span className="font-mono text-ink">{up.key_hint}</span>
          </span>
        ) : (
          <span>Using the House key while Trial credit lasts</span>
        )
      }
    >
      <p className="mb-6 max-w-2xl text-sm text-muted">
        Bring any OpenAI-compatible endpoint and key. With your own key only your project budgets apply. The key is encrypted at rest and never shown again.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
        className="grid max-w-3xl gap-5 md:grid-cols-2"
      >
        <div>
          <Label htmlFor="up-url">Base URL</Label>
          <Input id="up-url" value={url} onChange={(e) => setUrl(e.target.value)} disabled={readOnly} className="font-mono" />
        </div>
        <div>
          <Label htmlFor="up-key">Upstream key</Label>
          <Input
            id="up-key"
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            disabled={readOnly}
            placeholder={up.configured ? `Configured (${up.key_hint ?? "hidden"}). Enter a new key to replace.` : "Paste your key"}
            className="font-mono"
          />
        </div>
        <div className="flex flex-wrap items-center gap-3 md:col-span-2">
          <Button type="submit" disabled={readOnly || !key.trim() || save.isPending} title={readOnly ? READ_ONLY_HINT : undefined}>
            {save.isPending ? "Saving…" : "Save Upstream"}
          </Button>
          <Button type="button" variant="outline" disabled={readOnly || !up.configured || tester.isPending} onClick={() => tester.mutate()} title={readOnly ? READ_ONLY_HINT : undefined}>
            {tester.isPending ? "Testing…" : "Test connection"}
          </Button>
          <Button
            type="button"
            variant="danger"
            disabled={readOnly || !up.configured || remove.isPending}
            title={readOnly ? READ_ONLY_HINT : undefined}
            onClick={() => {
              if (confirm("Remove your Upstream key? Requests fall back to the House key or dry-run.")) remove.mutate();
            }}
          >
            Remove
          </Button>
        </div>
      </form>
      {test && (
        <p className={`mt-5 max-w-3xl border-l-4 py-1 pl-3 text-sm ${test.ok ? "border-grade-a" : "border-grade-e"}`}>
          <span className="font-semibold">{test.ok ? "● OK" : "● Failed"}</span> {test.message}
          {test.ok && <span className="ml-2 font-mono text-muted">{test.models_served} models served</span>}
        </p>
      )}
      {err && <p className="mt-4 text-sm text-grade-e">{errorMessage(err)}</p>}
    </Section>
  );
}

function HouseSection() {
  const { me } = useProject();
  const h = me.house;
  return (
    <Section
      title="Trial credit"
      aside={
        h.available ? (
          <span>
            <span className="text-grade-a">●</span> House key available
          </span>
        ) : (
          <span>
            <span className="text-grade-e">●</span> House key unavailable · requests run in dry-run
          </span>
        )
      }
    >
      <div className="grid max-w-4xl gap-10 md:grid-cols-2">
        <Meter title="Your Trial credit" spent={h.trial_spent_usd} total={h.trial_credit_usd} note="Spent through the House key by this organization." />
        <Meter title="Shared House pool" spent={h.pool_spent_usd} total={h.pool_cap_usd} note="Total for all organizations during the demo." />
      </div>
      <p className="mt-6 max-w-2xl text-sm text-muted">
        When either runs out, requests are not refused: they switch to dry-run and the reply explains why. Add your own Upstream key to keep forwarding.
      </p>
    </Section>
  );
}

function Meter({ title, spent, total, note }: { title: string; spent: number; total: number; note: string }) {
  const pct = total > 0 ? Math.min(1, spent / total) : 1;
  const color = pct >= 1 ? GRADE_COLOR.E : pct >= 0.8 ? GRADE_COLOR.D : pct >= 0.5 ? GRADE_COLOR.C : GRADE_COLOR.A;
  return (
    <div>
      <p className="label mb-2">{title}</p>
      <p className="mb-3">
        <span className="display text-5xl">{fmtUsd(Math.max(0, total - spent))}</span>
        <span className="ml-2 text-sm text-muted">
          left of <span className="font-mono">{fmtUsd(total)}</span>
        </span>
      </p>
      <div className="relative h-3 border border-ink bg-white/40">
        <div className="absolute inset-y-0 left-0" style={{ width: `${pct * 100}%`, background: color }} />
      </div>
      <p className="mt-2 text-xs text-muted">
        <span className="font-mono">{fmtUsd(spent, { precise: true })}</span> spent. {note}
      </p>
    </div>
  );
}
