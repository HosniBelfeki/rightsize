"""Decision engine: per-task recommendation and team-level budget optimisation.

Two decisions are supported:

* ``recommend``: for one task, the configuration (model + reasoning effort, at a given output length) with the lowest
  impact among those that keep at least ``quality_floor`` of the quality of the best usable model and answer within
  ``max_ttft`` seconds. The baseline is that best usable model, which is what most users pick by default.
* ``team_plan``: for a mix of tasks, the traffic split that maximises quality under a footprint budget, solved as a
  linear program with SciPy's HiGHS solver. Sweeping the budget gives the quality/footprint Pareto frontier.

Three planning modes rank models by a different energy figure:

* ``expected``: the latest estimate (P50).
* ``robust``: DriftGuard's P90 bound, which covers how much the footprint may move over the next week.
* ``cautious``: the robust bound widened by the dataset's own uncertainty on each estimate (its ``Std`` columns),
  so a model whose footprint is poorly known is penalised as well as one whose footprint swings.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from rightsize import config as C
from rightsize import data as D
from rightsize import quality as Q
from rightsize.forecast import DriftGuard, latest_rows

MODES = {"expected": "energy_p50", "robust": "energy_p90", "cautious": "energy_cautious"}
MODE_LABELS = {
    "expected": "Expected (latest estimate)",
    "robust": "Robust (DriftGuard P90)",
    "cautious": "Cautious (DriftGuard P90 + estimate uncertainty)",
}
# One-sided 90% quantile of a standard normal distribution.
Z90 = 1.2816


def add_uncertainty(cand: pd.DataFrame) -> pd.DataFrame:
    """Add the dataset's relative uncertainty and the cautious energy bound to a candidate table.

    ``energy_cv`` is the dataset's standard deviation divided by its mean for each model (it is the same for energy,
    carbon and water, which are proportional). The cautious bound multiplies DriftGuard's P90 by (1 + Z90 * cv): it
    covers both the week-to-week drift and the uncertainty of today's estimate, and is deliberately conservative.
    """
    std = cand[C.ENERGY_STD] if C.ENERGY_STD in cand else pd.Series(0.0, index=cand.index)
    cv = (std / cand["energy_p50"]).replace([np.inf, -np.inf], np.nan).fillna(0.0).clip(lower=0.0)
    cand["energy_cv"] = cv
    cand["energy_std"] = cand["energy_p50"] * cv
    cand["energy_cautious"] = cand["energy_p90"] * (1 + Z90 * cv)
    return cand


def build_candidates(
    df: pd.DataFrame,
    date: pd.Timestamp,
    length: str,
    guard: DriftGuard | None = None,
    feats: pd.DataFrame | None = None,
    risk_ratio: pd.Series | None = None,
    default_margin: float = 0.13,
) -> pd.DataFrame:
    """One row per model available at ``date`` with quality scores and P50, P90 and cautious energy per query.

    P90 comes from ``guard`` applied to ``feats`` when given, otherwise from a precomputed ``risk_ratio`` (P90/P50 by
    model), otherwise from a constant ``default_margin``. See ``add_uncertainty`` for the cautious bound.
    """
    snap = D.snapshot(df, date, length)
    if snap.empty:
        return snap
    quality = Q.task_quality(snap).drop(columns=[C.MODEL])
    cand = pd.concat([snap.reset_index(drop=True), quality.reset_index(drop=True)], axis=1)
    cand["energy_p50"] = cand[C.ENERGY]
    cand["energy_p90"] = cand[C.ENERGY] * (1 + default_margin)
    if guard is not None and feats is not None:
        rows = latest_rows(feats[feats[C.LENGTH] == length], date)
        if not rows.empty:
            pred = guard.predict(rows)
            ratio = pd.Series((pred["energy_p90"] / pred["energy_p50"]).to_numpy(), index=rows[C.MODEL].to_numpy())
            mapped = cand[C.MODEL].map(ratio)
            cand["energy_p90"] = np.where(mapped.notna(), cand["energy_p50"] * mapped, cand["energy_p90"])
    elif risk_ratio is not None:
        mapped = cand[C.MODEL].map(risk_ratio)
        cand["energy_p90"] = np.where(mapped.notna(), cand["energy_p50"] * mapped, cand["energy_p90"])
    return add_uncertainty(cand)


def impact(cand: pd.DataFrame, metric: str = "carbon", mode: str = "expected") -> pd.Series:
    """Per-query impact (gCO2e, Wh or mL) for a planning mode (see ``MODES``)."""
    if metric not in C.IMPACTS:
        raise ValueError(f"Unknown impact metric {metric!r}; choose from {list(C.IMPACTS)}")
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode!r}; choose from {list(MODES)}")
    energy = cand[MODES[mode]]
    if metric == "energy":
        return energy
    factor = cand["carbon_per_wh"] if metric == "carbon" else cand["water_per_wh"]
    return energy * factor


@dataclass
class Constraints:
    """User requirements applied before optimising."""

    quality_floor: float = C.DEFAULT_QUALITY_FLOOR
    max_ttft: float | None = C.DEFAULT_MAX_TTFT
    companies: Iterable[str] | None = None
    min_context_k: float | None = None
    exclude_imputed: bool = False

    def usable(self, cand: pd.DataFrame, task: str) -> pd.Series:
        mask = cand[f"q_{task}"].notna()
        if self.max_ttft is not None:
            mask &= cand[C.TTFT] <= self.max_ttft
        if self.companies:
            mask &= cand[C.COMPANY].isin(list(self.companies))
        if self.min_context_k:
            mask &= cand["context_k"].fillna(0) >= self.min_context_k
        if self.exclude_imputed:
            mask &= ~cand[f"imp_{task}"].astype(bool)
        return mask


@dataclass
class Recommendation:
    task: str
    choice: pd.Series | None
    baseline: pd.Series | None
    ranked: pd.DataFrame
    metric: str
    mode: str
    notes: list[str] = field(default_factory=list)

    @property
    def savings(self) -> float:
        """Share of the baseline's impact avoided by the recommended choice (0.75 means 75% less)."""
        if self.choice is None or self.baseline is None or self.baseline["impact"] <= 0:
            return 0.0
        return float(1 - self.choice["impact"] / self.baseline["impact"])

    @property
    def quality_retained(self) -> float:
        if self.choice is None or self.baseline is None:
            return float("nan")
        return float(self.choice["quality"] / self.baseline["quality"])


