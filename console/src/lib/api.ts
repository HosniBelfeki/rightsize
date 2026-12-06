import type {
  AccessToken,
  CreatedToken,
  DecisionPage,
  Me,
  Overview,
  PlaygroundResult,
  Project,
  ProjectPatch,
  Recommendation,
  RecommendQuery,
  Upstream,
  UpstreamTest,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, message: string, code: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

type Method = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

export type Transport = (method: Method, path: string, body?: unknown) => Promise<{ status: number; data: unknown }>;

const httpTransport: Transport = async (method, path, body) => {
  const res = await fetch(path, {
    method,
    credentials: "include",
    headers: body === undefined ? { Accept: "application/json" } : { "Content-Type": "application/json", Accept: "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data: unknown = null;
  if (res.status !== 204) {
    const text = await res.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { error: { message: text.slice(0, 200), code: "bad_response" } };
      }
    }
  }
  return { status: res.status, data };
};

let transport: Transport = httpTransport;

// Dev-only in-memory backend. `import.meta.env.DEV` is false in production builds, so this branch
// and the mock module are dropped from the bundle.
// VITE_DEMO=1 builds a static, read-only demo (no backend): the same in-memory API, kept in production.
if ((import.meta.env.DEV && import.meta.env.VITE_MOCK === "1") || import.meta.env.VITE_DEMO === "1") {
  const mock = await import("../mock/server");
  transport = mock.mockTransport;
}

export const isMock = import.meta.env.DEV && import.meta.env.VITE_MOCK === "1";
/** Static demo build: Models uses precomputed recommendations (floors 80 to 95%, 30 s latency limit). */
export const isStaticDemo = import.meta.env.VITE_DEMO === "1";

async function call<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const { status, data } = await transport(method, path, body);
  if (status >= 400) {
    const err = (data as { error?: { message?: string; code?: string } } | null)?.error;
    throw new ApiError(status, err?.message ?? `Request failed (${status})`, err?.code ?? String(status));
  }
  return data as T;
}

export const api = {
  me: () => call<Me>("GET", "/api/me"),
  login: (email: string, password: string) => call<Me>("POST", "/api/login", { email, password }),
  signup: (email: string, password: string) => call<Me>("POST", "/api/signup", { email, password }),
  demo: () => call<Me>("POST", "/api/demo"),
  logout: () => call<void>("POST", "/api/logout"),

  createProject: (name: string) => call<Project>("POST", "/api/projects", { name }),
  patchProject: (id: number, patch: ProjectPatch) => call<Project>("PATCH", `/api/projects/${id}`, patch),

  tokens: (projectId: number) => call<AccessToken[]>("GET", `/api/projects/${projectId}/tokens`),
  createToken: (projectId: number, name: string) =>
    call<CreatedToken>("POST", `/api/projects/${projectId}/tokens`, { name }),
  revokeToken: (tokenId: number) => call<void>("DELETE", `/api/tokens/${tokenId}`),

  overview: (projectId: number, days = 30) => call<Overview>("GET", `/api/projects/${projectId}/overview?days=${days}`),
  decisions: (projectId: number, after?: number | null, limit = 50) =>
    call<DecisionPage>(
      "GET",
      `/api/projects/${projectId}/decisions?${after != null ? `after=${after}&` : ""}limit=${limit}`,
    ),

  putUpstream: (url: string, key: string) => call<Upstream>("PUT", "/api/upstream", { url, key }),
  deleteUpstream: () => call<void>("DELETE", "/api/upstream"),
  testUpstream: () => call<UpstreamTest>("POST", "/api/upstream/test"),

  playground: (projectId: number, prompt: string) =>
    call<PlaygroundResult>("POST", `/api/projects/${projectId}/playground`, { prompt }),

  recommend: (q: RecommendQuery) =>
    call<Recommendation>(
      "GET",
      `/api/recommend?${new URLSearchParams({
        task: q.task,
        floor: String(q.floor),
        metric: q.metric,
        mode: q.mode,
        max_ttft: String(q.max_ttft),
        length: q.length,
      })}`,
    ),
};

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "demo_read_only") return "The demo is read-only. Sign up to change settings.";
    return err.message;
  }
  if (err instanceof Error) return err.message;
  return "Something went wrong";
}
