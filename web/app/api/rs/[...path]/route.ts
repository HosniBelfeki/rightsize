import type { NextRequest } from "next/server";

/**
 * Same-origin bridge to the RightSize proxy, so the browser is not blocked by CORS.
 * Only the proxy's public endpoints are forwarded; anything else is a 404.
 */
const UPSTREAM = (process.env.RIGHTSIZE_API_URL ?? process.env.NEXT_PUBLIC_RIGHTSIZE_API_URL ?? "http://127.0.0.1:8788").replace(
  /\/$/,
  "",
);

const ALLOWED: Record<string, "GET" | "POST"> = {
  health: "GET",
  stats: "GET",
  "v1/models": "GET",
  "v1/chat/completions": "POST",
  "v1/messages": "POST",
};

async function forward(request: NextRequest, ctx: RouteContext<"/api/rs/[...path]">) {
  const path = (await ctx.params).path.join("/");
  if (ALLOWED[path] !== request.method) {
    return Response.json({ detail: `Not forwarded: ${request.method} /${path}` }, { status: 404 });
  }
  const headers = new Headers({ "Content-Type": "application/json" });
  for (const name of ["authorization", "x-api-key", "anthropic-version"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const res = await fetch(`${UPSTREAM}/${path}`, {
      method: request.method,
      headers,
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(request.method === "POST" ? 120_000 : 4_000),
    });
    return new Response(res.body, {
      status: res.status,
      headers: { "Content-Type": res.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return Response.json({ detail: `RightSize proxy unreachable at ${UPSTREAM}` }, { status: 502 });
  }
}

export const GET = forward;
export const POST = forward;
