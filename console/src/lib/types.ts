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

export type PlanningMode = "expected" | "robust" | "cautious";
export type AnswerLength = "Short" | "Medium" | "Long";
export type PointStatus = "recommended" | "baseline" | "feasible" | "below";

export interface ModelPoint {
  model: string;
  company: string;
  ttft_s: number;
  quality: number;
  impact: number;
  grade: Grade | null;
}

export interface ModelOption extends ModelPoint {
  quality_vs_best_pct: number;
  impact_p50: number;
  impact_p90: number;
  uncertainty_pct: number;
  savings_pct: number;
  estimated: boolean;
}

export interface EcoLabelRow {
  model: string;
  grade: Grade;
  eco_score: number;
  quality_vs_best_pct: number;
  energy_wh: number;
}

export interface Recommendation {
  task: string;
  task_label: string;
  task_description: string;
  benchmarks: string[];
  metric: Metric;
  unit: Unit;
  mode: PlanningMode;
  floor: number;
  max_ttft: number | null;
  length: AnswerLength;
  choice: ModelPoint;
  baseline: ModelPoint;
  savings_pct: number;
  quality_kept_pct: number;
  floor_quality: number;
  points: (ModelPoint & { status: PointStatus })[];
  front: { impact: number; quality: number }[];
  options: ModelOption[];
  labels: EcoLabelRow[];
  below_floor: number;
  notes: string[];
}

export interface RecommendQuery {
  task: string;
  floor: number;
  metric: Metric;
  mode: PlanningMode;
  max_ttft: number;
  length: AnswerLength;
}
