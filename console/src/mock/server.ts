// Dev-only in-memory implementation of the Console API contract. Enabled with VITE_MOCK=1 in `vite dev`.
import type { Transport } from "../lib/api";
import type {
  AccessToken,
  Decision,
  Grade,
  Me,
  Metric,
  Overview,
  Project,
  ProjectPatch,
  Unit,
  Upstream,
} from "../lib/types";

type Res = { status: number; data: unknown };
const ok = (data: unknown, status = 200): Res => ({ status, data });
const fail = (status: number, message: string, code: string): Res => ({ status, data: { error: { message, code } } });

const TASKS = ["general", "coding", "agentic", "reasoning", "math", "writing", "long_context", "factual"];
const DIFFS = ["easy", "medium", "hard"];
const LENGTHS = ["short", "medium", "long"];
const SMALL: [string, Grade][] = [
  ["openai/gpt-5-nano", "A"],
  ["google/gemini-2.5-flash-lite", "A"],
  ["openai/gpt-4.1-mini", "B"],
  ["google/gemini-2.5-flash", "B"],
  ["meta/llama-4-scout", "A"],
  ["deepseek/deepseek-v3", "C"],
  ["openai/gpt-5-mini", "B"],
  ["anthropic/claude-haiku-4.5", "C"],
];
const BIG = ["openai/gpt-5", "anthropic/claude-opus-4", "google/gemini-2.5-pro", "openai/o3", "xai/grok-4"];
const UNITS: Record<Metric, Unit> = { carbon: "gCO2e", energy: "Wh", water: "mL" };

const pick = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)];

interface Store {
  users: Record<string, { password: string; orgId: number }>;
  orgs: Record<number, { id: number; name: string; is_demo: boolean; upstream: Upstream; house_spent: number }>;
  projects: (Project & { org_id: number })[];
  tokens: (AccessToken & { project_id: number })[];
  decisions: (Decision & { project_id: number; metric: Metric })[];
  nextId: number;
  poolSpent: number;
}

const s: Store = {
  users: {},
  orgs: {},
  projects: [],
  tokens: [],
  decisions: [],
  nextId: 1,
  poolSpent: 1.37,
};

function makeDecision(projectId: number, metric: Metric, at: Date, opts: Partial<Decision> = {}): Decision & { project_id: number; metric: Metric } {
  const [model, grade] = pick(SMALL);
  const difficulty = pick(DIFFS);
  const tokens_in = Math.round(80 + Math.random() * 2400);
  const tokens_out = Math.round(60 + Math.random() * 900);
  const replaced_footprint = +(0.6 + Math.random() * 4.5).toFixed(3);
  const saving = difficulty === "hard" ? 0.3 + Math.random() * 0.35 : 0.6 + Math.random() * 0.38;
  const footprint = +(replaced_footprint * (1 - saving)).toFixed(3);
  const r = Math.random();
  const outcome = r < 0.04 ? "failed" : r < 0.25 ? "dry_run" : "answered";
  return {
    id: s.nextId++,
    project_id: projectId,
    metric,
    created_at: at.toISOString(),
    task: pick(TASKS),
    difficulty,
    length: pick(LENGTHS),
    model,
    replaced_model: pick(BIG),
    tokens_in,
    tokens_out,
    cost_usd: outcome === "dry_run" ? null : +((tokens_in * 0.15 + tokens_out * 0.6) / 1e6 * (1 + Math.random() * 4)).toFixed(6),
    footprint,
    replaced_footprint,
    saving_pct: +(saving * 100).toFixed(1),
    fallbacks: Math.random() < 0.08 ? 1 : 0,
    outcome,
    via_house_key: Math.random() < 0.3,
    grade: Math.random() < 0.08 ? null : grade,
    ...opts,
  };
}

function newProject(orgId: number, name: string): Project & { org_id: number } {
  const p = {
    id: s.nextId++,
    org_id: orgId,
    name,
    floor_mode: "difficulty" as const,
    floor_value: null,
    objective: "balanced" as const,
    metric: "carbon" as const,
    max_ttft_s: 30,
    monthly_budget_usd: null,
    month_spent_usd: 0,
  };
  s.projects.push(p);
  return p;
}