def recommend(
    cand: pd.DataFrame,
    task: str,
    constraints: Constraints | None = None,
    metric: str = "carbon",
    mode: str = "expected",
) -> Recommendation:
    """Lowest-impact usable configuration that keeps ``quality_floor`` of the best usable model's quality."""
    if task not in C.TASKS:
        raise ValueError(f"Unknown task {task!r}; choose from {list(C.TASKS)}")
    constraints = constraints or Constraints()
    notes: list[str] = []
    pool = cand[constraints.usable(cand, task)].copy()
    if pool.empty:
        return Recommendation(task, None, None, pool, metric, mode, ["No model meets the latency and provider limits."])

    pool["quality"] = pool[f"q_{task}"]
    pool["impact"] = impact(pool, metric, mode)
    pool["impact_p50"] = impact(pool, metric, "expected")
    pool["impact_p90"] = impact(pool, metric, "robust")
    pool["impact_cautious"] = impact(pool, metric, "cautious")
    pool["impact_std"] = pool["impact_p50"] * pool["energy_cv"]
    baseline = pool.sort_values(["quality", C.TTFT], ascending=[False, True]).iloc[0]
    pool["quality_vs_best"] = pool["quality"] / baseline["quality"] if baseline["quality"] > 0 else np.nan
    pool["feasible"] = pool["quality_vs_best"] >= constraints.quality_floor - 1e-9
    pool["savings_vs_best"] = 1 - pool["impact"] / baseline["impact"]
    ranked = pool.sort_values(["feasible", "impact"], ascending=[False, True]).reset_index(drop=True)
    feasible = ranked[ranked["feasible"]]
    choice = feasible.iloc[0] if not feasible.empty else baseline
    if bool(pool.loc[pool[C.MODEL] == choice[C.MODEL], f"imp_{task}"].iloc[0]):
        notes.append("The quality score of the recommended model is estimated by the imputation model.")
    if choice[C.MODEL] == baseline[C.MODEL]:
        notes.append("The best model is already the lowest-impact option that meets your quality floor.")
    return Recommendation(task, choice, baseline, ranked, metric, mode, notes)


