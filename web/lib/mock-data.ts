/**
 * Deterministic demo data for the dashboard. Uses a seeded PRNG and a fixed "today" so that the
 * server and the browser render the same numbers (no hydration mismatch, no prerender time access).
 */
import type {
  ApiKey,
  BreakdownRow,
  ClientId,
  DailyPoint,
  Difficulty,
  Member,
  Organization,
  Me,
  Plan,
  PlanId,
  PlanRequest,
  Report,
  RequestLog,
  RoutingSettings,
  TaskId,
} from "./types";
import { CLIENT_LABELS, TASK_LABELS } from "./labels";

export { CLIENT_LABELS, TASK_LABELS };

export const MOCK_TODAY = "2026-12-06";

function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function pick<T>(rand: () => number, items: readonly T[], weights?: readonly number[]): T {
  if (!weights) return items[Math.floor(rand() * items.length)];
  const total = weights.reduce((a, b) => a + b, 0);
  let r = rand() * total;
  for (let i = 0; i < items.length; i++) {
    r -= weights[i];
    if (r <= 0) return items[i];
  }
  return items[items.length - 1];
}

function round(n: number, digits = 2) {
  const f = 10 ** digits;
  return Math.round(n * f) / f;
}

function dayString(offset: number): string {
  const d = new Date(`${MOCK_TODAY}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - offset);
  return d.toISOString().slice(0, 10);
}

interface ModelProfile {
  id: string;
  wh: number; // energy per answer
  co2: number; // g CO2e per answer
  water: number; // ml per answer
  pricePerMTok: number;
  quality: number; // share of the reference quality kept
}

export const MODELS: ModelProfile[] = [
  { id: "openai/gpt-5-mini", wh: 2.9, co2: 1.1, water: 6.2, pricePerMTok: 1.2, quality: 0.93 },
  { id: "google/gemini-2.5-flash", wh: 1.8, co2: 0.7, water: 4.1, pricePerMTok: 0.9, quality: 0.91 },
  { id: "deepseek/deepseek-v3.2", wh: 3.4, co2: 1.6, water: 7.4, pricePerMTok: 0.6, quality: 0.95 },
  { id: "anthropic/claude-haiku-4.5", wh: 2.4, co2: 0.9, water: 5.3, pricePerMTok: 2.5, quality: 0.92 },
  { id: "openai/gpt-oss-120b", wh: 1.5, co2: 0.6, water: 3.3, pricePerMTok: 0.4, quality: 0.9 },
  { id: "anthropic/claude-sonnet-4.5", wh: 8.6, co2: 3.3, water: 18.5, pricePerMTok: 9, quality: 0.99 },
];

export const REFERENCE = { id: "openai/gpt-5", wh: 21.7, co2: 8.4, water: 46.1, pricePerMTok: 5.6 };

const TASKS: TaskId[] = ["coding", "agentic", "general", "writing", "reasoning", "math", "long_context"];
const TASK_WEIGHTS = [34, 26, 16, 10, 7, 4, 3];
const CLIENTS: ClientId[] = ["claude-cli", "opencode", "cursor", "openai-python", "anthropic-sdk"];
const CLIENT_WEIGHTS = [38, 27, 17, 12, 6];
const KEY_NAMES = ["laptop-mahran", "ci-pipeline", "cursor-team", "staging-bot"];

function modelFor(rand: () => number, task: TaskId, difficulty: Difficulty): ModelProfile {
  if (difficulty === "hard" || task === "long_context") return pick(rand, [MODELS[2], MODELS[5], MODELS[0]], [5, 3, 2]);
  if (task === "coding" || task === "agentic") return pick(rand, [MODELS[0], MODELS[2], MODELS[3]], [5, 3, 2]);
  return pick(rand, [MODELS[1], MODELS[4], MODELS[0]], [4, 4, 2]);
}

const REASONS: Record<Difficulty, string> = {
  easy: "Easy request: quality floor 80% of the best model. Picked the lowest-carbon model above it.",
  medium: "Medium request: quality floor 90% of the best model. Picked the lowest-carbon model above it.",
  hard: "Hard request: quality floor 95% of the best model. Picked the lowest-carbon model above it.",
};

function buildLogs(): RequestLog[] {
  const rand = mulberry32(42);
  const logs: RequestLog[] = [];
  const base = new Date(`${MOCK_TODAY}T18:00:00Z`).getTime();
  let t = base;
  for (let i = 0; i < 240; i++) {
    t -= Math.floor(rand() * 45 * 60 * 1000) + 30 * 1000;
    const task = pick(rand, TASKS, TASK_WEIGHTS);
    const client = pick(rand, CLIENTS, CLIENT_WEIGHTS);
    const difficulty = pick<Difficulty>(rand, ["easy", "medium", "hard"], [40, 42, 18]);
    const model = modelFor(rand, task, difficulty);
    const input = Math.floor(400 + rand() * (task === "agentic" ? 24000 : 6000));
    const output = Math.floor(120 + rand() * 1600);
    const scale = (input + output) / 4000;
    const failed = rand() < 0.03;
    const fellBack = !failed && rand() < 0.06;
    logs.push({
      id: `req_${(1_000_000 + i * 7919).toString(36)}`,
      at: new Date(t).toISOString(),
      keyName: pick(rand, KEY_NAMES, [5, 3, 2, 1]),
      client,
      format: client === "claude-cli" || client === "anthropic-sdk" ? "anthropic" : "openai",
      task,
      difficulty,
      model: model.id,
      reference: REFERENCE.id,
      status: failed ? pick(rand, [429, 502, 504]) : 200,
      latencyMs: Math.floor(350 + rand() * (difficulty === "hard" ? 9000 : 3200)),
      inputTokens: input,
      outputTokens: output,
      costUsd: round(((input + output) / 1_000_000) * model.pricePerMTok, 5),
      used: { co2G: round(model.co2 * scale, 3), energyWh: round(model.wh * scale, 3), waterMl: round(model.water * scale, 2) },
      referenceImpact: {
        co2G: round(REFERENCE.co2 * scale, 3),
        energyWh: round(REFERENCE.wh * scale, 3),
        waterMl: round(REFERENCE.water * scale, 2),
      },
      qualityKept: round(model.quality - rand() * 0.03, 3),
      fallbacks: fellBack ? ["openai/o4-mini (410 Gone)"] : [],
      reason: REASONS[difficulty],
    });
  }
  return logs;
}

function buildDaily(days: number): DailyPoint[] {
  const rand = mulberry32(7);
  const points: DailyPoint[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const date = dayString(i);
    const weekday = new Date(`${date}T00:00:00Z`).getUTCDay();
    const weekend = weekday === 0 || weekday === 6;
    const growth = 1 + (days - i) / days;
    const requests = Math.floor((weekend ? 140 : 420) * growth * (0.8 + rand() * 0.4));
    points.push({
      date,
      requests,
      co2SavedG: round(requests * (4.6 + rand() * 0.8), 1),
      energySavedWh: round(requests * (11.8 + rand() * 2), 1),
      waterSavedMl: round(requests * (24 + rand() * 5), 0),
      costUsd: round(requests * (0.0021 + rand() * 0.0006), 2),
    });
  }
  return points;
}

export const mockLogs: RequestLog[] = buildLogs();
export const mockDaily90: DailyPoint[] = buildDaily(90);

export function breakdown(logs: RequestLog[], keyOf: (l: RequestLog) => string, label: (k: string) => string, scale: number): BreakdownRow[] {
  const rows = new Map<string, BreakdownRow>();
  for (const log of logs) {
    const key = keyOf(log);
    const row = rows.get(key) ?? { key, label: label(key), requests: 0, co2SavedG: 0, costUsd: 0 };
    row.requests += 1;
    row.co2SavedG += log.referenceImpact.co2G - log.used.co2G;
    row.costUsd += log.costUsd;
    rows.set(key, row);
  }
  return [...rows.values()]
    .map((r) => ({
      ...r,
      requests: Math.round(r.requests * scale),
      co2SavedG: round(r.co2SavedG * scale, 1),
      costUsd: round(r.costUsd * scale, 2),
    }))
    .sort((a, b) => b.requests - a.requests);
}

export const mockMe: Me = { id: "usr_1", email: "mahran@example.com", name: "Mahran", isSuperadmin: true };

export const mockOrg: Organization = {
  id: "org_1",
  name: "Sfax Labs",
  slug: "sfax-labs",
  plan: "pro",
  planStatus: "active",
  planExpiresAt: "2027-01-05",
};

export const PLANS: Record<PlanId, Plan> = {
  free: { id: "free", name: "Local", priceLabel: "Free", requestsPerMonth: null, seats: 1, retentionDays: 0 },
  trial: { id: "trial", name: "Trial", priceLabel: "Free", requestsPerMonth: 200, seats: 1, retentionDays: 7 },
  pro: { id: "pro", name: "Pro", priceLabel: "$19 / month", requestsPerMonth: 50_000, seats: 3, retentionDays: 30 },
  team: { id: "team", name: "Team", priceLabel: "$79 / month", requestsPerMonth: 250_000, seats: 15, retentionDays: 90 },
  enterprise: { id: "enterprise", name: "Enterprise", priceLabel: "Custom", requestsPerMonth: null, seats: null, retentionDays: 365 },
};

export const mockKeys: ApiKey[] = [
  { id: "key_1", name: "laptop-mahran", prefix: "rs_live_8f2a", createdAt: "2026-11-02T09:14:00Z", lastUsedAt: "2026-12-06T17:52:00Z", revokedAt: null },
  { id: "key_2", name: "ci-pipeline", prefix: "rs_live_c41d", createdAt: "2026-11-10T13:40:00Z", lastUsedAt: "2026-12-06T16:03:00Z", revokedAt: null },
  { id: "key_3", name: "cursor-team", prefix: "rs_live_77be", createdAt: "2026-11-18T08:05:00Z", lastUsedAt: "2026-12-05T21:11:00Z", revokedAt: null },
  { id: "key_4", name: "staging-bot", prefix: "rs_live_0e93", createdAt: "2026-10-28T15:22:00Z", lastUsedAt: "2026-11-30T10:00:00Z", revokedAt: null },
  { id: "key_5", name: "old-demo", prefix: "rs_live_a5c0", createdAt: "2026-10-01T10:00:00Z", lastUsedAt: "2026-10-20T10:00:00Z", revokedAt: "2026-10-21T08:00:00Z" },
];

export const mockSettings: RoutingSettings = {
  qualityFloor: 0.9,
  objective: "carbon",
  metric: "carbon",
  monthlyBudgetUsd: 50,
  providers: { openai: true, anthropic: true, google: true, deepseek: true, meta: true, mistral: false, xai: false, alibaba: false },
  shortAnswers: false,
};

export const mockMembers: Member[] = [
  { id: "m_1", name: "Mahran", email: "mahran@example.com", role: "owner", joinedAt: "2026-10-01T10:00:00Z", pending: false },
  { id: "m_2", name: "Hosni", email: "hosni@example.com", role: "admin", joinedAt: "2026-10-02T11:00:00Z", pending: false },
  { id: "m_3", name: "Amira", email: "amira@example.com", role: "member", joinedAt: "2026-11-15T09:30:00Z", pending: false },
  { id: "m_4", name: "", email: "youssef@example.com", role: "member", joinedAt: null, pending: true },
];

export const mockReports: Report[] = [
  { id: "rep_3", period: "November 2026", createdAt: "2026-12-01T06:00:00Z", requests: 11_842, co2SavedKg: 61.2, format: "pdf" },
  { id: "rep_2", period: "October 2026", createdAt: "2026-11-01T06:00:00Z", requests: 7_310, co2SavedKg: 37.9, format: "pdf" },
  { id: "rep_1", period: "September 2026", createdAt: "2026-10-01T06:00:00Z", requests: 2_904, co2SavedKg: 14.6, format: "csv" },
];

export const mockPlanRequests: PlanRequest[] = [
  { id: "pr_4", orgName: "Kerkennah AI", orgSlug: "kerkennah-ai", contact: "+216 20 000 001", plan: "team", requestedAt: "2026-12-06T10:12:00Z", status: "pending", expiresAt: null },
  { id: "pr_3", orgName: "Medina Dev", orgSlug: "medina-dev", contact: "+216 20 000 002", plan: "pro", requestedAt: "2026-12-05T16:40:00Z", status: "pending", expiresAt: null },
  { id: "pr_2", orgName: "Sfax Labs", orgSlug: "sfax-labs", contact: "+216 20 000 003", plan: "pro", requestedAt: "2026-12-05T08:00:00Z", status: "approved", expiresAt: "2027-01-05" },
  { id: "pr_1", orgName: "Olive Data", orgSlug: "olive-data", contact: "+216 20 000 004", plan: "enterprise", requestedAt: "2026-11-29T14:20:00Z", status: "rejected", expiresAt: null },
];
