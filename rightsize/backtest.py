"""Walk-forward backtest of RightSize policies against baselines.

Every week, each policy picks one model per task using only the data available that day. The choice is then scored on
what really happened over the following week (mean footprint per query in the dataset). This mirrors how a team would
use RightSize: refresh the policy weekly, live with it for a week.

Policies
--------
* ``best``: the highest-quality usable model for each task (the baseline most users follow).
* ``flagship``: one model for everything, the best usable model on the general Intelligence Index.
* ``static``: RightSize's choice on the first week, never updated (falls back to ``best`` if the model disappears).
* ``rightsize``: RightSize refreshed weekly, ranking by the latest footprint (P50).
* ``rightsize_robust``: RightSize refreshed weekly, ranking by DriftGuard's P90 bound.
* ``rightsize_cautious``: as above, with the bound widened by the dataset's estimate uncertainty. The backtest scores
  choices on the dataset's own estimates, so it shows the cost of this extra caution, not its benefit.
* ``oracle``: the greenest model meeting the quality floor, chosen with hindsight (an upper bound, not a policy).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from rightsize import config as C
from rightsize import optimizer as O
from rightsize.forecast import DriftGuard, build_features

log = logging.getLogger(__name__)

POLICY_LABELS = {
    "best": "Best model per task (baseline)",
    "flagship": "One flagship for everything",
    "static": "RightSize, chosen once",
    "rightsize": "RightSize, weekly (latest value)",
    "rightsize_robust": "RightSize, weekly (DriftGuard P90)",
    "rightsize_cautious": "RightSize, weekly (cautious)",
    "oracle": "Hindsight oracle (upper bound)",
}


@dataclass
class BacktestConfig:
    length: str = C.DEFAULT_LENGTH
    quality_floor: float = C.DEFAULT_QUALITY_FLOOR
    max_ttft: float | None = C.DEFAULT_MAX_TTFT
    metric: str = "carbon"
    horizon: int = C.HORIZON_DAYS
    warmup_days: int = 42
    retrain_every_weeks: int = 4
    tasks: tuple[str, ...] = tuple(C.TASKS)


def _realized(live: pd.DataFrame, start: pd.Timestamp, cfg: BacktestConfig) -> pd.Series:
    window = live[
        (live[C.DATE] > start)
        & (live[C.DATE] <= start + pd.Timedelta(days=cfg.horizon))
        & (live[C.LENGTH] == cfg.length)
    ]
    return window.groupby(C.MODEL)[C.ENERGY].mean()


def _factor(row: pd.Series, metric: str) -> float:
    if metric == "energy":
        return 1.0
    return float(row["carbon_per_wh"] if metric == "carbon" else row["water_per_wh"])


def run(live: pd.DataFrame, cfg: BacktestConfig | None = None, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return one row per (week, policy, task) with the predicted and realized impact of the chosen model."""
    cfg = cfg or BacktestConfig()
    feats = feats if feats is not None else build_features(live, cfg.horizon)
    start = live[C.DATE].min() + pd.Timedelta(days=cfg.warmup_days)
    end = live[C.DATE].max() - pd.Timedelta(days=cfg.horizon)
    dates = pd.date_range(start, end, freq="7D")
    constraints = O.Constraints(cfg.quality_floor, cfg.max_ttft)
    guard: DriftGuard | None = None
    static_choice: dict[str, str] = {}
    records = []

    for week, date in enumerate(dates):
        if guard is None or week % cfg.retrain_every_weeks == 0:
            guard = DriftGuard(horizon=cfg.horizon).fit(feats, date)
        cand = O.build_candidates(live, date, cfg.length, guard=guard, feats=feats)
        if cand.empty:
            continue
        realized = _realized(live, date, cfg)
        by_model = cand.set_index(C.MODEL)

        flagship = O.recommend(cand, "general", O.Constraints(0.0, cfg.max_ttft), cfg.metric).baseline
        for task in cfg.tasks:
            exp = O.recommend(cand, task, constraints, cfg.metric, "expected")
            rob = O.recommend(cand, task, constraints, cfg.metric, "robust")
            cau = O.recommend(cand, task, constraints, cfg.metric, "cautious")
            if exp.baseline is None:
                continue
            ranked = exp.ranked.set_index(C.MODEL)
            picks = {
                "best": exp.baseline[C.MODEL],
                "flagship": flagship[C.MODEL]
                if flagship is not None and flagship[C.MODEL] in ranked.index
                else exp.baseline[C.MODEL],
                "rightsize": exp.choice[C.MODEL],
                "rightsize_robust": rob.choice[C.MODEL],
                "rightsize_cautious": cau.choice[C.MODEL],
            }
            if task not in static_choice:
                static_choice[task] = exp.choice[C.MODEL]
            picks["static"] = static_choice[task] if static_choice[task] in ranked.index else exp.baseline[C.MODEL]
            feasible = ranked[ranked["feasible"]]
            future = feasible.index.to_series().map(realized).dropna()
            if not future.empty:
                factors = feasible.loc[future.index].apply(lambda r: _factor(r, cfg.metric), axis=1)
                picks["oracle"] = (future * factors).idxmin()
            else:
                picks["oracle"] = exp.choice[C.MODEL]

            base_real = realized.get(exp.baseline[C.MODEL], np.nan) * _factor(
                by_model.loc[exp.baseline[C.MODEL]], cfg.metric
            )
            for policy, model in picks.items():
                row = by_model.loc[model]
                factor = _factor(row, cfg.metric)
                predicted = {"rightsize_robust": row["energy_p90"], "rightsize_cautious": row["energy_cautious"]}.get(
                    policy, row["energy_p50"]
                ) * factor
                real = realized.get(model, np.nan) * factor
                records.append(
                    {
                        "date": date,
                        "task": task,
                        "policy": policy,
                        "model": model,
                        "quality_vs_best": float(ranked.loc[model, "quality_vs_best"]),
                        "predicted": float(predicted),
                        "realized": float(real),
                        "baseline_realized": float(base_real),
                        "available": bool(model in realized.index),
                    }
                )
    out = pd.DataFrame(records)
    log.info("Backtest: %d weeks, %d decisions", out["date"].nunique() if not out.empty else 0, len(out))
    return out


