"use client";

import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "@/components/dashboard/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getLogs } from "@/lib/api";
import { fmtDateTime, fmtGrams, fmtInt, fmtMl, fmtPct, fmtUsd, fmtWh } from "@/lib/format";
import { CLIENT_LABELS, TASK_LABELS } from "@/lib/labels";
import { MODELS } from "@/lib/mock-data";
import type { ClientId, LogFilters, RequestLog, TaskId } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const PAGE_SIZE = 20;

function StatusBadge({ status }: { status: number }) {
  return status === 200 ? <Badge variant="secondary">200</Badge> : <Badge variant="destructive">{status}</Badge>;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right">{children}</span>
    </div>
  );
}

function LogDetail({ log }: { log: RequestLog }) {
  const saved = 1 - log.used.co2G / log.referenceImpact.co2G;
  return (
    <div className="space-y-5 overflow-y-auto px-4 pb-6">
      <section>
        <h3 className="mb-1 text-sm font-medium">Decision</h3>
        <p className="text-sm text-muted-foreground">{log.reason}</p>
        <Row label="Task">{TASK_LABELS[log.task]}</Row>
        <Row label="Difficulty">
          <span className="capitalize">{log.difficulty}</span>
        </Row>
        <Row label="Chosen model">
          <span className="font-mono text-xs">{log.model}</span>
        </Row>
        <Row label="Reference model">
          <span className="font-mono text-xs">{log.reference}</span>
        </Row>
        <Row label="Quality kept">{fmtPct(log.qualityKept)}</Row>
        <Row label="Fallbacks">{log.fallbacks.length ? log.fallbacks.join(", ") : "None"}</Row>
      </section>
      <Separator />
      <section>
        <h3 className="mb-1 text-sm font-medium">Footprint (chosen vs reference)</h3>
        <Row label="CO₂e">
          {fmtGrams(log.used.co2G)} vs {fmtGrams(log.referenceImpact.co2G)}{" "}
          <Badge className="ml-1">−{fmtPct(saved, 0)}</Badge>
        </Row>
        <Row label="Energy">
          {fmtWh(log.used.energyWh)} vs {fmtWh(log.referenceImpact.energyWh)}
        </Row>
        <Row label="Water">
          {fmtMl(log.used.waterMl)} vs {fmtMl(log.referenceImpact.waterMl)}
        </Row>
      </section>
      <Separator />
      <section>
        <h3 className="mb-1 text-sm font-medium">Request</h3>
        <Row label="Time">{fmtDateTime(log.at)}</Row>
        <Row label="Status">
          <StatusBadge status={log.status} />
        </Row>
        <Row label="Latency">{fmtInt(log.latencyMs)} ms</Row>
        <Row label="Tokens in / out">
          {fmtInt(log.inputTokens)} / {fmtInt(log.outputTokens)}
        </Row>
        <Row label="Real cost">{fmtUsd(log.costUsd)}</Row>
        <Row label="Client">{CLIENT_LABELS[log.client]}</Row>
        <Row label="API format">{log.format === "anthropic" ? "Anthropic /v1/messages" : "OpenAI /v1/chat/completions"}</Row>
        <Row label="API key">{log.keyName}</Row>
        <Row label="Request ID">
          <span className="font-mono text-xs">{log.id}</span>
        </Row>
      </section>
      <p className="rounded-md bg-muted p-3 text-xs text-muted-foreground">
        The prompt and the answer are not stored, so they cannot be shown here.
      </p>
    </div>
  );
}

export function LogsView() {
  const [filters, setFilters] = useState<LogFilters>({ q: "", task: "all", client: "all", status: "all", model: "all" });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<RequestLog | null>(null);
  const { data } = useApi(() => getLogs(filters, page, PAGE_SIZE), JSON.stringify([filters, page]));
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  function update(patch: Partial<LogFilters>) {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  }

  return (
    <>
      <PageHeader title="Logs" description="Every routed request, with its decision and footprint. Prompts are never stored." />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-8"
            placeholder="Search by request ID, model or key"
            value={filters.q}
            onChange={(e) => update({ q: e.target.value })}
          />
        </div>
        <Select value={filters.task} onValueChange={(v) => update({ task: v as TaskId | "all" })}>
          <SelectTrigger className="w-44" aria-label="Task">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All tasks</SelectItem>
            {Object.entries(TASK_LABELS).map(([k, v]) => (
              <SelectItem key={k} value={k}>
                {v}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filters.client} onValueChange={(v) => update({ client: v as ClientId | "all" })}>
          <SelectTrigger className="w-40" aria-label="Client">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All clients</SelectItem>
            {Object.entries(CLIENT_LABELS).map(([k, v]) => (
              <SelectItem key={k} value={k}>
                {v}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filters.model} onValueChange={(v) => update({ model: v })}>
          <SelectTrigger className="w-52" aria-label="Model">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All models</SelectItem>
            {MODELS.map((m) => (
              <SelectItem key={m.id} value={m.id}>
                {m.id}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filters.status} onValueChange={(v) => update({ status: v as LogFilters["status"] })}>
          <SelectTrigger className="w-32" aria-label="Status">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="ok">Success</SelectItem>
            <SelectItem value="error">Errors</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Time</TableHead>
              <TableHead>Task</TableHead>
              <TableHead>Model</TableHead>
              <TableHead>Client</TableHead>
              <TableHead className="text-right">Latency</TableHead>
              <TableHead className="text-right">Cost</TableHead>
              <TableHead className="text-right">CO₂ saved</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((log) => (
              <TableRow key={log.id} className="cursor-pointer" onClick={() => setSelected(log)}>
                <TableCell className="whitespace-nowrap text-xs text-muted-foreground">{fmtDateTime(log.at)}</TableCell>
                <TableCell>{TASK_LABELS[log.task]}</TableCell>
                <TableCell className="font-mono text-xs">
                  {log.model}
                  {log.fallbacks.length > 0 && (
                    <Badge variant="outline" className="ml-1.5">
                      fallback
                    </Badge>
                  )}
                </TableCell>
                <TableCell>{CLIENT_LABELS[log.client]}</TableCell>
                <TableCell className="text-right tabular-nums">{fmtInt(log.latencyMs)} ms</TableCell>
                <TableCell className="text-right tabular-nums">{fmtUsd(log.costUsd)}</TableCell>
                <TableCell className="text-right tabular-nums">{fmtGrams(log.referenceImpact.co2G - log.used.co2G)}</TableCell>
                <TableCell>
                  <StatusBadge status={log.status} />
                </TableCell>
              </TableRow>
            ))}
            {data && data.items.length === 0 && (
              <TableRow>
                <TableCell colSpan={8} className="py-10 text-center text-muted-foreground">
                  No request matches these filters.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>

      <div className="mt-4 flex items-center justify-between text-sm text-muted-foreground">
        <span>{data ? `${fmtInt(data.total)} requests` : "Loading…"}</span>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="icon-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page">
            <ChevronLeft />
          </Button>
          <span>
            Page {page} of {pages}
          </span>
          <Button variant="outline" size="icon-sm" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} aria-label="Next page">
            <ChevronRight />
          </Button>
        </div>
      </div>

      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelected(null)}>
        <SheetContent className="w-full sm:max-w-md">
          <SheetHeader>
            <SheetTitle>Request detail</SheetTitle>
            <SheetDescription>{selected ? fmtDateTime(selected.at) : ""}</SheetDescription>
          </SheetHeader>
          {selected && <LogDetail log={selected} />}
        </SheetContent>
      </Sheet>
    </>
  );
}
