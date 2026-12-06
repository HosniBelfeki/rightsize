/**
 * The only place the web app talks to the platform API. Each function maps to one `/api/...` endpoint.
 * While USE_MOCKS is on (the default until rightsize/platform ships), it answers from typed demo data.
 */
import { API_URL, USE_MOCKS } from "./config";
import {
  CLIENT_LABELS,
  MOCK_TODAY,
  PLANS,
  TASK_LABELS,
  breakdown,
  mockDaily90,
  mockKeys,
  mockLogs,
  mockMe,
  mockMembers,
  mockOrg,
  mockPlanRequests,
  mockReports,
  mockSettings,
} from "./mock-data";
import type {
  ApiKey,
  CreatedKey,
  LogFilters,
  Me,
  Member,
  Organization,
  Overview,
  PlanId,
  PlanRequest,
  ProviderCredential,
  Report,
  RequestLog,
  Role,
  RoutingSettings,
  Subscription,
  TestResult,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Supabase access token, set by the auth layer once it exists. */
let accessToken: string | null = null;
export function setAccessToken(token: string | null) {
  accessToken = token;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const res = await fetch(`${API_URL.replace(/\/$/, "")}/api${path}`, { ...init, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body?.detail ?? res.statusText);
  }
  return (await res.json()) as T;
}

function query(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "" && v !== "all") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

const delay = (ms = 120) => new Promise((r) => setTimeout(r, ms));
const clone = <T,>(v: T): T => structuredClone(v);

// In-memory state for the mock backend (lives for the browser session).
const db = {
  org: clone(mockOrg),
  keys: clone(mockKeys),
  settings: clone(mockSettings),
  members: clone(mockMembers),
  planRequests: clone(mockPlanRequests),
  credential: { provider: "vercel-ai-gateway", last4: "x9Qa", verifiedAt: "2026-11-02T09:10:00Z" } as ProviderCredential | null,
};

function randomToken(length: number): string {
  const alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
}

// ---- Account and organization ----

export async function getMe(): Promise<Me> {
  if (!USE_MOCKS) return request("/me");
  await delay();
  return clone(mockMe);
}

export async function getOrg(): Promise<Organization> {
  if (!USE_MOCKS) return request("/orgs/current");
  await delay();
  return clone(db.org);
}

export async function createOrg(name: string): Promise<Organization> {
  if (!USE_MOCKS) return request("/orgs", { method: "POST", body: JSON.stringify({ name }) });
  await delay(300);
  const slug = name.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  db.org = { ...db.org, name, slug, plan: "trial", planStatus: "active", planExpiresAt: null };
  return clone(db.org);
}

// ---- Usage ----

export async function getOverview(rangeDays: 7 | 30 | 90 = 30): Promise<Overview> {
  if (!USE_MOCKS) return request(`/usage/summary${query({ days: rangeDays })}`);
  await delay();
  const daily = mockDaily90.slice(-rangeDays);
  const requests = daily.reduce((a, d) => a + d.requests, 0);
  const co2 = daily.reduce((a, d) => a + d.co2SavedG, 0);
  const energy = daily.reduce((a, d) => a + d.energySavedWh, 0);
  const water = daily.reduce((a, d) => a + d.waterSavedMl, 0);
  const cost = daily.reduce((a, d) => a + d.costUsd, 0);
  const scale = requests / mockLogs.length;
  // Backtest ratio: about 59% avoided, so used = saved * 41 / 59.
  const usedRatio = 41 / 59;
  return {
    rangeDays,
    summary: {
      requests,
      saved: { co2G: co2, energyWh: energy, waterMl: water },
      used: { co2G: co2 * usedRatio, energyWh: energy * usedRatio, waterMl: water * usedRatio },
      costUsd: cost,
      referenceCostUsd: cost * 2.7,
      avgQualityKept: 0.947,
      fallbacks: Math.round(requests * 0.012),
    },
    daily,
    byModel: breakdown(mockLogs, (l) => l.model, (k) => k, scale),
    byTask: breakdown(mockLogs, (l) => l.task, (k) => TASK_LABELS[k as keyof typeof TASK_LABELS] ?? k, scale),
    byClient: breakdown(mockLogs, (l) => l.client, (k) => CLIENT_LABELS[k as keyof typeof CLIENT_LABELS] ?? k, scale),
  };
}

export async function getLogs(filters: LogFilters = {}, page = 1, pageSize = 25): Promise<{ items: RequestLog[]; total: number }> {
  if (!USE_MOCKS) return request(`/logs${query({ ...filters, page, page_size: pageSize })}`);
  await delay();
  const q = filters.q?.toLowerCase().trim();
  const items = mockLogs.filter((l) => {
    if (filters.task && filters.task !== "all" && l.task !== filters.task) return false;
    if (filters.client && filters.client !== "all" && l.client !== filters.client) return false;
    if (filters.model && filters.model !== "all" && l.model !== filters.model) return false;
    if (filters.status === "ok" && l.status !== 200) return false;
    if (filters.status === "error" && l.status === 200) return false;
    if (q && !`${l.id} ${l.model} ${l.keyName}`.toLowerCase().includes(q)) return false;
    return true;
  });
  return { items: clone(items.slice((page - 1) * pageSize, page * pageSize)), total: items.length };
}

// ---- API keys ----

export async function listKeys(): Promise<ApiKey[]> {
  if (!USE_MOCKS) return request("/keys");
  await delay();
  return clone(db.keys);
}

export async function createKey(name: string): Promise<CreatedKey> {
  if (!USE_MOCKS) return request("/keys", { method: "POST", body: JSON.stringify({ name }) });
  await delay(250);
  const secret = `rs_live_${randomToken(32)}`;
  const key: ApiKey = {
    id: `key_${randomToken(6)}`,
    name,
    prefix: secret.slice(0, 12),
    createdAt: new Date().toISOString(),
    lastUsedAt: null,
    revokedAt: null,
  };
  db.keys = [key, ...db.keys];
  return { key: clone(key), secret };
}

export async function revokeKey(id: string): Promise<void> {
  if (!USE_MOCKS) return request(`/keys/${id}`, { method: "DELETE" });
  await delay();
  db.keys = db.keys.map((k) => (k.id === id ? { ...k, revokedAt: new Date().toISOString() } : k));
}

// ---- Provider key (BYOK) ----

export async function getProviderCredential(): Promise<ProviderCredential | null> {
  if (!USE_MOCKS) return request("/provider-credentials");
  await delay();
  return clone(db.credential);
}

/** Saves the Vercel AI Gateway key; the API tests it before storing it encrypted. */
export async function saveProviderCredential(apiKey: string): Promise<ProviderCredential> {
  if (!USE_MOCKS) return request("/provider-credentials", { method: "PUT", body: JSON.stringify({ api_key: apiKey }) });
  await delay(600);
  if (apiKey.trim().length < 12) throw new ApiError(400, "This does not look like a Vercel AI Gateway key.");
  db.credential = { provider: "vercel-ai-gateway", last4: apiKey.trim().slice(-4), verifiedAt: new Date().toISOString() };
  return clone(db.credential);
}

export async function sendTestRequest(): Promise<TestResult> {
  if (!USE_MOCKS) return request("/test-request", { method: "POST" });
  await delay(900);
  return {
    ok: true,
    model: "openai/gpt-5-mini",
    task: "coding",
    latencyMs: 812,
    co2SavedG: 2.4,
    reply: "def reverse(s: str) -> str:\n    return s[::-1]",
  };
}

// ---- Routing policy ----

export async function getSettings(): Promise<RoutingSettings> {
  if (!USE_MOCKS) return request("/settings");
  await delay();
  return clone(db.settings);
}

export async function updateSettings(settings: RoutingSettings): Promise<RoutingSettings> {
  if (!USE_MOCKS) return request("/settings", { method: "PUT", body: JSON.stringify(settings) });
  await delay(300);
  db.settings = clone(settings);
  return clone(db.settings);
}

// ---- Team ----

export async function listMembers(): Promise<Member[]> {
  if (!USE_MOCKS) return request("/members");
  await delay();
  return clone(db.members);
}

export async function inviteMember(email: string, role: Role): Promise<Member> {
  if (!USE_MOCKS) return request("/invitations", { method: "POST", body: JSON.stringify({ email, role }) });
  await delay(300);
  const member: Member = { id: `m_${randomToken(5)}`, name: "", email, role, joinedAt: null, pending: true };
  db.members = [...db.members, member];
  return clone(member);
}

export async function updateMemberRole(id: string, role: Role): Promise<void> {
  if (!USE_MOCKS) return request(`/members/${id}`, { method: "PATCH", body: JSON.stringify({ role }) });
  await delay();
  db.members = db.members.map((m) => (m.id === id ? { ...m, role } : m));
}

export async function removeMember(id: string): Promise<void> {
  if (!USE_MOCKS) return request(`/members/${id}`, { method: "DELETE" });
  await delay();
  db.members = db.members.filter((m) => m.id !== id);
}

// ---- Subscription ----

export async function getSubscription(): Promise<Subscription> {
  if (!USE_MOCKS) return request("/subscription");
  await delay();
  const daily = mockDaily90.filter((d) => d.date >= "2026-12-01");
  return {
    plan: PLANS[db.org.plan],
    status: db.org.planStatus,
    expiresAt: db.org.planExpiresAt,
    periodStart: "2026-12-01",
    periodEnd: "2026-12-31",
    requestsUsed: daily.reduce((a, d) => a + d.requests, 0),
    seatsUsed: db.members.filter((m) => !m.pending).length,
  };
}

/** Records the request before the user is sent to WhatsApp, so the admin sees it in the queue. */
export async function requestPlan(plan: PlanId, contact = ""): Promise<PlanRequest> {
  if (!USE_MOCKS) return request("/plan-requests", { method: "POST", body: JSON.stringify({ plan, contact }) });
  await delay(150);
  const req: PlanRequest = {
    id: `pr_${randomToken(5)}`,
    orgName: db.org.name,
    orgSlug: db.org.slug,
    contact: contact || "WhatsApp",
    plan,
    requestedAt: new Date().toISOString(),
    status: "pending",
    expiresAt: null,
  };
  db.planRequests = [req, ...db.planRequests];
  return clone(req);
}

// ---- Reports ----

export async function listReports(): Promise<Report[]> {
  if (!USE_MOCKS) return request("/reports");
  await delay();
  return clone(mockReports);
}

/** URL of a CSV or PDF footprint report for a month (YYYY-MM). */
export function reportUrl(month: string, format: "csv" | "pdf"): string {
  return `${API_URL.replace(/\/$/, "")}/api/reports/${month}.${format}`;
}

/** In mock mode the CSV is built in the browser from the demo logs. */
export function mockReportCsv(): string {
  const header = "date,model,task,client,status,latency_ms,cost_usd,co2_g,co2_reference_g";
  const rows = mockLogs.map((l) =>
    [l.at, l.model, l.task, l.client, l.status, l.latencyMs, l.costUsd, l.used.co2G, l.referenceImpact.co2G].join(","),
  );
  return [header, ...rows].join("\n");
}

// ---- Admin (superadmin only) ----

export async function listPlanRequests(): Promise<PlanRequest[]> {
  if (!USE_MOCKS) return request("/admin/plan-requests");
  await delay();
  return clone(db.planRequests);
}

export async function decidePlanRequest(id: string, approve: boolean, expiresAt?: string): Promise<PlanRequest> {
  if (!USE_MOCKS)
    return request(`/admin/plan-requests/${id}`, {
      method: "POST",
      body: JSON.stringify({ approve, expires_at: expiresAt }),
    });
  await delay(250);
  db.planRequests = db.planRequests.map((r) =>
    r.id === id ? { ...r, status: approve ? "approved" : "rejected", expiresAt: approve ? (expiresAt ?? null) : null } : r,
  );
  const updated = db.planRequests.find((r) => r.id === id);
  if (!updated) throw new ApiError(404, "Plan request not found");
  return clone(updated);
}

export { MOCK_TODAY };
