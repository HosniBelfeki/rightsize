"use client";

import { Activity, DollarSign, Droplets, Leaf, Zap } from "lucide-react";
import { useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "@/components/dashboard/shell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getOverview } from "@/lib/api";
import { fmtDay, fmtGrams, fmtInt, fmtMl, fmtPct, fmtUsd, fmtWh } from "@/lib/format";
import type { BreakdownRow } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const RANGES = [7, 30, 90] as const;
type Range = (typeof RANGES)[number];

function Stat({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <Card size="sm">
      <CardContent className="space-y-1">
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Icon className="size-3.5" /> {label}
        </p>
        <p className="text-2xl font-semibold tabular-nums">{value}</p>
        {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  );
}

function BreakdownList({ rows }: { rows: BreakdownRow[] }) {
  const max = Math.max(1, ...rows.map((r) => r.requests));
  const total = rows.reduce((a, r) => a + r.requests, 0) || 1;
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.key} className="space-y-1">
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <span className="truncate font-mono text-xs">{r.label}</span>
            <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
              {fmtInt(r.requests)} · {fmtPct(r.requests / total, 0)} · {fmtGrams(r.co2SavedG)} saved
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-primary" style={{ width: `${(r.requests / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

const tooltipStyle = {
  background: "var(--popover)",
  border: "1px solid var(--border)",
  borderRadius: 8,
  fontSize: 12,
};

export function Overview() {
  const [range, setRange] = useState<Range>(30);
  const { data, loading } = useApi(() => getOverview(range), String(range));
  const s = data?.summary;

  return (
    <>
      <PageHeader
        title="Overview"
        description="What RightSize routed and what it saved, compared with sending everything to the default model."
        actions={
          <div className="flex rounded-lg border p-0.5">
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRange(r)}
                className={cn(
                  "rounded-md px-2.5 py-1 text-xs",
                  r === range ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted",
                )}
              >
                {r} days
              </button>
            ))}
          </div>
        }
      />
      <div className={cn("space-y-6 transition-opacity", loading && !data && "opacity-50")}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Stat icon={Activity} label="Requests" value={s ? fmtInt(s.requests) : "–"} hint={s ? `${fmtInt(s.fallbacks)} with fallback` : undefined} />
          <Stat icon={Leaf} label="CO₂ saved" value={s ? fmtGrams(s.saved.co2G) : "–"} hint={s ? `${fmtPct(s.saved.co2G / (s.saved.co2G + s.used.co2G))} less than default` : undefined} />
          <Stat icon={Zap} label="Energy saved" value={s ? fmtWh(s.saved.energyWh) : "–"} />
          <Stat icon={Droplets} label="Water saved" value={s ? fmtMl(s.saved.waterMl) : "–"} />
          <Stat icon={DollarSign} label="Real cost" value={s ? fmtUsd(s.costUsd) : "–"} hint={s ? `default model: ${fmtUsd(s.referenceCostUsd)}` : undefined} />
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>CO₂ saved per day</CardTitle>
              <CardDescription>Grams of CO₂e avoided against the default model.</CardDescription>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data?.daily ?? []} margin={{ left: -12, right: 8 }}>
                  <defs>
                    <linearGradient id="co2" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="date" tickFormatter={fmtDay} tickLine={false} axisLine={false} fontSize={11} minTickGap={24} />
                  <YAxis tickLine={false} axisLine={false} fontSize={11} tickFormatter={(v: number) => fmtGrams(v)} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(l) => fmtDay(String(l))}
                    formatter={(v) => [fmtGrams(Number(v)), "CO₂ saved"]}
                  />
                  <Area type="monotone" dataKey="co2SavedG" stroke="var(--chart-1)" strokeWidth={2} fill="url(#co2)" />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Requests per day</CardTitle>
              <CardDescription>All clients and keys.</CardDescription>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.daily ?? []} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="date" tickFormatter={fmtDay} tickLine={false} axisLine={false} fontSize={11} minTickGap={24} />
                  <YAxis tickLine={false} axisLine={false} fontSize={11} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    cursor={{ fill: "var(--muted)" }}
                    labelFormatter={(l) => fmtDay(String(l))}
                    formatter={(v) => [fmtInt(Number(v)), "Requests"]}
                  />
                  <Bar dataKey="requests" fill="var(--chart-2)" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
          <Card>
            <CardHeader>
              <CardTitle>Breakdown</CardTitle>
              <CardDescription>Where your requests went.</CardDescription>
            </CardHeader>
            <CardContent>
              <Tabs defaultValue="model">
                <TabsList>
                  <TabsTrigger value="model">By model</TabsTrigger>
                  <TabsTrigger value="task">By task</TabsTrigger>
                  <TabsTrigger value="client">By client</TabsTrigger>
                </TabsList>
                <TabsContent value="model" className="pt-3">
                  <BreakdownList rows={data?.byModel ?? []} />
                </TabsContent>
                <TabsContent value="task" className="pt-3">
                  <BreakdownList rows={data?.byTask ?? []} />
                </TabsContent>
                <TabsContent value="client" className="pt-3">
                  <BreakdownList rows={data?.byClient ?? []} />
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Daily cost</CardTitle>
              <CardDescription>Real cost reported by the AI Gateway, in USD.</CardDescription>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data?.daily ?? []} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="date" tickFormatter={fmtDay} tickLine={false} axisLine={false} fontSize={11} minTickGap={24} />
                  <YAxis tickLine={false} axisLine={false} fontSize={11} tickFormatter={(v: number) => `$${v}`} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(l) => fmtDay(String(l))}
                    formatter={(v) => [fmtUsd(Number(v)), "Cost"]}
                  />
                  <Area type="monotone" dataKey="costUsd" stroke="var(--chart-3)" strokeWidth={2} fill="var(--chart-3)" fillOpacity={0.15} />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>
        {s && (
          <p className="text-xs text-muted-foreground">
            Average quality kept: {fmtPct(s.avgQualityKept)} of the best model per task. Footprints are estimates from
            daily model snapshots.
          </p>
        )}
      </div>
    </>
  );
}