def summarise(weekly: pd.DataFrame, quality_floor: float = C.DEFAULT_QUALITY_FLOOR) -> pd.DataFrame:
    """Aggregate the weekly records into one row per policy."""
    ok = weekly.dropna(subset=["realized", "baseline_realized"])
    rows = []
    for policy, group in ok.groupby("policy"):
        per_week = group.groupby("date").agg(realized=("realized", "mean"), baseline=("baseline_realized", "mean"))
        week_savings = 1 - per_week["realized"] / per_week["baseline"]
        rows.append(
            {
                "policy": policy,
                "label": POLICY_LABELS.get(policy, policy),
                "impact_per_query": group["realized"].mean(),
                "baseline_per_query": group["baseline_realized"].mean(),
                "savings_pct": (1 - group["realized"].sum() / group["baseline_realized"].sum()) * 100,
                "worst_week_savings_pct": week_savings.min() * 100,
                "quality_vs_best_pct": group["quality_vs_best"].mean() * 100,
                "below_floor_pct": (group["quality_vs_best"] < quality_floor - 1e-9).mean() * 100,
                "above_prediction_pct": (group["realized"] > group["predicted"] * (1 + 1e-9)).mean() * 100,
                "switches_per_task": group.sort_values("date")
                .groupby("task")["model"]
                .apply(lambda s: (s != s.shift()).sum() - 1)
                .mean(),
                "decisions": len(group),
            }
        )
    order = list(POLICY_LABELS)
    out = pd.DataFrame(rows)
    out["order"] = out["policy"].map(order.index)
    return out.sort_values("order").drop(columns="order").reset_index(drop=True)


def regret(weekly: pd.DataFrame) -> pd.DataFrame:
    """Extra footprint of each policy compared with the hindsight oracle, in percent of the oracle's footprint."""
    ok = weekly.dropna(subset=["realized"])
    pivot = ok.pivot_table(index=["date", "task"], columns="policy", values="realized")
    if "oracle" not in pivot:
        return pd.DataFrame()
    pivot = pivot.dropna(subset=["oracle"])
    rows = [
        {
            "policy": p,
            "label": POLICY_LABELS.get(p, p),
            "regret_pct": (pivot[p].sum() / pivot["oracle"].sum() - 1) * 100,
        }
        for p in pivot.columns
        if p != "oracle"
    ]
    return pd.DataFrame(rows)