function seed() {
  const demoOrg = 1;
  s.orgs[demoOrg] = {
    id: demoOrg,
    name: "Demo",
    is_demo: true,
    upstream: { configured: false, url: null, key_hint: null },
    house_spent: 0,
  };
  s.users["demo@rightsize.dev"] = { password: "x", orgId: demoOrg };
  const p1 = newProject(demoOrg, "Support bot");
  const p2 = newProject(demoOrg, "Coding agent");
  p1.monthly_budget_usd = 1.0;
  const now = Date.now();
  for (const p of [p1, p2]) {
    for (let i = 0; i < 750; i++) {
      const at = new Date(now - (i < 20 ? Math.random() * 600_000 : Math.random() * 30 * 86400_000));
      s.decisions.push(makeDecision(p.id, p.metric, at));
    }
  }
  s.decisions.sort((a, b) => a.created_at.localeCompare(b.created_at));
  s.decisions.forEach((d, i) => (d.id = i + 1000));
  s.nextId = 1000 + s.decisions.length;
  // Coding agent sits at ~85% of its budget so the 80% banner shows.
  p2.monthly_budget_usd = +(monthSpent(p2.id) / 0.85).toFixed(2);
  s.tokens.push({ id: s.nextId++, project_id: p1.id, name: "helpdesk-prod", prefix: "rs_Xk9a", created_at: new Date(now - 9 * 86400_000).toISOString(), last_used_at: new Date(now - 60_000).toISOString(), revoked: false });
  s.tokens.push({ id: s.nextId++, project_id: p1.id, name: "old-staging", prefix: "rs_Pq2m", created_at: new Date(now - 25 * 86400_000).toISOString(), last_used_at: null, revoked: true });
}
seed();

// Live traffic generator.
setInterval(() => {
  const n = Math.random() < 0.35 ? 2 : 1;
  for (let i = 0; i < n; i++) {
    const p = pick(s.projects);
    s.decisions.push(makeDecision(p.id, p.metric, new Date()));
  }
}, 1500);

const SESSION_KEY = "rs_mock_session";
const sessionEmail = () => localStorage.getItem(SESSION_KEY);

function monthSpent(projectId: number) {
  const start = new Date();
  start.setUTCDate(1);
  start.setUTCHours(0, 0, 0, 0);
  return s.decisions
    .filter((d) => d.project_id === projectId && new Date(d.created_at) >= start)
    .reduce((a, d) => a + (d.cost_usd ?? 0), 0);
}

function projectView(p: Project & { org_id: number }): Project {
  const { org_id: _o, ...rest } = p;
  void _o;
  return { ...rest, month_spent_usd: +monthSpent(p.id).toFixed(4) };
}

function me(email: string): Me {
  const u = s.users[email];
  const org = s.orgs[u.orgId];
  return {
    user: { email },
    org: { id: org.id, name: org.name, is_demo: org.is_demo, upstream: org.upstream },
    projects: s.projects.filter((p) => p.org_id === org.id).map(projectView),
    house: {
      trial_credit_usd: 0.5,
      trial_spent_usd: +org.house_spent.toFixed(4),
      pool_cap_usd: 3,
      pool_spent_usd: s.poolSpent,
      available: org.house_spent < 0.5 && s.poolSpent < 3,
    },
  };
}

function overview(p: Project, days: number): Overview {
  const since = Date.now() - days * 86400_000;
  const ds = s.decisions.filter((d) => d.project_id === p.id && new Date(d.created_at).getTime() >= since);
  const sum = (f: (d: Decision) => number, xs: Decision[] = ds) => xs.reduce((a, d) => a + f(d), 0);
  const footprint = sum((d) => d.footprint);
  const replaced = sum((d) => d.replaced_footprint);
  const byModel = new Map<string, Decision[]>();
  const byTask = new Map<string, Decision[]>();
  const byDay = new Map<string, Decision[]>();
  for (const d of ds) {
    byModel.set(d.model, [...(byModel.get(d.model) ?? []), d]);
    byTask.set(d.task, [...(byTask.get(d.task) ?? []), d]);
    const day = d.created_at.slice(0, 10);
    byDay.set(day, [...(byDay.get(day) ?? []), d]);
  }
  const ms = monthSpent(p.id);
  const days_: Overview["by_day"] = [];
  for (let i = days - 1; i >= 0; i--) {
    const day = new Date(Date.now() - i * 86400_000).toISOString().slice(0, 10);
    const xs = byDay.get(day) ?? [];
    days_.push({ day, requests: xs.length, avoided: sum((d) => d.replaced_footprint - d.footprint, xs) });
  }
  return {
    days,
    metric: p.metric,
    unit: UNITS[p.metric],
    totals: {
      requests: ds.length,
      answered: ds.filter((d) => d.outcome === "answered").length,
      dry_run: ds.filter((d) => d.outcome === "dry_run").length,
      failed: ds.filter((d) => d.outcome === "failed").length,
      footprint,
      replaced_footprint: replaced,
      avoided: replaced - footprint,
      avoided_pct: replaced ? ((replaced - footprint) / replaced) * 100 : 0,
      cost_usd: sum((d) => d.cost_usd ?? 0),
    },
    budget: {
      monthly_budget_usd: p.monthly_budget_usd,
      month_spent_usd: ms,
      pct: p.monthly_budget_usd ? ms / p.monthly_budget_usd : null,
    },
    by_model: [...byModel.entries()]
      .map(([model, xs]) => ({ model, requests: xs.length, footprint: sum((d) => d.footprint, xs), avoided: sum((d) => d.replaced_footprint - d.footprint, xs) }))
      .sort((a, b) => b.requests - a.requests),
    by_task: [...byTask.entries()]
      .map(([task, xs]) => ({ task, requests: xs.length, avoided: sum((d) => d.replaced_footprint - d.footprint, xs) }))
      .sort((a, b) => b.requests - a.requests),
    by_day: days_,
  };
}

