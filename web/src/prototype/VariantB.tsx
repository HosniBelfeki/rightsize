// PROTOTYPE variant B: "Field guide". Light editorial single column. The question is a sentence you fill in,
// the answer is a headline, the eco-label is an appliance-style label, and the evidence is a story, not a table.
import { useMemo, useState } from 'react'
import {
  DEFAULT_SETTINGS, LABEL_COLORS, TASKS, data, fmt, human, pct, recommend, taskLabel, unit,
  type Label, type Metric, type Settings, type TaskKey,
} from '../lib/engine'

export const name = 'Field guide'

export function VariantB() {
  const [s, setS] = useState<Settings>(DEFAULT_SETTINGS)
  const rec = useMemo(() => recommend(s), [s])
  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setS((p) => ({ ...p, [k]: v }))
  const metricWord: Record<Metric, string> = { carbon: 'carbon', energy: 'energy', water: 'water' }

  return (
    <div className="min-h-screen bg-[#f3efe6] text-[#1b1a17] font-sans selection:bg-[#d9f99d]">
      <div className="pointer-events-none fixed inset-0 opacity-[.35] mix-blend-multiply [background-image:url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22160%22 height=%22160%22><filter id=%22n%22><feTurbulence baseFrequency=%22.9%22/></filter><rect width=%22100%25%22 height=%22100%25%22 filter=%22url(%23n)%22 opacity=%22.08%22/></svg>')]" />
      <div className="relative mx-auto max-w-5xl px-8">
        {/* masthead */}
        <header className="flex items-end justify-between border-b-2 border-[#1b1a17] pb-3 pt-10">
          <div>
            <div className="font-serif text-4xl leading-none">RightSize</div>
            <div className="mt-1 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">A field guide to right-sized AI</div>
          </div>
          <div className="text-right text-[11px] uppercase tracking-[.2em] text-[#6b665c]">
            Vol. 1 · Snapshot of {new Date(data.snapshot_date).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}<br />
            {data.models.length} models · 8 providers
          </div>
        </header>

        {/* the question */}
        <section className="py-16">
          <div className="mb-6 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">Your request</div>
          <p className="font-serif text-[44px] leading-[1.25] tracking-tight">
            I&rsquo;m working on{' '}
            <Pick value={s.task} onChange={(v) => set('task', v as TaskKey)} options={TASKS.map((t) => [t.key, t.label.toLowerCase()])} />
            . I need at least{' '}
            <Pick value={String(s.floor)} onChange={(v) => set('floor', +v)} options={[0.8, 0.85, 0.9, 0.95, 1].map((f) => [String(f), pct(f)])} />{' '}
            of the best model&rsquo;s quality, a first word within{' '}
            <Pick value={String(s.maxTtft ?? 0)} onChange={(v) => set('maxTtft', +v === 0 ? null : +v)} options={[['5', '5 seconds'], ['10', '10 seconds'], ['30', '30 seconds'], ['0', 'any time']]} />
            , and I want to spare the most{' '}
            <Pick value={s.metric} onChange={(v) => set('metric', v as Metric)} options={(['carbon', 'energy', 'water'] as Metric[]).map((m) => [m, metricWord[m]])} />.
          </p>
        </section>

        {/* the answer */}
        {rec.choice && rec.baseline ? (
          <section key={`${s.task}${s.floor}${s.maxTtft}${s.metric}`} className="rise grid grid-cols-[1fr_auto] items-end gap-10 border-y border-[#1b1a17]/20 py-14">
            <div>
              <div className="mb-4 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">Our answer</div>
              <h1 className="font-serif text-[88px] leading-[.95] tracking-tight">
                Use <em className="bg-[linear-gradient(transparent_62%,#d9f99d_62%)] px-1">{rec.choice.model}</em>.
              </h1>
              <p className="mt-6 max-w-xl text-lg leading-relaxed text-[#45413a]">
                Instead of <span className="font-semibold">{rec.baseline.model}</span>, the strongest model that fits your limits, you keep{' '}
                <span className="font-semibold">{pct(rec.qualityKept)}</span> of its quality on {taskLabel(s.task).toLowerCase()} and answer
                {' '}in {rec.choice.ttft?.toFixed(0)} seconds. Across a million requests that is{' '}
                <span className="font-semibold">{human((rec.baseline.impactNow - rec.choice.impactNow) * 1e6, s.metric)}</span> you never emit.
              </p>
            </div>
            <div className="text-right">
              <div className="font-serif text-[180px] leading-[.8] tracking-tighter text-[#1f5f3f]">−{Math.round(rec.savings * 100)}<span className="text-[90px]">%</span></div>
              <div className="mt-3 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">{metricWord[s.metric]} per request</div>
            </div>
          </section>
        ) : (
          <section className="py-14 font-serif text-4xl">No model meets those limits. Try a longer wait.</section>
        )}

        {/* label + alternatives */}
        <section className="grid grid-cols-[340px_1fr] gap-14 py-16">
          <EnergyLabel task={s.task} choice={rec.choice?.model} ranked={rec.ranked} />
          <div>
            <div className="mb-4 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">If not that, then…</div>
            <ol className="divide-y divide-[#1b1a17]/15">
              {rec.ranked.filter((r) => r.feasible).slice(1, 5).map((r, i) => (
                <li key={r.model} className="grid grid-cols-[40px_1fr_auto] items-baseline gap-4 py-5">
                  <span className="font-serif text-3xl text-[#a29d92]">{i + 2}</span>
                  <div>
                    <div className="font-serif text-3xl leading-tight">{r.model}</div>
                    <div className="mt-1 text-sm text-[#6b665c]">
                      {r.provider} · {pct(r.qVsBest)} quality · first word in {r.ttft?.toFixed(1)} s
                      {r.imputed[s.task] && ' · score estimated'}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-sm tabular-nums">{fmt(r.impactNow)} {unit(s.metric)}</div>
                    <div className={`text-xs ${r.savings > 0 ? 'text-[#1f5f3f]' : 'text-[#b4432a]'}`}>{r.savings > 0 ? '−' : '+'}{pct(Math.abs(r.savings))}</div>
                  </div>
                </li>
              ))}
            </ol>
            <p className="mt-6 max-w-md text-sm leading-relaxed text-[#6b665c]">
              Planned on DriftGuard&rsquo;s P90 bound: the footprint each model is unlikely to exceed next week, not today&rsquo;s point estimate.
            </p>
          </div>
        </section>

        <Evidence />

        <footer className="border-t-2 border-[#1b1a17] py-8 pb-24 text-[11px] uppercase tracking-[.2em] text-[#6b665c]">
          Figures are modelled estimates · {data.length} answers (~1,000 tokens) · Method in docs/METHODOLOGY.md
        </footer>
      </div>
    </div>
  )
}

