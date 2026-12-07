// PROTOTYPE: client-side port of rightsize/optimizer.recommend and rightsize/router.route, over a static snapshot
// exported by web/scripts/export_prototype_data.py. Good enough to drive the UI variants; not the source of truth.
import raw from '../data/snapshot.json'

export type Metric = 'carbon' | 'energy' | 'water'
export type Mode = 'expected' | 'robust' | 'cautious'
export type TaskKey = 'general' | 'coding' | 'agentic' | 'reasoning' | 'math' | 'writing' | 'long_context' | 'factual'
export type Label = 'A' | 'B' | 'C' | 'D' | 'E' | 'below floor'

export interface ModelRow {
  model: string
  provider: string
  size: string | null
  ttft: number | null
  tps: number | null
  cv: number | null
  impact: Record<Metric, Record<Mode, number | null>>
  quality: Record<TaskKey, number | null>
  imputed: Record<TaskKey, boolean>
}

export interface Task {
  key: TaskKey
  label: string
  description: string
  benchmarks: string[]
}

interface Snapshot {
  snapshot_date: string
  length: string
  tasks: Task[]
  metrics: Record<Metric, { unit: string; label: string }>
  modes: Record<Mode, string>
  difficulty_floor: Record<'easy' | 'medium' | 'hard', number>
  models: ModelRow[]
  eco_labels: Record<TaskKey, Record<string, { label: Label; score: number | null }>>
  backtest: {
    summary: Array<Record<string, string | number>>
    weekly: Record<string, Array<{ date: string; savings: number | null }>>
  }
  router_samples: Array<{
    prompt: string
    lang: string
    task: TaskKey
    confidence: number
    length: string
    difficulty: 'easy' | 'medium' | 'hard'
    matches: string[]
  }>
  router: {
    keywords: Record<string, Record<string, number>>
    patterns: Array<[string, string, number, string]>
    hard_hints: Record<string, number>
    easy_hints: Record<string, number>
    hard_tasks: string[]
    long_hints: string[]
    short_hints: string[]
    min_score: number
  }
}

export const data = raw as unknown as Snapshot
export const TASKS = data.tasks
export const taskLabel = (k: TaskKey) => TASKS.find((t) => t.key === k)?.label ?? k

export interface Settings {
  task: TaskKey
  floor: number // 0..1
  maxTtft: number | null // seconds, null = no cap
  metric: Metric
  mode: Mode
}

export const DEFAULT_SETTINGS: Settings = { task: 'coding', floor: 0.9, maxTtft: 30, metric: 'carbon', mode: 'robust' }

export interface Ranked extends ModelRow {
  q: number
  impactNow: number
  impactP50: number
  qVsBest: number
  feasible: boolean
  savings: number
  label: Label
  ecoScore: number | null
}

export interface Recommendation {
  choice: Ranked | null
  baseline: Ranked | null
  ranked: Ranked[]
  excluded: ModelRow[] // too slow or unscored
  savings: number
  qualityKept: number
}

export function recommend(s: Settings): Recommendation {
  const labels = data.eco_labels[s.task] ?? {}
  const pool = data.models.filter(
    (m) =>
      m.quality[s.task] != null &&
      m.impact[s.metric][s.mode] != null &&
      (s.maxTtft == null || (m.ttft ?? Infinity) <= s.maxTtft),
  )
  const excluded = data.models.filter((m) => !pool.includes(m))
  if (!pool.length) return { choice: null, baseline: null, ranked: [], excluded, savings: 0, qualityKept: NaN }
  const base = [...pool].sort((a, b) => b.quality[s.task]! - a.quality[s.task]! || (a.ttft ?? 0) - (b.ttft ?? 0))[0]
  const bq = base.quality[s.task]!
  const bi = base.impact[s.metric][s.mode]!
  const ranked: Ranked[] = pool
    .map((m) => {
      const q = m.quality[s.task]!
      const impactNow = m.impact[s.metric][s.mode]!
      const qVsBest = bq > 0 ? q / bq : 0
      return {
        ...m,
        q,
        impactNow,
        impactP50: m.impact[s.metric].expected ?? impactNow,
        qVsBest,
        feasible: qVsBest >= s.floor - 1e-9,
        savings: 1 - impactNow / bi,
        label: labels[m.model]?.label ?? 'below floor',
        ecoScore: labels[m.model]?.score ?? null,
      }
    })
    .sort((a, b) => Number(b.feasible) - Number(a.feasible) || a.impactNow - b.impactNow)
  const baseline = ranked.find((r) => r.model === base.model)!
  const choice = ranked.find((r) => r.feasible) ?? baseline
  return {
    choice,
    baseline,
    ranked,
    excluded,
    savings: 1 - choice.impactNow / baseline.impactNow,
    qualityKept: choice.q / baseline.q,
  }
}

/** Models on the quality/impact Pareto frontier (no other model is both greener and better). */
export function paretoFront(rows: Ranked[]): Ranked[] {
  const sorted = [...rows].sort((a, b) => a.impactNow - b.impactNow || b.q - a.q)
  const front: Ranked[] = []
  let best = -Infinity
  for (const r of sorted) {
    if (r.q > best) {
      front.push(r)
      best = r.q
    }
  }
  return front
}

