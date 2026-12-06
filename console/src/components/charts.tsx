import { GRADE_COLOR } from "@/lib/format";

/** Horizontal bar list. `value` drives bar length; `right` is the printed figure. */
export function BarList({
  rows,
  color = GRADE_COLOR.A,
}: {
  rows: { key: string; label: React.ReactNode; value: number; right: React.ReactNode; sub?: React.ReactNode }[];
  color?: string;
}) {
  const max = Math.max(1e-9, ...rows.map((r) => r.value));
  return (
    <ul className="divide-y divide-rule border-y border-rule">
      {rows.map((r) => (
        <li key={r.key} className="grid grid-cols-[minmax(0,13rem)_1fr_auto] items-center gap-4 py-2.5">
          <div className="truncate text-sm">{r.label}</div>
          <div className="relative h-3">
            <div className="absolute inset-y-0 left-0 transition-[width] duration-700" style={{ width: `${(r.value / max) * 100}%`, background: color }} />
          </div>
          <div className="text-right font-mono text-sm tabular-nums">
            {r.right}
            {r.sub && <span className="ml-2 text-muted">{r.sub}</span>}
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Daily requests as columns with the avoided footprint as a line. Plain SVG. */
export function DailyChart({ data }: { data: { day: string; requests: number; avoided: number }[] }) {
  const W = 1000;
  const H = 180;
  const pad = 4;
  const n = Math.max(1, data.length);
  const maxR = Math.max(1, ...data.map((d) => d.requests));
  const maxA = Math.max(1e-9, ...data.map((d) => d.avoided));
  const bw = W / n;
  const pts = data.map((d, i) => `${i * bw + bw / 2},${H - pad - (d.avoided / maxA) * (H - pad * 2 - 10)}`).join(" ");
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="block h-44 w-full" role="img" aria-label="Daily requests and footprint avoided">
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1={0} x2={W} y1={H * f} y2={H * f} stroke="#D9D5C8" strokeWidth={1} vectorEffect="non-scaling-stroke" strokeDasharray="2 4" />
        ))}
        {data.map((d, i) => {
          const h = (d.requests / maxR) * (H - pad * 2 - 10);
          return (
            <rect key={d.day} x={i * bw + bw * 0.18} width={bw * 0.64} y={H - pad - h} height={h} fill="#15201A" opacity={0.14}>
              <title>{`${d.day}: ${d.requests} requests`}</title>
            </rect>
          );
        })}
        <polyline points={pts} fill="none" stroke={GRADE_COLOR.A} strokeWidth={2.5} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        <line x1={0} x2={W} y1={H - pad} y2={H - pad} stroke="#15201A" strokeWidth={1} vectorEffect="non-scaling-stroke" />
      </svg>
      <figcaption className="mt-2 flex justify-between font-mono text-xs text-muted">
        <span>{data[0]?.day}</span>
        <span className="flex items-center gap-4 font-sans">
          <span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 bg-ink/15" /> requests</span>
          <span className="flex items-center gap-1.5"><span className="inline-block h-0.5 w-4 bg-grade-a" /> footprint avoided</span>
        </span>
        <span>{data.at(-1)?.day}</span>
      </figcaption>
    </figure>
  );
}

/** Budget meter: segmented in the A→E ramp, filled up to `pct`. */
export function BudgetMeter({ pct }: { pct: number }) {
  const clamped = Math.max(0, Math.min(1, pct));
  const color = pct >= 1 ? GRADE_COLOR.E : pct >= 0.8 ? GRADE_COLOR.D : pct >= 0.5 ? GRADE_COLOR.C : GRADE_COLOR.A;
  return (
    <div className="relative h-4 border border-ink bg-white/40" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct * 100)} aria-label="Monthly budget used">
      <div className="absolute inset-y-0 left-0 transition-[width] duration-700" style={{ width: `${clamped * 100}%`, background: color }} />
      <div className="absolute inset-y-[-4px] left-[80%] w-px bg-ink" title="80% alert" />
    </div>
  );
}