def length_profile(
    df: pd.DataFrame, model: str, date: pd.Timestamp, metric: str = "carbon", lookback_days: int = 7
) -> pd.DataFrame:
    """Per-query impact of one model at every answer length, from its latest snapshot on or before ``date``.

    Answer length is a second lever on top of the model choice: the same model emits less when asked for a shorter
    answer. Returns one row per available length, shortest first, with the output tokens and the impact.
    """
    rows = df[
        (df[C.MODEL] == model) & (df[C.DATE] <= date) & (df[C.DATE] > date - pd.Timedelta(days=lookback_days))
    ]
    if rows.empty:
        return pd.DataFrame(columns=[C.LENGTH, "tokens", "impact"])
    latest = rows.sort_values(C.DATE).groupby(C.LENGTH, as_index=False).tail(1).copy()
    latest["energy_p50"] = latest[C.ENERGY]
    latest["impact"] = impact(latest, metric, "expected")
    latest["tokens"] = latest[C.TOKENS].astype(float)
    latest["order"] = latest[C.LENGTH].map({k: i for i, k in enumerate(C.LENGTH_ORDER)})
    return latest.sort_values("order")[[C.LENGTH, "tokens", "impact"]].reset_index(drop=True)


def shorter_answer_saving(profile: pd.DataFrame, current: str, target: str = "Short") -> float | None:
    """Share of the per-query impact avoided by asking for ``target`` length instead of ``current``; None if unknown."""
    by_length = profile.set_index(C.LENGTH)["impact"]
    if current not in by_length or target not in by_length or by_length[current] <= 0:
        return None
    return float(1 - by_length[target] / by_length[current])


def pareto_front(points: pd.DataFrame, x: str = "impact", y: str = "quality") -> pd.DataFrame:
    """Rows not dominated by another row (lower or equal impact and higher or equal quality)."""
    ordered = points.sort_values([x, y], ascending=[True, False])
    best = -np.inf
    keep = []
    for idx, row in ordered.iterrows():
        if row[y] > best + 1e-12:
            keep.append(idx)
            best = row[y]
    return ordered.loc[keep]


@dataclass
class TeamPlan:
    allocation: pd.DataFrame  # task, model, share of that task's traffic
    quality: float  # traffic-weighted quality relative to each task's best usable model
    impact_per_request: float
    baseline_impact_per_request: float
    status: str

    @property
    def savings(self) -> float:
        if self.baseline_impact_per_request <= 0:
            return 0.0
        return float(1 - self.impact_per_request / self.baseline_impact_per_request)


