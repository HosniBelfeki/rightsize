import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Empty, PageHeader, Section } from "@/components/page";
import { GradeLadder, GradeTab } from "@/components/ui/grade";
import { Select } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { api, errorMessage, isStaticDemo } from "@/lib/api";
import { GRADE_COLOR, TASK_LABEL } from "@/lib/format";
import type { AnswerLength, Metric, ModelPoint, PlanningMode, PointStatus, Recommendation, Unit } from "@/lib/types";

const UNIT_LABEL: Record<Unit, string> = { gCO2e: "gCO₂e", Wh: "Wh", mL: "mL" };
const METRIC_LABEL: Record<Metric, string> = { carbon: "Carbon", energy: "Energy", water: "Water" };
const MODE_HINT: Record<PlanningMode, string> = {
  expected: "Latest estimate of each model's footprint",
  robust: "DriftGuard P90: a calibrated upper bound on next week's footprint",
  cautious: "DriftGuard P90 widened by the dataset's own estimate uncertainty",
};

/** Small numbers keep two significant digits; larger ones keep fewer decimals. */
function fmtImpact(v: number) {
  if (v >= 10) return v.toFixed(1);
  if (v >= 1) return v.toFixed(2);
  return v.toPrecision(2);
}

export function ModelsPage() {
  const [task, setTask] = useState("coding");
  const [floor, setFloor] = useState(90);
  const [maxTtft, setMaxTtft] = useState(30);
  const [metric, setMetric] = useState<Metric>("carbon");
  const [mode, setMode] = useState<PlanningMode>("robust");
  const [length, setLength] = useState<AnswerLength>("Medium");

  const q = useQuery({
    queryKey: ["recommend", task, floor, maxTtft, metric, mode, length],
    queryFn: () => api.recommend({ task, floor: floor / 100, max_ttft: maxTtft, metric, mode, length }),
    placeholderData: keepPreviousData,
  });

  return (
    <>
      <PageHeader kicker="Latest snapshot · every model the dataset scores" title="Models">
        <Segmented
          label="Footprint"
          value={metric}
          onChange={setMetric}
          options={(["carbon", "energy", "water"] as Metric[]).map((m) => ({ value: m, label: METRIC_LABEL[m] }))}
        />
        <Segmented
          label="Planning mode"
          value={mode}
          onChange={setMode}
          options={(["expected", "robust", "cautious"] as PlanningMode[]).map((m) => ({
            value: m,
            label: m[0].toUpperCase() + m.slice(1),
            hint: MODE_HINT[m],
          }))}
        />
      </PageHeader>

      {/* Controls */}
      <div className="grid gap-8 border-b border-rule py-6 md:grid-cols-4">
        <div>
          <label htmlFor="task" className="label mb-2 block">
            Task
          </label>
          <Select id="task" value={task} onChange={(e) => setTask(e.target.value)}>
            {Object.entries(TASK_LABEL).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
        </div>
        <Slider id="floor" label="Minimum quality" value={floor} min={isStaticDemo ? 80 : 50} max={isStaticDemo ? 95 : 100} step={isStaticDemo ? 5 : 1} onChange={setFloor} suffix="% of best" />
        <Slider id="ttft" label="Max wait for first token" value={maxTtft} min={5} max={60} step={1} onChange={setMaxTtft} suffix=" s" disabled={isStaticDemo} />
        <div>
          <p className="label mb-2">Answer length</p>
          <Segmented
            label="Answer length"
            value={length}
            onChange={setLength}
            options={(["Short", "Medium", "Long"] as AnswerLength[]).map((l) => ({ value: l, label: l }))}
          />
        </div>
      </div>

      {q.isPending && <div className="ramp mt-10 h-1 w-40 animate-pulse" />}
      {q.error && <p className="mt-10 text-grade-e">{errorMessage(q.error)}</p>}
      {q.data && <Body r={q.data} />}
    </>
  );
}

function Slider({
  id,
  label,
  value,
  min,
  max,
  step,
  onChange,
  suffix,
  disabled,
}: {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  suffix: string;
  disabled?: boolean;
}) {
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <label htmlFor={id} className="label">
          {label}
        </label>
        <span className="font-mono text-sm">
          {value}
          {suffix}
        </span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        disabled={disabled}
        title={disabled ? "Fixed at 30 s in the static demo" : undefined}
        className="w-full cursor-pointer accent-[#15201A] disabled:cursor-not-allowed disabled:opacity-50"
      />
    </div>
  );
}

