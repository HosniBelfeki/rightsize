"""Task quality profiles, with a benchmark-imputation model for missing scores.

About a quarter of the benchmark cells are empty. Dropping those models would hide some of the greenest options, so
RightSize fills the gaps with an iterative imputer (Bayesian ridge regression of each benchmark on the others), fitted
on the models of the same snapshot. Scores are only compared inside one snapshot, because the Artificial Analysis
Intelligence Index was re-scaled during the period covered by the dataset.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.experimental import enable_iterative_imputer  # noqa: F401  (registers IterativeImputer)
from sklearn.impute import IterativeImputer
from sklearn.linear_model import BayesianRidge

from rightsize import config as C


def _imputer() -> IterativeImputer:
    return IterativeImputer(estimator=BayesianRidge(), max_iter=15, random_state=0, sample_posterior=False)


def impute_benchmarks(snap: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (imputed scores, mask of originally missing cells) for the benchmark columns of a snapshot."""
    columns = [c for c in C.BENCHMARKS if c in snap.columns and snap[c].notna().any()]
    observed = snap[columns].astype(float)
    if observed.empty or len(observed) < 3:
        return observed, observed.isna()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        filled = _imputer().fit_transform(observed.to_numpy())
    lower = np.nanmin(observed.to_numpy(), axis=0)
    upper = np.nanmax(observed.to_numpy(), axis=0)
    filled = np.clip(filled, lower - 0.1 * np.abs(lower), upper + 0.1 * np.abs(upper))
    imputed = pd.DataFrame(filled, columns=columns, index=snap.index)
    return imputed, observed.isna()


def task_quality(snap: pd.DataFrame) -> pd.DataFrame:
    """Score every model of a snapshot on every task.

    Returns one row per model with, for each task key, the raw score (``q_<task>``), the score relative to the best
    model in the snapshot (``rel_<task>``) and whether the score relied on imputation only (``imp_<task>``).
    """
    imputed, missing = impute_benchmarks(snap)
    out = pd.DataFrame({C.MODEL: snap[C.MODEL].to_numpy()}, index=snap.index)
    for key, task in C.TASKS.items():
        columns = [c for c in task.benchmarks if c in imputed.columns]
        if not columns:
            out[f"q_{key}"] = np.nan
            out[f"rel_{key}"] = np.nan
            out[f"imp_{key}"] = True
            continue
        score = imputed[columns].mean(axis=1)
        best = score.max()
        out[f"q_{key}"] = score
        out[f"rel_{key}"] = score / best if best and best > 0 else np.nan
        out[f"imp_{key}"] = missing[columns].all(axis=1)
    return out


@dataclass
class ImputationReport:
    """Hold-out accuracy of the imputer against a column-mean baseline (percentage points)."""

    mae_imputer: float
    mae_column_mean: float
    n_cells: int

    @property
    def improvement(self) -> float:
        return 1.0 - self.mae_imputer / self.mae_column_mean if self.mae_column_mean else 0.0


def evaluate_imputation(
    snap: pd.DataFrame, fraction: float = 0.15, repeats: int = 30, seed: int = 0
) -> ImputationReport:
    """Hide a random share of known benchmark scores, impute them, and compare the error with a column mean."""
    rng = np.random.default_rng(seed)
    columns = [c for c in C.BENCHMARKS if c in snap.columns and snap[c].notna().sum() >= 5]
    data = snap[columns].astype(float).to_numpy()
    known = np.argwhere(~np.isnan(data))
    errors_model, errors_mean = [], []
    for _ in range(repeats):
        pick = known[rng.random(len(known)) < fraction]
        if len(pick) == 0:
            continue
        masked = data.copy()
        masked[pick[:, 0], pick[:, 1]] = np.nan
        keep = ~np.isnan(masked).all(axis=0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            filled = np.full_like(masked, np.nan)
            filled[:, keep] = _imputer().fit_transform(masked[:, keep])
        col_mean = np.nanmean(masked, axis=0)
        for r, c in pick:
            if not keep[c]:
                continue
            truth = data[r, c]
            errors_model.append(abs(filled[r, c] - truth))
            errors_mean.append(abs(col_mean[c] - truth))
    return ImputationReport(float(np.mean(errors_model)), float(np.mean(errors_mean)), len(errors_model))
