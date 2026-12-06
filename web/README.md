# RightSize web

Landing site and client dashboard for RightSize (Next.js 16 App Router, TypeScript, Tailwind 4, shadcn/ui, Recharts).

## Run it

```bash
cd web
npm install
cp .env.example .env.local   # optional, defaults work locally
npm run dev
```

- Landing: http://localhost:3000
- Dashboard: http://app.localhost:3000 (no DNS needed, browsers resolve `*.localhost` to 127.0.0.1)

Checks (also run in CI): `npm run lint`, `npm run typecheck`, `npm run build`.

## How it is organized

- `proxy.ts` (Next 16's name for middleware): a host starting with `app.` is rewritten into the `(app)` route group,
  which lives under the internal `/app` segment (`app.host/logs` -> `app/(app)/app/(dashboard)/logs`). On the plain
  host, `/app/...` redirects to the app host.
- `app/(marketing)/`: landing, `/download`, `/faq`, `/privacy`, `/terms`.
- `app/(app)/app/(auth)/`: sign in / sign up (UI only, Supabase Auth goes in `components/dashboard/auth-form.tsx`).
- `app/(app)/app/onboarding/`: 5-step setup wizard.
- `app/(app)/app/(dashboard)/`: overview, logs, keys, integrations, policy, team, subscription, reports, admin.
- `lib/api.ts`: the only module that talks to the platform API. Each function maps to one `/api/...` endpoint and
  answers from `lib/mock-data.ts` while `NEXT_PUBLIC_USE_MOCKS` is not `false`. Types are in `lib/types.ts`.
- `lib/snippets.ts`: agent configs (Claude Code, OpenCode from `docs/opencode.example.jsonc`, Cursor, SDKs).
- Plans are requested over WhatsApp (`whatsappLink` in `lib/config.ts`); an admin approves them on `/admin`.

Prices shown on the plans ($19 Pro, $79 Team) are placeholders to confirm.