function Body({ r }: { r: Recommendation }) {
  const unit = UNIT_LABEL[r.unit];
  const same = r.choice.model === r.baseline.model;
  return (
    <>
      <p className="mt-6 text-sm text-muted">
        {r.task_description} Quality measured with {r.benchmarks.join(", ")}.
      </p>

      {/* Decision */}
      <div className="grid border-b border-rule md:grid-cols-[1.3fr_1fr_1fr]">
        <div className="py-8 md:pr-10">
          <p className="label mb-3">Recommended</p>
          <div className="flex items-center gap-4">
            <GradeTab grade={r.choice.grade} size="lg" />
            <span className="display text-5xl">{r.choice.model}</span>
          </div>
          <p className="mt-3 text-sm text-muted">
            {r.choice.company} · first token in {r.choice.ttft_s} s ·{" "}
            <span className="font-mono text-ink">
              {fmtImpact(r.choice.impact)} {unit}
            </span>{" "}
            per query
          </p>
          {!same && (
            <p className="mt-5 text-sm">
              <span className="label mr-2">Instead of</span>
              <span className="font-medium line-through decoration-grade-e">{r.baseline.model}</span>
              <span className="ml-2 text-muted">
                best usable model · {fmtImpact(r.baseline.impact)} {unit}
              </span>
            </p>
          )}
        </div>
        <div className="border-rule py-8 md:border-l md:px-10">
          <p className="label mb-3">{METRIC_LABEL[r.metric]} avoided</p>
          <span className="display text-8xl text-grade-a">{r.savings_pct.toFixed(0)}%</span>
          <p className="mt-3 text-sm text-muted">per query, against the best usable model for this task</p>
        </div>
        <div className="border-rule py-8 md:border-l md:pl-10">
          <p className="label mb-3">Quality kept</p>
          <span className="display text-8xl">{r.quality_kept_pct.toFixed(0)}%</span>
          <p className="mt-3 text-sm text-muted">floor set at {Math.round(r.floor * 100)}% of the best model's score</p>
        </div>
      </div>
      {r.notes.length > 0 && (
        <ul className="mt-4 space-y-1 text-sm text-muted">
          {r.notes.map((n) => (
            <li key={n}>· {n}</li>
          ))}
        </ul>
      )}

      <Section title="Quality and footprint" aside={`${r.points.length} models · ${METRIC_LABEL[r.metric].toLowerCase()} per query, log scale`}>
        <Scatter r={r} />
      </Section>

      <div className="grid gap-x-12 lg:grid-cols-[1.5fr_1fr]">
        <Section title="Options that meet your limits" aside={`${r.options.length} shown`}>
          <OptionsTable r={r} />
        </Section>
        <Section title="Eco-label" aside={`${r.labels.length} graded · ${r.below_floor} below the floor`}>
          <EcoLabels r={r} />
        </Section>
      </div>
    </>
  );
}

const STATUS_STYLE: Record<PointStatus, { fill: string; r: number; label: string }> = {
  recommended: { fill: GRADE_COLOR.A, r: 9, label: "Recommended" },
  baseline: { fill: GRADE_COLOR.E, r: 9, label: "Best model (baseline)" },
  feasible: { fill: GRADE_COLOR.B, r: 5, label: "Meets the quality floor" },
  below: { fill: "#C9C5B8", r: 4.5, label: "Below the floor" },
};

