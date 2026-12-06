import { NextResponse, type NextRequest } from "next/server";

/**
 * Host routing (Next.js 16 "proxy", formerly middleware).
 *
 * - app.<domain> (locally app.localhost:3000) serves the client dashboard. Its paths are rewritten
 *   into the `(app)` route group, which lives under the internal `/app` segment: app.host/logs -> /app/logs.
 * - Any other host serves the marketing site. The internal `/app` paths are not exposed there:
 *   they redirect to the same page on the app host.
 */
const APP_SEGMENT = "/app";

function isAppHost(host: string): boolean {
  return host.toLowerCase().startsWith("app.");
}

function appOrigin(request: NextRequest): string {
  if (process.env.NEXT_PUBLIC_APP_URL) return process.env.NEXT_PUBLIC_APP_URL.replace(/\/$/, "");
  const host = (request.headers.get("host") ?? request.nextUrl.host).replace(/^www\./, "");
  return `${request.nextUrl.protocol}//app.${host}`;
}

export function proxy(request: NextRequest) {
  const host = request.headers.get("host") ?? request.nextUrl.host;
  const { pathname, search } = request.nextUrl;
  const isInternal = pathname === APP_SEGMENT || pathname.startsWith(`${APP_SEGMENT}/`);

  if (isAppHost(host)) {
    if (isInternal) {
      // app.host/app/logs -> app.host/logs, so URLs stay clean.
      const clean = pathname.slice(APP_SEGMENT.length) || "/";
      return NextResponse.redirect(new URL(`${clean}${search}`, request.url));
    }
    const url = request.nextUrl.clone();
    url.pathname = pathname === "/" ? APP_SEGMENT : `${APP_SEGMENT}${pathname}`;
    return NextResponse.rewrite(url);
  }

  if (isInternal) {
    const rest = pathname.slice(APP_SEGMENT.length) || "/";
    return NextResponse.redirect(`${appOrigin(request)}${rest}${search}`);
  }
  return NextResponse.next();
}

export const config = {
  // Skip Next internals, route handlers and files with an extension (images, favicon, robots.txt...).
  matcher: ["/((?!_next/|api/|.*\\.[\\w]+$).*)"],
};
