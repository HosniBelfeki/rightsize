import type { Grade, Unit } from "./types";

export const GRADE_COLOR: Record<Grade, string> = {
  A: "#1E8A4A",
  B: "#6DB33F",
  C: "#E3C21C",
  D: "#EE8A1E",
  E: "#D64328",
};
/** Text colour that stays legible on each grade colour. */
export const GRADE_INK: Record<Grade, string> = { A: "#fff", B: "#fff", C: "#15201A", D: "#15201A", E: "#fff" };

export const TASK_LABEL: Record<string, string> = {
  general: "General",
  coding: "Coding",
  agentic: "Agents",
  reasoning: "Reasoning",
  math: "Math",
  writing: "Writing",
  long_context: "Long docs",
  factual: "Factual",
};
export const taskLabel = (t: string) => TASK_LABEL[t] ?? t.replace(/_/g, " ");

const nf0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

export const fmtInt = (n: number) => nf0.format(n);
export const fmtPct = (n: number, digits = 0) => `${n.toFixed(digits)}%`;

export function fmtUsd(n: number | null | undefined, opts: { precise?: boolean } = {}) {
  if (n == null) return "—";
  if (n === 0) return "$0";
  if (opts.precise || Math.abs(n) < 0.01) {
    if (Math.abs(n) < 0.0001) return `$${n.toFixed(6)}`;
    return `$${n.toFixed(4)}`;
  }
  return `$${n.toFixed(2)}`;
}

/** Scale a footprint value to a readable unit: g → kg, Wh → kWh, mL → L. */
export function fmtFootprint(v: number, unit: Unit): { value: string; unit: string; n: number } {
  const big: Record<Unit, string> = { gCO2e: "kgCO₂e", Wh: "kWh", mL: "L" };
  const small: Record<Unit, string> = { gCO2e: "gCO₂e", Wh: "Wh", mL: "mL" };
  if (Math.abs(v) >= 1000) return { value: nf1.format(v / 1000), unit: big[unit], n: v / 1000 };
  return { value: v >= 100 ? nf0.format(v) : nf1.format(v), unit: small[unit], n: v };
}

export function fmtTime(iso: string) {
  const d = new Date(iso);
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function fmtDate(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function fmtTokens(n: number) {
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
}

export const UNIT_NAME: Record<Unit, string> = { gCO2e: "carbon", Wh: "energy", mL: "water" };
