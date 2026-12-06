/** Public settings for the web app. Every value can be overridden with a NEXT_PUBLIC_* variable. */

export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
export const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "http://app.localhost:3000";
/** Public URL of the hosted proxy and platform API (api.<domain>). */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8787";
/** Until the platform API exists, the dashboard runs on typed mock data. Set to "false" to call API_URL. */
export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS !== "false";
/** WhatsApp number in international format, digits only (e.g. 21612345678). */
export const WHATSAPP_NUMBER = (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER ?? "").replace(/\D/g, "");

/** The OpenAI-compatible base URL clients use against the hosted proxy. */
export const HOSTED_BASE_URL = `${API_URL.replace(/\/$/, "")}/v1`;
export const LOCAL_BASE_URL = "http://127.0.0.1:8787";

export const TRIAL_REQUESTS = 200;

export function appUrl(path = "/"): string {
  return `${APP_URL.replace(/\/$/, "")}${path}`;
}

export function siteUrl(path = "/"): string {
  return `${SITE_URL.replace(/\/$/, "")}${path}`;
}

/** wa.me link with the plan (and the org, when known) prefilled, so an admin can activate it by hand. */
export function whatsappLink(plan: string, org?: string): string {
  const lines = [`Hello RightSize, I would like to subscribe to the ${plan} plan.`];
  if (org) lines.push(`Organization: ${org}`);
  const text = encodeURIComponent(lines.join("\n"));
  return WHATSAPP_NUMBER ? `https://wa.me/${WHATSAPP_NUMBER}?text=${text}` : `https://wa.me/?text=${text}`;
}
