import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { AnimatedNumber } from "@/components/AnimatedNumber";
import { BarList, BudgetMeter, DailyChart } from "@/components/charts";
import { Empty, PageHeader, Section } from "@/components/page";
import { Segmented } from "@/components/ui/segmented";
import { api, errorMessage } from "@/lib/api";
import { fmtFootprint, fmtInt, fmtUsd, taskLabel, UNIT_NAME } from "@/lib/format";
import { useProject } from "@/lib/session";
import type { Overview } from "@/lib/types";

export function OverviewPage() {
  const { project } = useProject();
  const [days, setDays] = useState<"7" | "30">("30");
  const q = useQuery({
    queryKey: ["overview", project.id, days],
    queryFn: () => api.overview(project.id, Number(days)),
    refetchInterval: 10_000,
  });

  return (
    <>
      <PageHeader kicker={`${project.name} · last ${days} days`} title="Overview">
        <Segmented label="Period" value={days} onChange={setDays} options={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }]} />
      </PageHeader>
      {q.isPending && <div className="ramp mt-10 h-1 w-40 animate-pulse" />}
      {q.error && <p className="mt-10 text-grade-e">{errorMessage(q.error)}</p>}
      {q.data && <OverviewBody o={q.data} />}
    </>
  );
}

function OverviewBody({ o }: { o: Overview }) {
  const t = o.totals;
  const avoided = fmtFootprint(t.avoided, o.unit);
  // Derived from the raw figures so it does not depend on whether `pct` is sent as a share or a percentage.
  const pct = o.budget.monthly_budget_usd ? o.budget.month_spent_usd / o.budget.monthly_budget_usd : null;
  const metricName = UNIT_NAME[o.unit];

  return (
    <>
      {pct != null && pct >= 0.8 && (
        <div role="alert" className="mt-6 flex items-center gap-4 border border-ink bg-grade-d px-5 py-3 text-ink">
          <span className="display text-3xl">{Math.round(pct * 100)}%</span>
          <span className="font-medium">
            {pct >= 1
              ? "Monthly budget reached: requests are refused with HTTP 402 until next month or until you raise it."
              : "of this month's budget is spent. Requests stop at 100%."}
          </span>
          <Link to="/settings" className="ml-auto text-sm font-semibold underline underline-offset-4">
            Adjust budget →
          </Link>
        </div>
      )}

      {/* Hero numbers */}
      <div className="grid border-b border-rule md:grid-cols-[1.4fr_1fr_1fr]">
        <div className="py-10 md:pr-10">
          <p className="label mb-3">{metricName === "carbon" ? "Carbon" : metricName === "energy" ? "Energy" : "Water"} avoided</p>
          <div className="flex items-end gap-3">
            <span className="display text-[8.5rem] text-grade-a">
              <AnimatedNumber value={avoided.n} format={(n) => (n >= 100 ? fmtInt(n) : n === 0 ? "0" : n.toFixed(1))} />
            </span>
            <span className="display mb-3 text-4xl font-semibold text-grade-a">{avoided.unit}</span>
          </div>
          <p className="mt-3 text-lg">
            <span className="display text-4xl">{t.avoided_pct.toFixed(0)}%</span>
            <span className="ml-2 text-muted">less than the models RightSize replaced</span>
          </p>
        </div>
        <div className="border-rule py-10 md:border-l md:px-10">
          <p className="label mb-3">Requests</p>
          <span className="display text-8xl">
            <AnimatedNumber value={t.requests} format={fmtInt} />
          </span>
          <dl className="mt-4 grid grid-cols-3 gap-2 text-sm">
            <Mini k="answered" v={t.answered} />
            <Mini k="dry run" v={t.dry_run} />
            <Mini k="failed" v={t.failed} />
          </dl>
        </div>
        <div className="border-rule py-10 md:border-l md:pl-10">
          <p className="label mb-3">Cost</p>
          <span className="display text-8xl">{fmtUsd(t.cost_usd)}</span>
          <p className="mt-4 text-sm text-muted">
            Footprint used{" "}
            <span className="font-mono text-ink">
              {fmtFootprint(t.footprint, o.unit).value} {fmtFootprint(t.footprint, o.unit).unit}
            </span>{" "}
            vs{" "}
            <span className="font-mono text-ink line-through decoration-grade-e">
              {fmtFootprint(t.replaced_footprint, o.unit).value} {fmtFootprint(t.replaced_footprint, o.unit).unit}
            </span>
          </p>
        </div>
      </div>

      <Section
        title="Monthly budget"
        aside={
          o.budget.monthly_budget_usd != null ? (
            <span className="font-mono">
              {fmtUsd(o.budget.month_spent_usd)} <span className="text-muted">of</span> {fmtUsd(o.budget.monthly_budget_usd)}
            </span>
          ) : (
            <Link to="/settings" className="underline underline-offset-4">
              Set a budget
            </Link>
          )
        }
      >
        {pct != null ? (
          <BudgetMeter pct={pct} />
        ) : (
          <p className="text-sm text-muted">
            No monthly budget. Spent this month: <span className="font-mono text-ink">{fmtUsd(o.budget.month_spent_usd)}</span>
          </p>
        )}
      </Section>

      <Section title="Daily traffic" aside={`${o.days} days`}>
        {t.requests ? <DailyChart data={o.by_day} /> : <Empty>No requests yet. Create an access token and send your first request.</Empty>}
      </Section>

      <div className="grid gap-x-12 lg:grid-cols-2">
        <Section title="By model" aside={`requests · ${fmtFootprint(0, o.unit).unit} avoided`}>
          {o.by_model.length ? (
            <BarList
              rows={o.by_model.slice(0, 8).map((m) => ({
                key: m.model,
                label: <span className="font-mono">{m.model}</span>,
                value: m.requests,
                right: fmtInt(m.requests),
                sub: fmtFootprint(m.avoided, o.unit).value,
              }))}
              color="#15201A"
            />
          ) : (
            <Empty>No data yet.</Empty>
          )}
        </Section>
        <Section title="By task" aside={`${fmtFootprint(0, o.unit).unit} avoided · requests`}>
          {o.by_task.length ? (
            <BarList
              rows={o.by_task.map((m) => ({
                key: m.task,
                label: taskLabel(m.task),
                value: m.avoided,
                right: fmtFootprint(m.avoided, o.unit).value,
                sub: fmtInt(m.requests),
              }))}
            />
          ) : (
            <Empty>No data yet.</Empty>
          )}
        </Section>
      </div>
    </>
  );
}

function Mini({ k, v }: { k: string; v: number }) {
  return (
    <div className="border-l border-rule pl-2">
      <dt className="label text-[0.6rem]">{k}</dt>
      <dd className="font-mono">{fmtInt(v)}</dd>
    </div>
  );
}
