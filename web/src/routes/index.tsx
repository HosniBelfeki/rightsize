// PROTOTYPE: three structurally different takes on the RightSize home screen, switchable via `?variant=` on `/`.
//   A: Mission control (dense dark dashboard, scatter as hero)
//   B: Field guide (editorial, mad-libs sentence, appliance eco-label)
//   C: Gateway console (prompt-first, routing trace, running ledger)
// Data: static engine snapshot (web/src/data/snapshot.json). Pick a winner, then rebuild it properly.
import { createFileRoute } from '@tanstack/react-router'
import { z } from 'zod'
import { PrototypeSwitcher } from '../prototype/PrototypeSwitcher'
import { VariantA, name as nameA } from '../prototype/VariantA'
import { VariantB, name as nameB } from '../prototype/VariantB'
import { VariantC, name as nameC } from '../prototype/VariantC'

const VARIANTS = [
  { key: 'A', name: nameA, C: VariantA },
  { key: 'B', name: nameB, C: VariantB },
  { key: 'C', name: nameC, C: VariantC },
]

export const Route = createFileRoute('/')({
  validateSearch: z.object({ variant: z.enum(['A', 'B', 'C']).catch('A').default('A') }),
  component: Home,
})

function Home() {
  const { variant } = Route.useSearch()
  const V = VARIANTS.find((v) => v.key === variant) ?? VARIANTS[0]
  return (
    <>
      <V.C key={V.key} />
      <PrototypeSwitcher variants={VARIANTS} current={V.key} />
    </>
  )
}