// ---------- router (port of rightsize/router.py) ----------
const W = '[\\p{L}\\p{N}_-]'
const compile = (word: string) =>
  word.endsWith('*')
    ? new RegExp(`(?<!${W})${esc(word.slice(0, -1))}[\\p{L}\\p{N}_]*`, 'iu')
    : new RegExp(`(?<!${W})${esc(word)}(?!${W})`, 'iu')
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

const KW = Object.fromEntries(
  Object.entries(data.router.keywords).map(([t, words]) => [
    t,
    Object.entries(words).map(([w, weight]) => ({ w, weight, re: compile(w) })),
  ]),
)
const PATTERNS = data.router.patterns.map(([task, rx, weight, label]) => {
  let re: RegExp
  try {
    re = new RegExp(rx, 'im')
  } catch {
    re = /$^/
  }
  return { task, re, weight, label }
})

export interface RouteDecision {
  task: TaskKey
  confidence: number
  length: string
  difficulty: 'easy' | 'medium' | 'hard'
  matches: string[]
  signals: string[]
}

function hits(text: string, words: Record<string, number>) {
  const found = Object.keys(words).filter((w) => compile(w).test(text))
  return { score: found.reduce((a, w) => a + words[w], 0), found }
}

export function route(prompt: string): RouteDecision {
  const text = prompt ?? ''
  const scores: Record<string, number> = {}
  const matches: string[] = []
  for (const [task, entries] of Object.entries(KW))
    for (const { w, weight, re } of entries)
      if (re.test(text)) {
        scores[task] = (scores[task] ?? 0) + weight
        matches.push(w.replace(/\*$/, ''))
      }
  for (const { task, re, weight, label } of PATTERNS)
    if (re.test(text)) {
      scores[task] = (scores[task] ?? 0) + weight
      matches.push(label)
    }
  const lowered = text.toLowerCase()
  const nWords = lowered.split(/\s+/).filter(Boolean).length
  let length = nWords < 25 ? 'Short' : nWords < 200 ? 'Medium' : 'Long'
  if (data.router.short_hints.some((h) => lowered.includes(h))) length = 'Short'
  else if (data.router.long_hints.some((h) => lowered.includes(h))) length = lowered.includes('extra') ? 'Extra Long' : 'Long'

  let task: TaskKey = 'general'
  let confidence = 0
  const entries = Object.entries(scores)
  if (entries.length) {
    const total = entries.reduce((a, [, v]) => a + v, 0)
    const [bt, b] = entries.sort((a, b) => b[1] - a[1])[0]
    confidence = Math.round((b / total) * 100) / 100
    if (b >= data.router.min_score) task = bt as TaskKey
  }
  const hard = hits(lowered, data.router.hard_hints)
  const easy = hits(lowered, data.router.easy_hints)
  if (nWords > 250) {
    hard.score += 2
    hard.found.push(`${nWords} words`)
  } else if (nWords <= 12 && hard.score === 0) {
    easy.score += 1
    easy.found.push(`${nWords} words`)
  }
  let difficulty: RouteDecision['difficulty'] = 'medium'
  let signals = [...hard.found, ...easy.found]
  if (hard.score >= 2 && hard.score > easy.score) {
    difficulty = 'hard'
    signals = hard.found
  } else if (easy.score >= 1.5 && easy.score > hard.score && !data.router.hard_tasks.includes(task)) {
    difficulty = 'easy'
    signals = easy.found
  }
  return { task, confidence, length, difficulty, matches, signals }
}

// ---------- formatting ----------
export const pct = (x: number, d = 0) => `${(x * 100).toFixed(d)}%`
export const fmt = (x: number) => (x >= 100 ? x.toFixed(0) : x >= 10 ? x.toFixed(1) : x >= 1 ? x.toFixed(2) : x.toFixed(3))
export const unit = (m: Metric) => data.metrics[m].unit

/** Scale a total (per-query unit × volume) to something readable. */
export function human(value: number, m: Metric): string {
  const steps: Record<Metric, Array<[number, string]>> = {
    carbon: [[1e6, 'tCO₂e'], [1e3, 'kgCO₂e']],
    energy: [[1e6, 'MWh'], [1e3, 'kWh']],
    water: [[1e6, 'm³'], [1e3, 'L']],
  }
  for (const [f, l] of steps[m]) if (Math.abs(value) >= f) return `${(value / f).toFixed(value / f >= 100 ? 0 : 1)} ${l}`
  return `${value.toFixed(1)} ${unit(m)}`
}

export const LABEL_COLORS: Record<Label, { bg: string; fg: string }> = {
  A: { bg: '#1a9850', fg: '#fff' },
  B: { bg: '#91cf60', fg: '#14231b' },
  C: { bg: '#fee08b', fg: '#14231b' },
  D: { bg: '#fc8d59', fg: '#14231b' },
  E: { bg: '#d73027', fg: '#fff' },
  'below floor': { bg: '#cfd8d3', fg: '#14231b' },
}