/** Quality against footprint (log scale), with the Pareto frontier and the quality floor. Plain SVG. */
function Scatter({ r }: { r: Recommendation }) {
  const W = 1000;
  const H = 420;
  const m = { l: 56, r: 20, t: 16, b: 44 };
  const xs = r.points.map((p) => p.impact).filter((v) => v > 0);
  const ys = r.points.map((p) => p.quality);
  const lo = Math.log10(Math.min(...xs) / 1.3);
  const hi = Math.log10(Math.max(...xs) * 1.3);
  const qMin = Math.min(...ys);
  const qMax = Math.max(...ys);
  const pad = (qMax - qMin) * 0.08 || 1;
  const y0 = Math.max(0, qMin - pad);
  const y1 = qMax + pad;
  const sx = (v: number) => m.l + ((Math.log10(Math.max(v, 1e-9)) - lo) / (hi - lo)) * (W - m.l - m.r);
  const sy = (v: number) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const xticks: number[] = [];
  for (let e = -4; e <= 4; e++) for (const k of [1, 2, 5]) {
    const t = k * 10 ** e;
    if (Math.log10(t) >= lo && Math.log10(t) <= hi) xticks.push(t);
  }
  // Round tick steps (5, 10, 20...) so the axis reads 0, 10, 20 rather than odd values.
  const raw = (y1 - y0) / 5;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((k) => k * mag).find((v) => v >= raw) ?? raw;
  const yticks: number[] = [];
  for (let t = Math.ceil(y0 / step) * step; t <= y1; t += step) yticks.push(Math.round(t * 100) / 100);
  const order: PointStatus[] = ["below", "feasible", "baseline", "recommended"];
  const points = [...r.points].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));
  const front = r.front.map((p) => `${sx(p.impact)},${sy(p.quality)}`).join(" ");

  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" role="img" aria-label="Quality against footprint for every model">
        {yticks.map((t) => (
          <g key={`y${t}`}>
            <line x1={m.l} x2={W - m.r} y1={sy(t)} y2={sy(t)} stroke="#D9D5C8" strokeDasharray="2 4" />
            <text x={m.l - 10} y={sy(t) + 4} textAnchor="end" className="fill-muted font-mono text-[11px]">
              {t}
            </text>
          </g>
        ))}
        {xticks.map((t) => (
          <g key={`x${t}`}>
            <line x1={sx(t)} x2={sx(t)} y1={m.t} y2={H - m.b} stroke="#D9D5C8" strokeDasharray="2 4" />
            <text x={sx(t)} y={H - m.b + 18} textAnchor="middle" className="fill-muted font-mono text-[11px]">
              {t >= 1 ? t : t.toPrecision(1)}
            </text>
          </g>
        ))}
        <line x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} stroke="#15201A" />
        <line x1={m.l} x2={W - m.r} y1={sy(r.floor_quality)} y2={sy(r.floor_quality)} stroke="#15201A" strokeDasharray="6 4" opacity={0.6} />
        <text x={W - m.r - 4} y={sy(r.floor_quality) - 6} textAnchor="end" className="fill-ink text-[11px] font-semibold uppercase tracking-widest">
          Floor · {Math.round(r.floor * 100)}% of best
        </text>
        <polyline points={front} fill="none" stroke="#15201A" strokeWidth={1.2} strokeDasharray="1 4" strokeLinecap="round" />
        {points.map((p) => {
          const st = STATUS_STYLE[p.status];
          return (
            <circle key={p.model} cx={sx(p.impact)} cy={sy(p.quality)} r={st.r} fill={st.fill} stroke="#F5F3EC" strokeWidth={p.status === "recommended" || p.status === "baseline" ? 2.5 : 1}>
              <title>{`${p.model} (${p.company})\nquality ${p.quality} · ${fmtImpact(p.impact)} ${UNIT_LABEL[r.unit]} per query · first token ${p.ttft_s} s${p.grade ? ` · eco-label ${p.grade}` : ""}`}</title>
            </circle>
          );
        })}
        <text x={(W + m.l) / 2} y={H - 6} textAnchor="middle" className="fill-muted text-[12px]">
          {METRIC_LABEL[r.metric]} per query ({UNIT_LABEL[r.unit]}, log scale)
        </text>
        <text x={14} y={(H - m.b) / 2} textAnchor="middle" transform={`rotate(-90 14 ${(H - m.b) / 2})`} className="fill-muted text-[12px]">
          {r.task_label} score
        </text>
      </svg>
      <figcaption className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm">
        {(["recommended", "baseline", "feasible", "below"] as PointStatus[]).map((s) => (
          <span key={s} className="flex items-center gap-2">
            <span className="inline-block h-3 w-3 rounded-full" style={{ background: STATUS_STYLE[s].fill }} />
            {STATUS_STYLE[s].label}
          </span>
        ))}
        <span className="flex items-center gap-2">
          <span className="inline-block w-5 border-t border-dotted border-ink" /> Pareto frontier
        </span>
      </figcaption>
    </figure>
  );
}

