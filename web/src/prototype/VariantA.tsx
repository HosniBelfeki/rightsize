// PROTOTYPE variant A: "Mission control". Dense dark dashboard; the quality-vs-footprint scatter is the hero,
// tasks live in a left rail with their live savings, controls sit beside the chart.
import { useMemo, useState } from 'react'
import {
  DEFAULT_SETTINGS, LABEL_COLORS, TASKS, data, fmt, human, paretoFront, pct, recommend, unit,
  type Metric, type Mode, type Ranked, type Settings,
} from '../lib/engine'

export const name = 'Mission control'

export function VariantA() {
  const [s, setS] = useState<Settings>(DEFAULT_SETTINGS)
  const [hover, setHover] = useState<string | null>(null)
  const rec = useMemo(() => recommend(s), [s])
  const perTask = useMemo(() => TASKS.map((t) => ({ t, r: recommend({ ...s, task: t.key }) })), [s])
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setS((p) => ({ ...p, [k]: v }))
  const volume = 1_000_000

  return (
    <div className="min-h-screen bg-[#07090c] text-zinc-200 font-sans">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(60%_40%_at_70%_0%,rgba(16,185,129,.12),transparent),radial-gradient(40%_30%_at_0%_100%,rgba(56,189,248,.08),transparent)]" />
      {/* top bar */}
      <header className="relative flex items-center gap-6 border-b border-white/5 px-6 py-3">
        <div className="flex items-center gap-2">
          <div className="grid size-7 place-items-center rounded-md bg-gradient-to-br from-emerald-400 to-teal-600 text-[11px] font-black text-black">RS</div>
          <span className="font-semibold tracking-tight text-white">RightSize</span>
          <span className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-[10px] text-zinc-500">snapshot {data.snapshot_date} · {data.length} answers</span>
        </div>
        <div className="ml-auto flex items-center gap-3">
          <Seg value={s.metric} onChange={(v) => set('metric', v as Metric)} options={[['carbon', 'CO₂'], ['energy', 'Energy'], ['water', 'Water']]} />
          <Seg value={s.mode} onChange={(v) => set('mode', v as Mode)} options={[['expected', 'P50'], ['robust', 'P90'], ['cautious', 'Cautious']]} />
        </div>
      </header>

      <div className="relative grid grid-cols-[240px_1fr] gap-0">
        {/* task rail */}
        <nav className="min-h-[calc(100vh-53px)] border-r border-white/5 p-3">
          <div className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[.18em] text-zinc-500">Workloads</div>
          {perTask.map(({ t, r }) => {
            const active = t.key === s.task
            return (
              <button key={t.key} onClick={() => set('task', t.key)}
                className={`group mb-1 flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left transition ${active ? 'bg-emerald-400/10 ring-1 ring-emerald-400/30' : 'hover:bg-white/[.03]'}`}>
                <div className="min-w-0 flex-1">
                  <div className={`truncate text-[13px] ${active ? 'text-white' : 'text-zinc-300'}`}>{t.label}</div>
                  <div className="truncate font-mono text-[10px] text-zinc-500">{r.choice?.model ?? 'no option'}</div>
                </div>
                <div className={`font-mono text-xs tabular-nums ${r.savings > 0.5 ? 'text-emerald-400' : r.savings > 0.2 ? 'text-emerald-300/70' : 'text-zinc-500'}`}>
                  −{pct(Math.max(0, r.savings))}
                </div>
              </button>
            )
          })}
          <div className="mt-6 rounded-lg border border-white/5 bg-white/[.02] p-3 text-[11px] leading-relaxed text-zinc-500">
            Backtest: <span className="text-emerald-400">59% less CO₂</span> vs best-model-per-task at 95% quality, 0 floor breaches over 29 weeks.
          </div>
        </nav>

        <main className="space-y-4 p-5">
          {/* hero row */}
          {rec.choice && rec.baseline && (
            <section className="rise grid grid-cols-[1.4fr_1fr_1fr_1fr] gap-4">
              <Panel className="relative overflow-hidden">
                <div className="absolute -right-10 -top-10 size-40 rounded-full bg-emerald-500/10 blur-2xl" />
                <Kicker>Recommended for {TASKS.find((t) => t.key === s.task)!.label}</Kicker>
                <div className="mt-2 flex items-center gap-3">
                  <EcoChip label={rec.choice.label} big />
                  <div>
                    <div className="text-2xl font-semibold tracking-tight text-white">{rec.choice.model}</div>
                    <div className="text-xs text-zinc-500">{rec.choice.provider} · first token {rec.choice.ttft?.toFixed(1)} s · ±{pct(rec.choice.cv ?? 0)} estimate</div>
                  </div>
                </div>
                <div className="mt-4 flex items-center gap-2 text-xs text-zinc-500">
                  <span className="line-through decoration-rose-400/60">{rec.baseline.model}</span>
                  <span>→ replaced (best usable model)</span>
                </div>
              </Panel>
              <Panel><Kicker>Footprint avoided</Kicker><Ring value={rec.savings} /></Panel>
              <Panel>
                <Kicker>Quality kept</Kicker>
                <div className="mt-3 font-mono text-4xl font-medium tabular-nums text-white">{pct(rec.qualityKept, 1)}</div>
                <Bar value={rec.qualityKept} floor={s.floor} />
                <div className="mt-2 text-[11px] text-zinc-500">floor {pct(s.floor)}</div>
              </Panel>
              <Panel>
                <Kicker>Saved per 1M requests</Kicker>
                <div className="mt-3 font-mono text-4xl font-medium tabular-nums text-emerald-400">
                  {human((rec.baseline.impactNow - rec.choice.impactNow) * volume, s.metric)}
                </div>
                <div className="mt-2 text-[11px] text-zinc-500">
                  {fmt(rec.choice.impactNow)} vs {fmt(rec.baseline.impactNow)} {unit(s.metric)}/query
                </div>
              </Panel>
            </section>
          )}

          {/* chart + controls */}
          <section className="grid grid-cols-[1fr_280px] gap-4">
            <Panel className="p-0">
              <div className="flex items-center justify-between px-4 pt-4">
                <Kicker>Quality vs {data.metrics[s.metric].label.toLowerCase()} per query · {rec.ranked.length} models</Kicker>
                <div className="flex items-center gap-3 text-[10px] text-zinc-500">
                  <span className="flex items-center gap-1"><i className="inline-block h-px w-4 bg-emerald-400" /> Pareto front</span>
                  <span className="flex items-center gap-1"><i className="inline-block h-2 w-4 bg-emerald-400/10" /> meets floor</span>
                </div>
              </div>
              <Scatter rows={rec.ranked} choice={rec.choice} baseline={rec.baseline} floor={s.floor} hover={hover} setHover={setHover} metric={s.metric} />
            </Panel>
            <Panel className="space-y-6">
              <Slider label="Quality floor" value={s.floor} min={0.7} max={1} step={0.01} display={pct(s.floor)} onChange={(v) => set('floor', v)} />
              <Slider label="Max first token" value={s.maxTtft ?? 60} min={2} max={60} step={1} display={s.maxTtft == null ? 'no cap' : `${s.maxTtft} s`}
                onChange={(v) => set('maxTtft', v >= 60 ? null : v)} />
              <div>
                <Kicker>Planning mode</Kicker>
                <p className="mt-2 text-xs leading-relaxed text-zinc-400">{data.modes[s.mode]}</p>
              </div>
              {rec.excluded.length > 0 && (
                <div className="text-[11px] text-zinc-500">{rec.excluded.length} models hidden (too slow or not scored for this task)</div>
              )}
            </Panel>
          </section>

          {/* ranked table */}
          <Panel className="p-0">
            <div className="px-4 pt-4"><Kicker>Ranking · greenest first among models that meet the floor</Kicker></div>
            <table className="mt-2 w-full text-[13px]">
              <thead className="text-left text-[10px] uppercase tracking-wider text-zinc-500">
                <tr className="border-b border-white/5">
                  <th className="px-4 py-2 font-medium">Label</th><th className="font-medium">Model</th><th className="font-medium">Quality vs best</th>
                  <th className="font-medium">{unit(s.metric)}/query</th><th className="font-medium">Saving</th><th className="pr-4 text-right font-medium">TTFT</th>
                </tr>
              </thead>
              <tbody>
                {rec.ranked.slice(0, 14).map((r) => {
                  const max = Math.max(...rec.ranked.map((x) => x.impactNow))
                  return (
                    <tr key={r.model} onMouseEnter={() => setHover(r.model)} onMouseLeave={() => setHover(null)}
                      className={`border-b border-white/[.03] transition ${hover === r.model ? 'bg-white/[.04]' : ''} ${r.feasible ? '' : 'opacity-40'}`}>
                      <td className="px-4 py-2"><EcoChip label={r.label} /></td>
                      <td className="py-2">
                        <span className={r.model === rec.choice?.model ? 'text-emerald-300' : 'text-zinc-200'}>{r.model}</span>
                        <span className="ml-2 text-[11px] text-zinc-500">{r.provider}</span>
                        {r.imputed[s.task] && <span className="ml-2 rounded bg-amber-400/10 px-1 text-[10px] text-amber-300">imputed</span>}
                      </td>
                      <td className="w-48 py-2"><Bar value={r.qVsBest} floor={s.floor} inline /></td>
                      <td className="w-56 py-2">
                        <div className="flex items-center gap-2">
                          <div className="relative h-1.5 w-28 rounded-full bg-white/5">
                            <div className="h-full rounded-full bg-sky-400/70" style={{ width: `${(r.impactNow / max) * 100}%` }} />
                          </div>
                          <span className="font-mono text-xs tabular-nums">{fmt(r.impactNow)}</span>
                        </div>
                      </td>
                      <td className={`py-2 font-mono text-xs tabular-nums ${r.savings > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{r.savings > 0 ? '−' : '+'}{pct(Math.abs(r.savings))}</td>
                      <td className="pr-4 text-right font-mono text-xs tabular-nums text-zinc-400">{r.ttft?.toFixed(1)}s</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </Panel>
          <div className="h-16" />
        </main>
      </div>
    </div>
  )
}

function Scatter({ rows, choice, baseline, floor, hover, setHover, metric }: {
  rows: Ranked[]; choice: Ranked | null; baseline: Ranked | null; floor: number; hover: string | null; setHover: (m: string | null) => void; metric: Metric
}) {
  const W = 900, H = 420, P = { l: 52, r: 20, t: 20, b: 40 }
  if (!rows.length) return null
  const xs = rows.map((r) => Math.log10(r.impactNow))
  const x0 = Math.floor(Math.min(...xs) * 4) / 4, x1 = Math.ceil(Math.max(...xs) * 4) / 4
  const qmax = Math.max(...rows.map((r) => r.q))
  const y1 = Math.ceil(qmax / 10) * 10
  const y0 = Math.max(0, Math.floor(Math.min(...rows.map((r) => r.q)) / 10) * 10)
  const X = (v: number) => P.l + ((Math.log10(v) - x0) / (x1 - x0)) * (W - P.l - P.r)
  const Y = (q: number) => P.t + (1 - (q - y0) / (y1 - y0)) * (H - P.t - P.b)
  const front = paretoFront(rows)
  const fy = Y(qmax * floor)
  const ticks: number[] = []
  for (let e = Math.floor(x0); e <= Math.ceil(x1); e++) for (const m of [1, 2, 5]) { const v = m * 10 ** e; if (Math.log10(v) >= x0 && Math.log10(v) <= x1) ticks.push(v) }
  const hv = rows.find((r) => r.model === hover)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
      <rect x={P.l} y={P.t} width={W - P.l - P.r} height={Math.max(0, fy - P.t)} fill="rgba(16,185,129,.06)" />
      <line x1={P.l} x2={W - P.r} y1={fy} y2={fy} stroke="rgba(16,185,129,.5)" strokeDasharray="4 4" />
      <text x={W - P.r - 4} y={fy - 6} textAnchor="end" className="fill-emerald-400/80 font-mono text-[10px]">floor {pct(floor)}</text>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={X(t)} x2={X(t)} y1={P.t} y2={H - P.b} stroke="rgba(255,255,255,.04)" />
          <text x={X(t)} y={H - P.b + 16} textAnchor="middle" className="fill-zinc-500 font-mono text-[10px]">{t}</text>
        </g>
      ))}
      {Array.from({ length: (y1 - y0) / 10 + 1 }, (_, i) => y0 + i * 10).map((q) => (
        <g key={q}>
          <line x1={P.l} x2={W - P.r} y1={Y(q)} y2={Y(q)} stroke="rgba(255,255,255,.04)" />
          <text x={P.l - 8} y={Y(q) + 3} textAnchor="end" className="fill-zinc-500 font-mono text-[10px]">{q}</text>
        </g>
      ))}
      <text x={(W + P.l) / 2} y={H - 6} textAnchor="middle" className="fill-zinc-500 text-[10px]">{unit(metric)} per query (log) → greener on the left</text>
      <text x={14} y={(H - P.b) / 2} textAnchor="middle" transform={`rotate(-90 14 ${(H - P.b) / 2})`} className="fill-zinc-500 text-[10px]">task quality score</text>
      <polyline points={front.map((r) => `${X(r.impactNow)},${Y(r.q)}`).join(' ')} fill="none" stroke="#34d399" strokeWidth={1.5} strokeOpacity={0.7} />
      {rows.map((r) => {
        const isC = r.model === choice?.model, isB = r.model === baseline?.model
        const c = r.feasible ? LABEL_COLORS[r.label].bg : '#3f3f46'
        return (
          <g key={r.model} onMouseEnter={() => setHover(r.model)} onMouseLeave={() => setHover(null)} className="cursor-pointer">
            <circle cx={X(r.impactNow)} cy={Y(r.q)} r={isC || isB ? 7 : hover === r.model ? 6 : 4.5} fill={c} fillOpacity={r.feasible ? 0.9 : 0.6} stroke={isC ? '#fff' : isB ? '#fb7185' : 'transparent'} strokeWidth={2} style={{ transition: 'all .3s' }} />
            {isC && <circle cx={X(r.impactNow)} cy={Y(r.q)} r={14} fill="none" stroke="#34d399" strokeOpacity={0.4}><animate attributeName="r" values="9;18;9" dur="2.4s" repeatCount="indefinite" /><animate attributeName="stroke-opacity" values=".6;0;.6" dur="2.4s" repeatCount="indefinite" /></circle>}
            {(isC || isB) && <text x={X(r.impactNow) + 12} y={Y(r.q) + 4} className={`text-[11px] font-medium ${isC ? 'fill-emerald-300' : 'fill-rose-300'}`}>{isC ? '★ ' : ''}{r.model}</text>}
          </g>
        )
      })}
      {hv && (
        <g transform={`translate(${Math.min(X(hv.impactNow) + 12, W - 220)},${Math.max(Y(hv.q) - 60, 10)})`} pointerEvents="none">
          <rect width={200} height={52} rx={6} fill="#111827" stroke="rgba(255,255,255,.12)" />
          <text x={10} y={18} className="fill-white text-[11px] font-medium">{hv.model}</text>
          <text x={10} y={34} className="fill-zinc-400 font-mono text-[10px]">q {hv.q.toFixed(1)} · {pct(hv.qVsBest)} of best</text>
          <text x={10} y={46} className="fill-zinc-400 font-mono text-[10px]">{fmt(hv.impactNow)} {unit(metric)} · ttft {hv.ttft?.toFixed(1)}s</text>
        </g>
      )}
    </svg>
  )
}

const Panel = ({ children, className = '' }: { children: React.ReactNode; className?: string }) => (
  <div className={`rounded-xl border border-white/[.06] bg-white/[.025] p-4 backdrop-blur ${className}`}>{children}</div>
)
const Kicker = ({ children }: { children: React.ReactNode }) => (
  <div className="text-[10px] font-semibold uppercase tracking-[.18em] text-zinc-500">{children}</div>
)
function EcoChip({ label, big }: { label: Ranked['label']; big?: boolean }) {
  const c = LABEL_COLORS[label]
  if (label === 'below floor') return <span className="rounded px-1.5 py-0.5 text-[10px] text-zinc-500 ring-1 ring-white/10">below</span>
  return (
    <span className={`grid place-items-center rounded-md font-black ${big ? 'size-12 text-2xl' : 'size-6 text-xs'}`} style={{ background: c.bg, color: c.fg, boxShadow: big ? `0 0 30px -4px ${c.bg}` : undefined }}>{label}</span>
  )
}
function Ring({ value }: { value: number }) {
  const r = 34, C = 2 * Math.PI * r, v = Math.max(0, Math.min(1, value))
  return (
    <div className="mt-2 flex items-center gap-4">
      <svg width={84} height={84} className="-rotate-90">
        <circle cx={42} cy={42} r={r} stroke="rgba(255,255,255,.06)" strokeWidth={8} fill="none" />
        <circle cx={42} cy={42} r={r} stroke="url(#g)" strokeWidth={8} fill="none" strokeLinecap="round" strokeDasharray={C} strokeDashoffset={C * (1 - v)} style={{ transition: 'stroke-dashoffset .7s cubic-bezier(.2,.7,.2,1)' }} />
        <defs><linearGradient id="g"><stop offset="0" stopColor="#34d399" /><stop offset="1" stopColor="#22d3ee" /></linearGradient></defs>
      </svg>
      <div className="font-mono text-4xl font-medium tabular-nums text-white">{pct(v)}</div>
    </div>
  )
}
function Bar({ value, floor, inline }: { value: number; floor: number; inline?: boolean }) {
  return (
    <div className={`flex items-center gap-2 ${inline ? '' : 'mt-3'}`}>
      <div className="relative h-1.5 flex-1 rounded-full bg-white/5">
        <div className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-emerald-300" style={{ width: `${Math.min(1, value) * 100}%`, transition: 'width .5s' }} />
        <div className="absolute -top-1 h-3.5 w-px bg-white/50" style={{ left: `${floor * 100}%` }} />
      </div>
      {inline && <span className="w-12 text-right font-mono text-xs tabular-nums text-zinc-400">{pct(value, 1)}</span>}
    </div>
  )
}
function Seg({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: Array<[string, string]> }) {
  return (
    <div className="flex rounded-lg bg-white/5 p-0.5 text-xs">
      {options.map(([k, l]) => (
        <button key={k} onClick={() => onChange(k)} className={`rounded-md px-2.5 py-1 transition ${value === k ? 'bg-emerald-400 text-black font-medium' : 'text-zinc-400 hover:text-white'}`}>{l}</button>
      ))}
    </div>
  )
}
function Slider({ label, value, min, max, step, display, onChange }: { label: string; value: number; min: number; max: number; step: number; display: string; onChange: (v: number) => void }) {
  return (
    <label className="block">
      <div className="flex items-baseline justify-between"><span className="text-[10px] font-semibold uppercase tracking-[.18em] text-zinc-500">{label}</span><span className="font-mono text-sm text-white">{display}</span></div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} className="mt-3 w-full accent-emerald-400" />
    </label>
  )
}