def team_plan(
    cand: pd.DataFrame,
    mix: dict[str, float],
    budget_per_request: float | None,
    constraints: Constraints | None = None,
    metric: str = "carbon",
    mode: str = "robust",
    min_quality: float = 0.6,
) -> TeamPlan:
    """Traffic split across models that maximises average relative quality under an impact budget.

    ``mix`` maps task keys to traffic shares (normalised internally). ``budget_per_request`` is the allowed average
    impact per request; ``None`` means no budget (pure quality maximisation). Pairs below ``min_quality`` of the
    task's best usable model are never used.
    """
    constraints = constraints or Constraints()
    total = sum(v for v in mix.values() if v > 0)
    if total <= 0:
        raise ValueError("The task mix must contain at least one positive share.")
    weights = {t: v / total for t, v in mix.items() if v > 0}

    pairs = []
    baseline = 0.0
    for task, weight in weights.items():
        rec = recommend(
            cand,
            task,
            Constraints(
                0.0, constraints.max_ttft, constraints.companies, constraints.min_context_k, constraints.exclude_imputed
            ),
            metric,
            mode,
        )
        if rec.baseline is None:
            raise ValueError(f"No usable model for task {task!r} under the current limits.")
        baseline += weight * rec.baseline["impact"]
        usable = rec.ranked[rec.ranked["quality_vs_best"] >= min_quality]
        for _, row in usable.iterrows():
            pairs.append((task, row[C.MODEL], weight, row["quality_vs_best"], row["impact"]))
    table = pd.DataFrame(pairs, columns=["task", "model", "weight", "quality", "impact"])

    # Variables: share of each task's traffic sent to each model. Maximise sum(w * q * x) -> minimise the negative.
    c = -(table["weight"] * table["quality"]).to_numpy()
    tasks = list(weights)
    a_eq = np.zeros((len(tasks), len(table)))
    for i, task in enumerate(tasks):
        a_eq[i, (table["task"] == task).to_numpy()] = 1.0
    b_eq = np.ones(len(tasks))
    a_ub = b_ub = None
    if budget_per_request is not None:
        a_ub = (table["weight"] * table["impact"]).to_numpy()[None, :]
        b_ub = np.array([budget_per_request])
    result = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=(0, 1), method="highs")
    if not result.success:
        return TeamPlan(
            pd.DataFrame(columns=["task", "model", "share"]), float("nan"), float("nan"), baseline, result.message
        )
    table["share"] = result.x
    alloc = table[table["share"] > 1e-6].copy()
    quality = float((alloc["weight"] * alloc["quality"] * alloc["share"]).sum())
    spent = float((alloc["weight"] * alloc["impact"] * alloc["share"]).sum())
    return TeamPlan(
        alloc[["task", "model", "share", "quality", "impact"]].reset_index(drop=True),
        quality,
        spent,
        baseline,
        "optimal",
    )


def team_frontier(
    cand: pd.DataFrame,
    mix: dict[str, float],
    constraints: Constraints | None = None,
    metric: str = "carbon",
    mode: str = "robust",
    steps: int = 25,
) -> pd.DataFrame:
    """Quality reachable for a range of budgets, from the greenest feasible plan to the unconstrained one."""
    best = team_plan(cand, mix, None, constraints, metric, mode)
    low = _min_impact(cand, mix, constraints, metric, mode)
    high = best.impact_per_request
    rows = []
    for budget in np.linspace(low, high, steps):
        plan = team_plan(cand, mix, float(budget), constraints, metric, mode)
        if plan.status == "optimal":
            rows.append(
                {"budget": budget, "quality": plan.quality, "impact": plan.impact_per_request, "savings": plan.savings}
            )
    return pd.DataFrame(rows)


def _min_impact(
    cand: pd.DataFrame, mix: dict[str, float], constraints: Constraints | None, metric: str, mode: str
) -> float:
    """Smallest average impact reachable when every task uses its greenest model above the quality cut-off."""
    constraints = constraints or Constraints()
    total = sum(v for v in mix.values() if v > 0)
    value = 0.0
    for task, share in mix.items():
        if share <= 0:
            continue
        rec = recommend(
            cand,
            task,
            Constraints(
                0.6, constraints.max_ttft, constraints.companies, constraints.min_context_k, constraints.exclude_imputed
            ),
            metric,
            mode,
        )
        if rec.choice is None:
            raise ValueError(f"No usable model for task {task!r} under the current limits.")
        value += share / total * float(rec.choice["impact"])
    return value * (1 + 1e-9)