function strip(d: Decision & { project_id: number; metric: Metric }): Decision {
  const { project_id: _p, metric: _m, ...rest } = d;
  void _p;
  void _m;
  return rest;
}

function randomToken() {
  const abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
  let t = "rs_";
  for (let i = 0; i < 32; i++) t += abc[Math.floor(Math.random() * abc.length)];
  return t;
}

async function handle(method: string, fullPath: string, body: any): Promise<Res> {
  const [path, qs] = fullPath.split("?");
  const q = new URLSearchParams(qs ?? "");
  const seg = path.split("/").filter(Boolean); // ["api", ...]

  if (method === "POST" && path === "/api/demo") {
    localStorage.setItem(SESSION_KEY, "demo@rightsize.dev");
    return ok(me("demo@rightsize.dev"));
  }
  if (method === "POST" && path === "/api/signup") {
    const email = String(body?.email ?? "").trim().toLowerCase();
    if (!email.includes("@")) return fail(400, "Enter a valid email", "invalid_email");
    if (String(body?.password ?? "").length < 8) return fail(400, "Password must be at least 8 characters", "weak_password");
    if (s.users[email]) return fail(409, "An account with this email already exists", "email_taken");
    const orgId = s.nextId++;
    s.orgs[orgId] = { id: orgId, name: email.split("@")[0], is_demo: false, upstream: { configured: false, url: null, key_hint: null }, house_spent: 0.07 };
    s.users[email] = { password: body.password, orgId };
    newProject(orgId, "Default");
    localStorage.setItem(SESSION_KEY, email);
    return ok(me(email));
  }
  if (method === "POST" && path === "/api/login") {
    const email = String(body?.email ?? "").trim().toLowerCase();
    const u = s.users[email];
    if (!u || u.password !== body?.password) return fail(401, "Wrong email or password", "bad_credentials");
    localStorage.setItem(SESSION_KEY, email);
    return ok(me(email));
  }

  const email = sessionEmail();
  if (!email) return fail(401, "Not signed in", "unauthenticated");
  if (!s.users[email]) {
    // The in-memory store resets on page reload: recreate a signed-in user so the session survives.
    const orgId = s.nextId++;
    s.orgs[orgId] = { id: orgId, name: email.split("@")[0], is_demo: false, upstream: { configured: false, url: null, key_hint: null }, house_spent: 0.07 };
    s.users[email] = { password: "password123", orgId };
    newProject(orgId, "Default");
  }
  const user = s.users[email];
  const org = s.orgs[user.orgId];
  const demoBlock = () => fail(403, "The demo organization is read-only", "demo_read_only");

  if (method === "POST" && path === "/api/logout") {
    localStorage.removeItem(SESSION_KEY);
    return ok(null, 204);
  }
  if (method === "GET" && path === "/api/me") return ok(me(email));
  if (method === "GET" && path === "/api/recommend") {
    // Precomputed by deploy/export_console_demo.py with the Python engine; floors snap to 80, 85, 90 or 95%.
    const floor = Math.min(95, Math.max(80, Math.round((Number(q.get("floor") ?? 0.9) * 100) / 5) * 5));
    const file = [q.get("task") ?? "coding", q.get("metric") ?? "carbon", q.get("mode") ?? "robust", q.get("length") ?? "Medium", floor].join("_");
    const res = await fetch(`/demo/recommend/${file}.json`);
    if (!res.ok) return fail(404, "This combination is not in the static demo.", "not_found");
    return ok(await res.json());
  }

  if (path === "/api/projects" && method === "POST") {
    if (org.is_demo) return demoBlock();
    return ok(projectView(newProject(org.id, String(body?.name || "Untitled"))), 201);
  }
  if (path === "/api/upstream") {
    if (org.is_demo) return demoBlock();
    if (method === "PUT") {
      const key = String(body?.key ?? "");
      org.upstream = { configured: true, url: body?.url || "https://ai-gateway.vercel.sh/v1", key_hint: `…${key.slice(-4)}` };
      return ok(org.upstream);
    }
    if (method === "DELETE") {
      org.upstream = { configured: false, url: null, key_hint: null };
      return ok(null, 204);
    }
  }
  if (path === "/api/upstream/test" && method === "POST") {
    if (!org.upstream.configured) return ok({ ok: false, models_served: 0, message: "No Upstream key configured" });
    return ok({ ok: true, models_served: 143, message: "Connected. 143 models served, 61 known to RightSize." });
  }
  if (seg[1] === "tokens" && method === "DELETE") {
    if (org.is_demo) return demoBlock();
    const t = s.tokens.find((t) => t.id === Number(seg[2]));
    if (t) t.revoked = true;
    return ok(null, 204);
  }

  if (seg[1] === "projects" && seg[2]) {
    const p = s.projects.find((p) => p.id === Number(seg[2]) && p.org_id === org.id);
    if (!p) return fail(404, "Project not found", "not_found");
    const sub = seg[3];
    if (!sub && method === "PATCH") {
      if (org.is_demo) return demoBlock();
      Object.assign(p, body as ProjectPatch);
      return ok(projectView(p));
    }
    if (sub === "tokens" && method === "GET") {
      return ok(s.tokens.filter((t) => t.project_id === p.id).map(({ project_id: _p, ...t }) => (void _p, t)));
    }
    if (sub === "tokens" && method === "POST") {
      if (org.is_demo) return demoBlock();
      const token = randomToken();
      const t = { id: s.nextId++, project_id: p.id, name: String(body?.name || "token"), prefix: token.slice(0, 7), created_at: new Date().toISOString(), last_used_at: null, revoked: false };
      s.tokens.push(t);
      return ok({ id: t.id, name: t.name, prefix: t.prefix, created_at: t.created_at, token }, 201);
    }
    if (sub === "overview") return ok(overview(p, Number(q.get("days") ?? 30)));
    if (sub === "decisions") {
      const after = q.get("after");
      const limit = Number(q.get("limit") ?? 50);
      let ds = s.decisions.filter((d) => d.project_id === p.id);
      if (after) ds = ds.filter((d) => d.id > Number(after));
      const items = ds.slice(-limit).reverse().map(strip);
      const all = s.decisions.filter((d) => d.project_id === p.id);
      return ok({ items, last_id: items[0]?.id ?? (after ? Number(after) : all.at(-1)?.id ?? null) });
    }
    if (sub === "playground" && method === "POST") {
      await new Promise((r) => setTimeout(r, 700));
      const prompt = String(body?.prompt ?? "");
      const task = /code|function|bug|python|error/i.test(prompt) ? "coding" : /prove|integral|equation|\d+\s*[*+/-]/i.test(prompt) ? "math" : "general";
      const difficulty = prompt.length > 300 ? "hard" : prompt.length > 80 ? "medium" : "easy";
      const d = makeDecision(p.id, p.metric, new Date(), { task, difficulty, outcome: "dry_run", cost_usd: null });
      s.decisions.push(d);
      const dry = org.is_demo || !org.upstream.configured;
      return ok({
        decision: strip(d),
        dry_run: dry,
        reason: dry ? (org.is_demo ? "The demo organization runs in dry-run: no model is called." : "Trial credit used up — add your own Upstream key in the Console.") : null,
        answer: dry
          ? `[RightSize dry run] Task: ${task}; difficulty: ${difficulty}. Would route to ${d.model} instead of ${d.replaced_model}, saving ${d.saving_pct}% of the footprint.`
          : "Here is a short answer from the chosen model. (mock)",
      });
    }
  }
  return fail(404, `No mock for ${method} ${path}`, "not_found");
}

export const mockTransport: Transport = async (method, path, body) => {
  await new Promise((r) => setTimeout(r, 120));
  const res = await handle(method, path, body);
  return structuredClone(res);
};