function OptionsTable({ r }: { r: Recommendation }) {
  const unit = UNIT_LABEL[r.unit];
  if (!r.options.length) return <Empty>No model meets these limits.</Empty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-y border-ink text-left">
            <Th>Model</Th>
            <Th>Label</Th>
            <Th right>Quality</Th>
            <Th right>Expected</Th>
            <Th right>P90</Th>
            <Th right>Saving</Th>
            <Th right>First token</Th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule">
          {r.options.map((o) => (
            <tr key={o.model} className={o.model === r.choice.model ? "bg-grade-a/8" : undefined}>
              <td className="py-2.5 pr-3">
                <span className="font-medium">{o.model}</span>
                <span className="block text-xs text-muted">
                  {o.company}
                  {o.estimated && " · score estimated"}
                </span>
              </td>
              <td className="py-2.5 pr-3">
                <GradeTab grade={o.grade} size="sm" />
              </td>
              <Td>{o.quality_vs_best_pct.toFixed(0)}%</Td>
              <Td>
                {fmtImpact(o.impact_p50)} <span className="text-muted">±{o.uncertainty_pct}%</span>
              </Td>
              <Td>{fmtImpact(o.impact_p90)}</Td>
              <Td className={o.savings_pct > 0 ? "text-grade-a" : undefined}>{o.savings_pct}%</Td>
              <Td>{o.ttft_s} s</Td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-muted">
        Footprint per query in {unit}. Expected is the latest estimate with the dataset's own uncertainty; P90 is DriftGuard's bound on next week. Saving is against {r.baseline.model}.
      </p>
    </div>
  );
}

function Th({ children, right }: { children: React.ReactNode; right?: boolean }) {
  return <th className={`label py-2 pr-3 font-semibold ${right ? "text-right" : ""}`}>{children}</th>;
}

function Td({ children, className }: { children: React.ReactNode; className?: string }) {
  return <td className={`py-2.5 pr-3 text-right font-mono tabular-nums ${className ?? ""}`}>{children}</td>;
}

function EcoLabels({ r }: { r: Recommendation }) {
  if (!r.labels.length) return <Empty>No model meets the floor for this task.</Empty>;
  const chosen: ModelPoint = r.choice;
  return (
    <div className="grid grid-cols-[auto_1fr] gap-6">
      <GradeLadder active={chosen.grade} />
      <div>
        <ul className="divide-y divide-rule border-y border-rule">
          {r.labels.map((l) => (
            <li key={l.model} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 py-2">
              <GradeTab grade={l.grade} size="sm" />
              <div className="min-w-0">
                <p className={`truncate text-sm ${l.model === chosen.model ? "font-semibold" : ""}`}>{l.model}</p>
                <div className="mt-1 h-1.5 bg-paper-2">
                  <div className="h-full" style={{ width: `${Math.max(2, l.eco_score)}%`, background: GRADE_COLOR[l.grade] }} />
                </div>
              </div>
              <span className="font-mono text-xs text-muted">{l.eco_score.toFixed(0)}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted">
          Like an appliance energy label, for the models that meet your quality floor. Score 0 to 100: quality delivered for the energy, carbon and water used (cross-efficiency DEA). A is the top fifth.
        </p>
      </div>
    </div>
  );
}
