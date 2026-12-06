"""Eco-label: grade every model from A (most eco-efficient) to E for a task, like an appliance energy label.

The grade comes from a cross-efficiency Data Envelopment Analysis (DEA), the method used by the "How Hungry is AI?"
benchmark to rank models by eco-efficiency. Each model is a decision unit that turns environmental inputs (energy,
carbon and water per query) into an output (its quality score on the task). DEA asks, for every model, which input and
output weights would make it look best; cross-efficiency then scores every model with every other model's weights and
averages the results, so no model can grade itself with flattering weights alone.

Only models that meet the quality floor are graded. Without that rule, a tiny model with a fraction of the best model's
quality would earn an A simply for being cheap, which is not a useful choice. Models below the floor are marked
"below floor" instead of receiving a grade.

Grades are relative, as in the Hugging Face AI Energy Score: eligible models are ranked by cross-efficiency within the
task and split into fifths, so A is the top 20% of them and E the bottom 20%. Only the model snapshot dataset is used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from rightsize import config as C
from rightsize import optimizer as O

LABELS = ["A", "B", "C", "D", "E"]
BELOW_FLOOR = "below floor"
LABEL_COLORS = {"A": "#1a9850", "B": "#91cf60", "C": "#fee08b", "D": "#fc8d59", "E": "#d73027", BELOW_FLOOR: "#cfd8d3"}
LABEL_TEXT = {"A": "#ffffff", "B": "#1d2b25", "C": "#1d2b25", "D": "#1d2b25", "E": "#ffffff", BELOW_FLOOR: "#1d2b25"}
INPUTS = ("energy", "carbon", "water")


def _inputs(cand: pd.DataFrame, mode: str) -> np.ndarray:
    if mode not in O.MODES:
        raise ValueError(f"Unknown mode {mode!r}; choose from {list(O.MODES)}")
    energy = cand[O.MODES[mode]].to_numpy(dtype=float)
    return np.column_stack(
        [energy, energy * cand["carbon_per_wh"].to_numpy(), energy * cand["water_per_wh"].to_numpy()]
    )


def dea_scores(inputs: np.ndarray, outputs: np.ndarray, eps: float = 1e-6) -> tuple[np.ndarray, np.ndarray]:
    """Return (CCR efficiency, cross-efficiency) for each unit; both lie in (0, 1], higher is better.

    ``inputs`` is (n, m) and ``outputs`` is (n, s), all strictly positive. For each unit d the multiplier model is
    max u.y_d  s.t.  v.x_d = 1,  u.y_j - v.x_j <= 0 for every j,  u, v >= eps.
    """
    x = np.asarray(inputs, dtype=float)
    y = np.asarray(outputs, dtype=float)
    if y.ndim == 1:
        y = y[:, None]
    n, m = x.shape
    s = y.shape[1]
    # Rescale every column to a mean of 1: DEA is unit-invariant and the solver is better conditioned.
    x = x / x.mean(axis=0)
    y = y / y.mean(axis=0)
    a_ub = np.hstack([y, -x])  # u.y_j - v.x_j <= 0
    b_ub = np.zeros(n)
    efficiency = np.zeros(n)
    cross = np.zeros((n, n))
    for d in range(n):
        c = np.concatenate([-y[d], np.zeros(m)])
        a_eq = np.concatenate([np.zeros(s), x[d]])[None, :]
        res = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=[1.0], bounds=[(eps, None)] * (s + m), method="highs")
        if not res.success:
            efficiency[d] = np.nan
            cross[d] = np.nan
            continue
        u, v = res.x[:s], res.x[s:]
        efficiency[d] = float(u @ y[d])
        cross[d] = (y @ u) / (x @ v)
    return np.clip(efficiency, 0, 1), np.clip(np.nanmean(cross, axis=0), 0, 1)


def grade(scores: pd.Series) -> pd.Series:
    """Map scores to A-E by rank: the top fifth of models is A, the bottom fifth is E."""
    # Rank position r (1 = best) of n models maps to label floor((r - 1) * 5 / n): fifths for large n, and the best
    # model always gets A even when only a few models are eligible.
    n = len(scores)
    ranks = scores.rank(ascending=False, method="min")
    index = np.floor((ranks - 1) * len(LABELS) / n).clip(0, len(LABELS) - 1).astype(int)
    return index.map(lambda i: LABELS[i])


def eco_labels(
    cand: pd.DataFrame, task: str, mode: str = "expected", quality_floor: float = C.DEFAULT_QUALITY_FLOOR
) -> pd.DataFrame:
    """Eco-label of every model with a quality score for ``task``.

    Models whose score is at least ``quality_floor`` times the best score are graded A to E by cross-efficiency; the
    others get ``BELOW_FLOOR``. Returns one row per model, graded models first (best first), with the CCR efficiency,
    the cross-efficiency score (0 to 100, empty below the floor), the label, the quality and the energy used.
    """
    if task not in C.TASKS:
        raise ValueError(f"Unknown task {task!r}; choose from {list(C.TASKS)}")
    if not 0 <= quality_floor <= 1:
        raise ValueError("quality_floor must be between 0 and 1")
    columns = [C.MODEL, "label", "eco_score", "ccr_efficiency", "quality", "quality_vs_best", "energy_wh"]
    pool = cand[cand[f"q_{task}"].notna()].reset_index(drop=True)
    if pool.empty:
        return pd.DataFrame(columns=columns)
    quality = pool[f"q_{task}"].clip(lower=1e-3).to_numpy(dtype=float)
    out = pd.DataFrame(
        {
            C.MODEL: pool[C.MODEL],
            "label": BELOW_FLOOR,
            "eco_score": np.nan,
            "ccr_efficiency": np.nan,
            "quality": quality,
            "quality_vs_best": quality / quality.max(),
            "energy_wh": _inputs(pool, mode)[:, 0],
        }
    )
    eligible = (out["quality_vs_best"] >= quality_floor - 1e-9).to_numpy()
    if eligible.sum() == 1:
        out.loc[eligible, ["label", "eco_score", "ccr_efficiency"]] = ["A", 100.0, 1.0]
    elif eligible.sum() >= 2:
        efficiency, cross = dea_scores(_inputs(pool[eligible], mode), quality[eligible])
        out.loc[eligible, "eco_score"] = cross * 100
        out.loc[eligible, "ccr_efficiency"] = efficiency
        out.loc[eligible, "label"] = grade(out.loc[eligible, "eco_score"]).to_numpy()
    out["graded"] = eligible
    out = out.sort_values(["graded", "eco_score", "quality"], ascending=[False, False, False])
    return out[columns].reset_index(drop=True)
