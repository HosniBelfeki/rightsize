// PROTOTYPE: floating variant switcher. Dev builds only.
import { useEffect } from 'react'
import { useNavigate } from '@tanstack/react-router'

export function PrototypeSwitcher({ variants, current }: { variants: Array<{ key: string; name: string }>; current: string }) {
  const navigate = useNavigate()
  const i = Math.max(0, variants.findIndex((v) => v.key === current))
  const go = (d: number) => {
    const next = variants[(i + d + variants.length) % variants.length].key
    navigate({ to: '.', search: ((prev: Record<string, unknown>) => ({ ...prev, variant: next })) as never, replace: true })
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (t && (t.closest('input, textarea, select, [contenteditable=""], [contenteditable="true"]'))) return
      if (e.key === 'ArrowLeft') go(-1)
      if (e.key === 'ArrowRight') go(1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  if (!import.meta.env.DEV) return null
  const v = variants[i]
  return (
    <div className="fixed bottom-5 left-1/2 z-[100] -translate-x-1/2 select-none">
      <div className="flex items-center gap-1 rounded-full border-2 border-fuchsia-400 bg-black px-1.5 py-1.5 font-mono text-xs text-white shadow-[0_10px_40px_-5px_rgba(217,70,239,.6)]">
        <button onClick={() => go(-1)} className="grid size-7 place-items-center rounded-full hover:bg-white/15" aria-label="Previous variant">←</button>
        <span className="px-2 whitespace-nowrap">
          <span className="text-fuchsia-300">PROTOTYPE</span> · <b>{v.key}</b> ({v.name}) · {i + 1}/{variants.length}
        </span>
        <button onClick={() => go(1)} className="grid size-7 place-items-center rounded-full hover:bg-white/15" aria-label="Next variant">→</button>
      </div>
    </div>
  )
}
