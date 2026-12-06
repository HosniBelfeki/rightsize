/** Formatters with a fixed locale and time zone, so server and browser output match. */

const int = new Intl.NumberFormat("en-US");
const dec1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
const usdSmall = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 5 });
const dateFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const dayFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const dateTimeFmt = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "UTC",
});

export const fmtInt = (n: number) => int.format(Math.round(n));
export const fmtUsd = (n: number) => (n > 0 && n < 0.01 ? usdSmall.format(n) : usd.format(n));
export const fmtPct = (n: number, digits = 1) => `${(n * 100).toFixed(digits)}%`;

export function fmtGrams(g: number): string {
  if (g >= 1_000_000) return `${dec1.format(g / 1_000_000)} t`;
  if (g >= 1000) return `${dec1.format(g / 1000)} kg`;
  return `${dec1.format(g)} g`;
}

export function fmtWh(wh: number): string {
  if (wh >= 1_000_000) return `${dec1.format(wh / 1_000_000)} MWh`;
  if (wh >= 1000) return `${dec1.format(wh / 1000)} kWh`;
  return `${dec1.format(wh)} Wh`;
}

export function fmtMl(ml: number): string {
  if (ml >= 1000) return `${dec1.format(ml / 1000)} L`;
  return `${dec1.format(ml)} ml`;
}

export const fmtDate = (iso: string) => dateFmt.format(new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso));
export const fmtDay = (iso: string) => dayFmt.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
export const fmtDateTime = (iso: string) => `${dateTimeFmt.format(new Date(iso))} UTC`;