function Pick({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: Array<[string, string]> }) {
  const label = options.find(([k]) => k === value)?.[1] ?? value
  return (
    <span className="relative inline-block">
      <span className="cursor-pointer border-b-[3px] border-dotted border-[#1f5f3f] italic text-[#1f5f3f] transition hover:bg-[#d9f99d]/60">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="absolute inset-0 cursor-pointer opacity-0">
        {options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
    </span>
  )
}

function EnergyLabel({ task, choice, ranked }: { task: TaskKey; choice?: string; ranked: Array<{ model: string; label: Label }> }) {
  const grades: Label[] = ['A', 'B', 'C', 'D', 'E']
  const byGrade = Object.fromEntries(grades.map((g) => [g, ranked.filter((r) => r.label === g).map((r) => r.model)]))
  const choiceGrade = ranked.find((r) => r.model === choice)?.label
  return (
    <div className="self-start rounded-sm border-2 border-[#1b1a17] bg-white p-4 shadow-[6px_6px_0_#1b1a17]">
      <div className="flex items-center justify-between border-b-2 border-[#1b1a17] pb-2">
        <div className="text-xs font-black uppercase tracking-[.2em]">Eco-label</div>
        <div className="text-[10px] uppercase tracking-widest text-[#6b665c]">{taskLabel(task)}</div>
      </div>
      <div className="space-y-1.5 py-4">
        {grades.map((g, i) => (
          <div key={g} className="flex items-center gap-2">
            <div className="relative flex h-9 items-center pl-2 font-black text-xl" style={{ width: `${42 + i * 12}%`, background: LABEL_COLORS[g].bg, color: LABEL_COLORS[g].fg, clipPath: 'polygon(0 0, calc(100% - 14px) 0, 100% 50%, calc(100% - 14px) 100%, 0 100%)' }}>
              {g}
              <span className="ml-2 truncate pr-5 text-[10px] font-medium opacity-80">{byGrade[g].length} model{byGrade[g].length === 1 ? '' : 's'}</span>
            </div>
            {choiceGrade === g && (
              <div className="flex h-9 flex-1 items-center bg-[#1b1a17] pl-4 text-xs font-bold text-white" style={{ clipPath: 'polygon(14px 0, 100% 0, 100% 100%, 14px 100%, 0 50%)' }}>
                <span className="truncate pr-2">{choice}</span>
              </div>
            )}
          </div>
        ))}
      </div>
      <div className="border-t-2 border-[#1b1a17] pt-2 text-[10px] leading-snug text-[#6b665c]">
        Quality delivered per unit of energy, carbon and water (cross-efficiency DEA), graded in fifths among models that meet a 90% floor.
      </div>
    </div>
  )
}

function Evidence() {
  const w = data.backtest.weekly
  const series = [
    { k: 'rightsize_robust', label: 'RightSize, weekly', color: '#1f5f3f', width: 3 },
    { k: 'static', label: 'RightSize, chosen once', color: '#a29d92', width: 1.5 },
    { k: 'flagship', label: 'One flagship for everything', color: '#b4432a', width: 1.5 },
  ]
  const W = 900, H = 260, P = 30
  const all = series.flatMap((s) => (w[s.k] ?? []).map((p) => p.savings ?? 0))
  const lo = Math.min(-0.5, ...all), hi = Math.max(0.8, ...all)
  const n = Math.max(...series.map((s) => (w[s.k] ?? []).length))
  const X = (i: number) => P + (i / (n - 1)) * (W - 2 * P)
  const Y = (v: number) => P + (1 - (v - lo) / (hi - lo)) * (H - 2 * P)
  const sum = Object.fromEntries(data.backtest.summary.map((r) => [r.policy as string, r]))
  const rob = sum['rightsize_robust'] ?? {}
  return (
    <section className="border-t border-[#1b1a17]/20 py-16">
      <div className="mb-4 text-[11px] uppercase tracking-[.25em] text-[#6b665c]">Why you can trust it</div>
      <h2 className="max-w-3xl font-serif text-5xl leading-tight tracking-tight">
        Replayed week by week for 29 weeks, it saved <em className="text-[#1f5f3f]">{Math.round(+rob.savings_pct)}%</em> and never once dropped below the quality floor.
      </h2>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-10 w-full">
        <line x1={P} x2={W - P} y1={Y(0)} y2={Y(0)} stroke="#1b1a17" strokeOpacity={0.4} />
        <text x={W - P} y={Y(0) - 6} textAnchor="end" className="fill-[#6b665c] text-[10px] uppercase tracking-widest">baseline: best model per task</text>
        {series.map((s) => {
          const pts = (w[s.k] ?? []).map((p, i) => `${X(i)},${Y(p.savings ?? 0)}`).join(' ')
          const last = (w[s.k] ?? []).at(-1)
          return (
            <g key={s.k}>
              <polyline points={pts} fill="none" stroke={s.color} strokeWidth={s.width} strokeLinejoin="round" />
              {last && <text x={W - P + 4} y={Y(last.savings ?? 0) + 3} className="text-[10px]" fill={s.color}> </text>}
            </g>
          )
        })}
      </svg>
      <div className="mt-4 flex gap-6 text-xs text-[#45413a]">
        {series.map((s) => <span key={s.k} className="flex items-center gap-2"><i className="inline-block h-[3px] w-6" style={{ background: s.color }} />{s.label}</span>)}
      </div>
      <div className="mt-12 grid grid-cols-3 gap-10">
        {[
          [`${Math.round(+rob.savings_pct)}%`, 'less carbon than always using the best model per task'],
          [`${(+rob.quality_vs_best_pct).toFixed(0)}%`, 'of the best model’s quality kept, on average'],
          [`${(+(sum['flagship']?.worst_week_savings_pct ?? 0)).toFixed(0)}%`, 'what one flagship for everything did in its worst week'],
        ].map(([n, t]) => (
          <div key={t} className="border-t-2 border-[#1b1a17] pt-3">
            <div className="font-serif text-6xl">{n}</div>
            <div className="mt-2 text-sm text-[#6b665c]">{t}</div>
          </div>
        ))}
      </div>
    </section>
  )
}
