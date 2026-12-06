/** Shapes shared with the platform API (`/api/...`). Keep them in step with rightsize/platform. */

export type PlanId = "free" | "trial" | "pro" | "team" | "enterprise";
export type Role = "owner" | "admin" | "member";
export type TaskId = "general" | "coding" | "agentic" | "reasoning" | "math" | "writing" | "long_context";
export type Difficulty = "easy" | "medium" | "hard";
export type ClientId = "claude-cli" | "opencode" | "cursor" | "openai-python" | "anthropic-sdk" | "other";
export type ApiFormat = "openai" | "anthropic";
export type Objective = "carbon" | "cost" | "balanced";

export interface Impact {
  co2G: number;
  energyWh: number;
  waterMl: number;
}

export interface Me {
  id: string;
  email: string;
  name: string;
  isSuperadmin: boolean;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  plan: PlanId;
  planStatus: "active" | "pending" | "expired";
  planExpiresAt: string | null;
}

export interface UsageSummary {
  requests: number;
  saved: Impact;
  used: Impact;
  costUsd: number;
  referenceCostUsd: number;
  avgQualityKept: number;
  fallbacks: number;
}

export interface DailyPoint {
  date: string;
  requests: number;
  co2SavedG: number;
  energySavedWh: number;
  waterSavedMl: number;
  costUsd: number;
}

export interface BreakdownRow {
  key: string;
  label: string;
  requests: number;
  co2SavedG: number;
  costUsd: number;
}

export interface Overview {
  rangeDays: number;
  summary: UsageSummary;
  daily: DailyPoint[];
  byModel: BreakdownRow[];
  byTask: BreakdownRow[];
  byClient: BreakdownRow[];
}

export interface RequestLog {
  id: string;
  at: string;
  keyName: string;
  client: ClientId;
  format: ApiFormat;
  task: TaskId;
  difficulty: Difficulty;
  model: string;
  reference: string;
  status: number;
  latencyMs: number;
  inputTokens: number;
  outputTokens: number;
  costUsd: number;
  used: Impact;
  referenceImpact: Impact;
  qualityKept: number;
  fallbacks: string[];
  reason: string;
}

export interface LogFilters {
  q?: string;
  task?: TaskId | "all";
  client?: ClientId | "all";
  status?: "all" | "ok" | "error";
  model?: string | "all";
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  createdAt: string;
  lastUsedAt: string | null;
  revokedAt: string | null;
}

export interface CreatedKey {
  key: ApiKey;
  /** The full secret, shown once. */
  secret: string;
}

export interface ProviderCredential {
  provider: "vercel-ai-gateway";
  last4: string;
  verifiedAt: string;
}

export interface RoutingSettings {
  qualityFloor: number;
  objective: Objective;
  metric: "carbon" | "energy" | "water";
  monthlyBudgetUsd: number | null;
  providers: Record<string, boolean>;
  shortAnswers: boolean;
}

export interface Member {
  id: string;
  name: string;
  email: string;
  role: Role;
  joinedAt: string | null;
  pending: boolean;
}

export interface Plan {
  id: PlanId;
  name: string;
  priceLabel: string;
  requestsPerMonth: number | null;
  seats: number | null;
  retentionDays: number;
}

export interface Subscription {
  plan: Plan;
  status: Organization["planStatus"];
  expiresAt: string | null;
  periodStart: string;
  periodEnd: string;
  requestsUsed: number;
  seatsUsed: number;
}

export interface Report {
  id: string;
  period: string;
  createdAt: string;
  requests: number;
  co2SavedKg: number;
  format: "pdf" | "csv";
}

export interface PlanRequest {
  id: string;
  orgName: string;
  orgSlug: string;
  contact: string;
  plan: PlanId;
  requestedAt: string;
  status: "pending" | "approved" | "rejected";
  expiresAt: string | null;
}

export interface TestResult {
  ok: boolean;
  model: string;
  task: TaskId;
  latencyMs: number;
  co2SavedG: number;
  reply: string;
}
