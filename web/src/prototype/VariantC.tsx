// PROTOTYPE variant C: "Gateway console". Prompt-first: the primary affordance is typing a request. The page shows
// the routing trace step by step and keeps a running ledger of what this session avoided. No settings panel at all;
// the floor comes from the detected difficulty, like the proxy does.
import { useEffect, useMemo, useRef, useState } from 'react'
import { data, fmt, human, pct, recommend, route, taskLabel, type Recommendation, type RouteDecision } from '../lib/engine'

export const name = 'Gateway console'

interface Entry { id: number; prompt: string; d: RouteDecision; rec: Recommendation; floor: number }

export function VariantC() {
  const [text, setText] = useState(data.router_samples[0]?.prompt ?? '')
  const [log, setLog] = useState<Entry[]>([])
  const [step, setStep] = useState(0)
  const ta = useRef<HTMLTextAreaElement>(null)
  const live = useMemo(() => route(text), [text])
  const current = log[0]

  const submit = (p = text) => {
    if (!p.trim()) return
    const d = route(p)
    const floor = data.difficulty_floor[d.difficulty]
    const rec = recommend({ task: d.task, floor, maxTtft: 30, metric: 'carbon', mode: 'robust' })
    setLog((l) => [{ id: Date.now(), prompt: p, d, rec, floor }, ...l].slice(0, 40))
    setStep(0)
  }
  const seeded = useRef(false)
  useEffect(() => {
    if (seeded.current) return
    seeded.current = true
    submit()
  }, [])
  useEffect(() => {
    if (!current || step >= 5) return
    const t = setTimeout(() => setStep((s) => s + 1), 280)
    return () => clearTimeout(t)
  }, [current, step])

  const totals = log.reduce(
    (a, e) => (e.rec.choice && e.rec.baseline ? { saved: a.saved + e.rec.baseline.impactNow - e.rec.choice.impactNow, base: a.base + e.rec.baseline.impactNow } : a),
    { saved: 0, base: 0 },
  )

  return (
    <div className="min-h-screen bg-[#0a0a0a] font-mono text-[13px] text-zinc-300">
      <div className="pointer-events-none fixed inset-0 bg-[repeating-linear-gradient(0deg,rgba(255,255,255,.015)_0_1px,transparent_1px_3px)]" />
      <div className="relative grid min-h-screen grid-cols-[1fr_380px]">
        <main className="flex flex-col px-12 py-8">
          <header className="flex items-center gap-3 text-xs">
            <span className="size-2 rounded-full bg-[#c6f432] shadow-[0_0_12px_#c6f432]" />
            <span className="text-white">rightsize</span><span className="text-zinc-600">/</span><span className="text-[#c6f432]">auto</span>
            <span className="ml-3 rounded border border-zinc-800 px-2 py-0.5 text-zinc-500">POST http://127.0.0.1:8787/v1/chat/completions</span>
            <span className="ml-auto text-zinc-600">snapshot {data.snapshot_date} · DriftGuard P90 · carbon</span>
          </header>

          {/* prompt */}
          <section className="mt-16">
            <div className="mb-3 text-xs text-zinc-600">// type any request, the gateway picks the greenest model that is good enough</div>
            <div className="group relative rounded-lg border border-zinc-800 bg-zinc-950 focus-within:border-[#c6f432]/60 focus-within:shadow-[0_0_0_4px_rgba(198,244,50,.06)]">
              <span className="absolute left-4 top-4 text-[#c6f432]">&gt;</span>
              <textarea ref={ta} value={text} onChange={(e) => setText(e.target.value)} rows={3}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
                className="w-full resize-none bg-transparent py-4 pl-9 pr-32 font-sans text-xl leading-relaxed text-white outline-none placeholder:text-zinc-700"
                placeholder="Debug this Python function, it raises a KeyError" />
              <button onClick={() => submit()} className="absolute bottom-3 right-3 rounded-md bg-[#c6f432] px-3 py-1.5 text-xs font-bold text-black hover:brightness-110">ROUTE ⏎</button>
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-zinc-500">
              <span>live:</span>
              <Tag>{taskLabel(live.task)}</Tag><Tag>{live.difficulty}</Tag><Tag>{live.length}</Tag>
              {live.matches.slice(0, 6).map((m) => <Tag key={m} dim>“{m}”</Tag>)}
            </div>
            <div className="mt-6 flex flex-wrap gap-2">
              {data.router_samples.slice(0, 10).map((s) => (
                <button key={s.prompt} onClick={() => { setText(s.prompt); submit(s.prompt) }}
                  className="max-w-xs truncate rounded-full border border-zinc-800 px-3 py-1 text-left font-sans text-xs text-zinc-400 transition hover:border-zinc-600 hover:text-white">
                  {s.lang === 'fr' ? '🇫🇷 ' : ''}{s.prompt}
                </button>
              ))}
            </div>
          </section>

          {/* trace */}
          {current && (
            <section key={current.id} className="mt-12 grid grid-cols-[1fr_1.1fr] gap-10">
              <ol className="relative space-y-5 border-l border-zinc-800 pl-6">
                <Step n={1} on={step >= 1} title="detect task">
                  <b className="text-white">{taskLabel(current.d.task)}</b> <span className="text-zinc-600">conf {pct(current.d.confidence)}</span>
                  <div className="mt-1 text-zinc-500">{current.d.matches.length ? current.d.matches.slice(0, 6).map((m) => `“${m}”`).join(' ') : 'no keywords → general'}</div>
                </Step>
                <Step n={2} on={step >= 2} title="rate difficulty → quality floor">
                  <b className="text-white">{current.d.difficulty}</b> → floor <b className="text-[#c6f432]">{pct(current.floor)}</b>
                  <div className="mt-1 text-zinc-500">{current.d.signals.join(', ') || 'no strong signal'}</div>
                </Step>
                <Step n={3} on={step >= 3} title="filter candidates">
                  {data.models.length} models → {current.rec.ranked.length} scored & under 30 s → <b className="text-white">{current.rec.ranked.filter((r) => r.feasible).length}</b> above floor
                </Step>
                <Step n={4} on={step >= 4} title="rank by P90 carbon">
                  <div className="space-y-1">
                    {current.rec.ranked.filter((r) => r.feasible).slice(0, 4).map((r, i) => (
                      <div key={r.model} className="flex justify-between gap-4"><span className={i === 0 ? 'text-[#c6f432]' : 'text-zinc-400'}>{i === 0 ? '▸ ' : '  '}{r.model}</span><span className="text-zinc-500">{fmt(r.impactNow)} g</span></div>
                    ))}
                  </div>
                </Step>
                <Step n={5} on={step >= 5} title="dispatch">ok · 200</Step>
              </ol>

              <div className={`transition-all duration-500 ${step >= 5 ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-3'}`}>
                {current.rec.choice && current.rec.baseline && (
                  <div className="rounded-xl border border-[#c6f432]/30 bg-gradient-to-b from-[#c6f432]/[.07] to-transparent p-6">
                    <div className="text-[11px] uppercase tracking-[.2em] text-zinc-500">routed to</div>
                    <div className="mt-2 font-sans text-4xl font-semibold tracking-tight text-white">{current.rec.choice.model}</div>
                    <div className="mt-1 text-xs text-zinc-500">{current.rec.choice.provider} · first token {current.rec.choice.ttft?.toFixed(1)}s · eco-label {current.rec.choice.label}</div>
                    <div className="mt-6 grid grid-cols-2 gap-4">
                      <Big label="carbon avoided" value={`−${pct(Math.max(0, current.rec.savings))}`} accent />
                      <Big label="quality kept" value={pct(current.rec.qualityKept)} />
                    </div>
                    <div className="mt-6 space-y-2 text-xs">
                      <Cmp label={current.rec.baseline.model} v={current.rec.baseline.impactNow} max={current.rec.baseline.impactNow} dim />
                      <Cmp label={current.rec.choice.model} v={current.rec.choice.impactNow} max={current.rec.baseline.impactNow} />
                    </div>
                  </div>
                )}
              </div>
            </section>
          )}
          <div className="h-24" />
        </main>

        {/* ledger */}
        <aside className="border-l border-zinc-900 bg-black/40 p-6">
          <div className="text-[11px] uppercase tracking-[.2em] text-zinc-500">session ledger</div>
          <div className="mt-4 font-sans text-6xl font-semibold tabular-nums tracking-tight text-[#c6f432]">{totals.saved.toFixed(2)}<span className="ml-1 text-xl text-zinc-500">gCO₂e</span></div>
          <div className="mt-1 text-xs text-zinc-500">avoided over {log.length} request{log.length === 1 ? '' : 's'}{totals.base > 0 && ` · −${pct(totals.saved / totals.base)} vs best model`}</div>
          {log.length > 0 && <div className="mt-2 text-[11px] text-zinc-600">≈ {human((totals.saved / log.length) * 1e6, 'carbon')} avoided per 1M requests like these</div>}
          <ul className="mt-8 space-y-1">
            {log.length === 0 && <li className="text-zinc-600">no requests yet<span className="caret">_</span></li>}
            {log.map((e, i) => (
              <li key={e.id} className={`rise rounded-md px-3 py-2 ${i === 0 ? 'bg-zinc-900' : ''}`}>
                <div className="truncate font-sans text-xs text-zinc-300">{e.prompt}</div>
                <div className="mt-1 flex justify-between text-[11px]">
                  <span className="truncate text-zinc-500">{taskLabel(e.d.task)} · {e.d.difficulty} → <span className="text-zinc-300">{e.rec.choice?.model}</span></span>
                  <span className="shrink-0 pl-2 text-[#c6f432]">−{pct(Math.max(0, e.rec.savings))}</span>
                </div>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  )
}

const Tag = ({ children, dim }: { children: React.ReactNode; dim?: boolean }) => (
  <span className={`rounded px-1.5 py-0.5 ${dim ? 'text-zinc-500' : 'bg-zinc-900 text-zinc-300'}`}>{children}</span>
)
function Step({ n, on, title, children }: { n: number; on: boolean; title: string; children: React.ReactNode }) {
  return (
    <li className={`relative transition-all duration-300 ${on ? 'opacity-100' : 'opacity-20'}`}>
      <span className={`absolute -left-[31px] top-0.5 grid size-4 place-items-center rounded-full text-[9px] ${on ? 'bg-[#c6f432] text-black' : 'bg-zinc-800 text-zinc-500'}`}>{n}</span>
      <div className="text-[11px] uppercase tracking-[.15em] text-zinc-600">{title}</div>
      <div className="mt-1">{children}</div>
    </li>
  )
}
const Big = ({ label, value, accent }: { label: string; value: string; accent?: boolean }) => (
  <div>
    <div className="text-[10px] uppercase tracking-[.2em] text-zinc-500">{label}</div>
    <div className={`font-sans text-4xl font-semibold tabular-nums ${accent ? 'text-[#c6f432]' : 'text-white'}`}>{value}</div>
  </div>
)
const Cmp = ({ label, v, max, dim }: { label: string; v: number; max: number; dim?: boolean }) => (
  <div>
    <div className="flex justify-between"><span className={dim ? 'text-zinc-500 line-through' : 'text-white'}>{label}</span><span className="text-zinc-500">{fmt(v)} gCO₂e</span></div>
    <div className="mt-1 h-1.5 rounded-full bg-zinc-900"><div className={`h-full rounded-full ${dim ? 'bg-zinc-600' : 'bg-[#c6f432]'}`} style={{ width: `${(v / max) * 100}%`, transition: 'width .6s' }} /></div>
  </div>
)
