import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { DifficultyTicks, Markers } from "@/components/DecisionBits";
import { Empty, PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";
import { GradeTab } from "@/components/ui/grade";
import { api, errorMessage } from "@/lib/api";
import { fmtTime, fmtTokens, fmtUsd, taskLabel } from "@/lib/format";
import { useProject } from "@/lib/session";
import type { Decision } from "@/lib/types";
import { cn } from "@/lib/utils";

const POLL_MS = 2000;
const MAX_ROWS = 40;

type Row = Decision & { fresh: boolean };

export function LivePage() {
  const { project } = useProject();
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paused, setPaused] = useState(false);
  const [seen, setSeen] = useState({ n: 0, saving: 0 });
  const lastId = useRef<number | null>(null);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    lastId.current = null;
    setRows([]);
    setLoaded(false);

    const tick = async () => {
      if (!pausedRef.current || lastId.current == null) {
        try {
          const first = lastId.current == null;
          const page = await api.decisions(project.id, lastId.current, first ? 25 : 50);
          if (!alive) return;
          setError(null);
          const maxItem = page.items.reduce((m, d) => Math.max(m, d.id), lastId.current ?? 0);
          lastId.current = Math.max(maxItem, page.last_id ?? 0, lastId.current ?? 0);
          if (page.items.length) {
            const incoming = page.items.map((d) => ({ ...d, fresh: !first }));
            setRows((prev) => {
              const known = new Set(prev.map((r) => r.id));
              return [...incoming.filter((r) => !known.has(r.id)), ...prev.map((r) => ({ ...r, fresh: false }))].slice(0, MAX_ROWS);
            });
            if (!first) {
              setSeen((s) => ({
                n: s.n + page.items.length,
                saving: s.saving + page.items.reduce((a, d) => a + d.saving_pct, 0),
              }));
            }
          }
          setLoaded(true);
        } catch (e) {
          if (alive) setError(errorMessage(e));
        }
      }
      if (alive) timer = setTimeout(tick, POLL_MS);
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [project.id]);

  const avgSaving = rows.length ? rows.reduce((a, r) => a + r.saving_pct, 0) / rows.length : 0;

  return (
    <>
      <PageHeader kicker={project.name} title="Live decisions">
        <div className="flex items-center gap-6">
          <div className="text-right">
            <p className="label">Avg. saving, last {rows.length}</p>
            <p className="display text-5xl text-grade-a">{avgSaving.toFixed(0)}%</p>
          </div>
          <div className="text-right">
            <p className="label">New this session</p>
            <p className="display text-5xl">{seen.n}</p>
          </div>
          <Button variant={paused ? "solid" : "outline"} onClick={() => setPaused((p) => !p)} className="min-w-28">
            {paused ? (
              "▶ Resume"
            ) : (
              <>
                <span className="relative flex h-2.5 w-2.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-grade-a opacity-70" />
                  <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-grade-a" />
                </span>
                Live
              </>
            )}
          </Button>
        </div>
      </PageHeader>

      {error && <p className="mt-4 border-l-2 border-grade-e pl-3 text-sm text-grade-e">Connection problem: {error}. Retrying…</p>}

      {/* Column header */}
      <div className="sticky top-0 z-10 hidden grid-cols-[6.5rem_12rem_minmax(0,1fr)_9rem_8rem_9rem] gap-6 border-b border-ink bg-paper py-2 lg:grid">
        <span className="label">Time</span>
        <span className="label">Task</span>
        <span className="label">Model chosen · replaced</span>
        <span className="label text-right">Saving</span>
        <span className="label text-right">Cost</span>
        <span className="label text-right">Tokens in → out</span>
      </div>

      {!loaded && !error && <div className="ramp mt-10 h-1 w-40 animate-pulse" />}
      {loaded && rows.length === 0 && (
        <div className="mt-8">
          <Empty>
            Waiting for the first request… Create an{" "}
            <Link to="/tokens" className="text-ink underline underline-offset-4">
              access token
            </Link>{" "}
            or try the{" "}
            <Link to="/playground" className="text-ink underline underline-offset-4">
              playground
            </Link>
            .
          </Empty>
        </div>
      )}

      <ol aria-live="polite" className="divide-y divide-rule">
        {rows.map((d) => (
          <LiveRow key={d.id} d={d} />
        ))}
      </ol>
    </>
  );
}

function LiveRow({ d }: { d: Row }) {
  const failed = d.outcome === "failed";
  return (
    <li className={cn("overflow-hidden", d.fresh && "animate-slide-in")}>
      <div
        className={cn(
          "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-2 py-4 lg:grid-cols-[6.5rem_12rem_minmax(0,1fr)_9rem_8rem_9rem]",
          d.fresh && "animate-flash",
        )}
      >
        <span className="font-mono text-base text-muted tabular-nums">{fmtTime(d.created_at)}</span>

        <div className="min-w-0">
          <div className="display text-3xl font-semibold leading-none">{taskLabel(d.task)}</div>
          <DifficultyTicks difficulty={d.difficulty} className="mt-1.5" />
        </div>

        <div className="col-span-2 flex min-w-0 items-center gap-4 lg:col-span-1">
          <GradeTab grade={d.grade} size="lg" />
          <div className="min-w-0 flex-1">
            <div className={cn("truncate font-mono text-xl font-medium", failed && "text-muted line-through")}>{d.model}</div>
            <div className="truncate font-mono text-base text-muted">
              {d.replaced_model === d.model ? (
                <span>no greener model qualified</span>
              ) : (
                <span className="line-through decoration-grade-e decoration-2">{d.replaced_model}</span>
              )}
            </div>
          </div>
          <div className="hidden xl:block">
            <Markers d={d} />
          </div>
        </div>

        <div className="text-right">
          <span className={cn("display text-5xl", d.saving_pct > 0 ? "text-grade-a" : "text-muted")}>
            {d.saving_pct > 0 ? "−" : ""}
            {Math.abs(d.saving_pct).toFixed(0)}
            <span className="text-3xl">%</span>
          </span>
        </div>

        <div className="text-right font-mono text-base tabular-nums">{d.cost_usd == null ? <span className="text-muted">—</span> : fmtUsd(d.cost_usd, { precise: true })}</div>

        <div className="text-right">
          <div className="font-mono text-base tabular-nums">
            {fmtTokens(d.tokens_in)} <span className="text-muted">→</span> {fmtTokens(d.tokens_out)}
          </div>
          <div className="mt-1.5 xl:hidden">
            <Markers d={d} />
          </div>
        </div>
      </div>
    </li>
  );
}
