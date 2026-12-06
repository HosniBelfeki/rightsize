// Types for the RightSize Cloud Console API (see the "Console API contract").

export type Grade = "A" | "B" | "C" | "D" | "E";
export type FloorMode = "difficulty" | "fixed";
export type Objective = "balanced" | "carbon" | "cost";
export type Metric = "carbon" | "energy" | "water";
export type Unit = "gCO2e" | "Wh" | "mL";
export type Outcome = "answered" | "dry_run" | "failed";

export interface Upstream {
  configured: boolean;
  url: string | null;
  key_hint: string | null;
}

export interface Project {
  id: number;
  name: string;
  floor_mode: FloorMode;
  floor_value: number | null;
  objective: Objective;
  metric: Metric;
  max_ttft_s: number;
  monthly_budget_usd: number | null;
  month_spent_usd: number;
}

export interface House {
  trial_credit_usd: number;
  trial_spent_usd: number;
  pool_cap_usd: number;
  pool_spent_usd: number;
  available: boolean;
}

export interface Me {
  user: { email: string };
  org: { id: number; name: string; is_demo: boolean; upstream: Upstream };
  projects: Project[];
  house: House;
}

export type ProjectPatch = Partial<
  Pick<
    Project,
    "name" | "floor_mode" | "floor_value" | "objective" | "metric" | "max_ttft_s" | "monthly_budget_usd"
  >
>;

export interface AccessToken {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
}

export interface CreatedToken {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  token: string;
}

export interface Overview {
  days: number;
  metric: Metric;
  unit: Unit;
  totals: {
    requests: number;
    answered: number;
    dry_run: number;
    failed: number;
    footprint: number;
    replaced_footprint: number;
    avoided: number;
    avoided_pct: number;
    cost_usd: number;
  };
  budget: { monthly_budget_usd: number | null; month_spent_usd: number; pct: number | null };
  by_model: { model: string; requests: number; footprint: number; avoided: number }[];
  by_task: { task: string; requests: number; avoided: number }[];
  by_day: { day: string; requests: number; avoided: number }[];
}

export interface Decision {
  id: number;
  created_at: string;
  task: string;
  difficulty: string;
  length: string;
  model: string;
  replaced_model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number | null;
  footprint: number;
  replaced_footprint: number;
  saving_pct: number;
  fallbacks: number;
  outcome: Outcome;
  via_house_key: boolean;
  grade: Grade | null;
}

export interface DecisionPage {
  items: Decision[];
  last_id: number | null;
}

export interface PlaygroundResult {
  decision: Decision;
  answer: string;
  dry_run: boolean;
  reason: string | null;
}

export interface UpstreamTest {
  ok: boolean;
  models_served: number;
  message: string;
}
