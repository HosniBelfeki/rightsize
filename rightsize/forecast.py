"""DriftGuard: next-week forecast of the per-query footprint of each model.

The footprint of the same model changes a lot over time in the dataset (a median 2.5x gap between its lowest and
highest daily energy). A recommendation computed from one day can therefore be wrong a week later. DriftGuard predicts
the average energy per query of each (model, output length) over the next ``HORIZON_DAYS`` days, with:

* a median forecast (P50) from gradient-boosted quantile regression, used for the "expected" policy;
* an upper forecast (P90) calibrated with split conformal prediction, used for the "robust" policy, so that the
  actual weekly footprint stays below the bound about 90% of the time.

Only energy is forecast: in the dataset, carbon and water are energy multiplied by host-specific factors
(``carbon_per_wh`` and ``water_per_wh``, see ``rightsize.data``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from rightsize import config as C

log = logging.getLogger(__name__)

CATEGORICAL = [C.HOST, C.HARDWARE, C.COMPANY]
NUMERIC = [
    "log_e",
    "mean_7",
    "mean_14",
    "mean_30",
    "std_7",
    "std_30",
    "min_30",
    "max_30",
    "dev_30",
    "trend",
    "log_ttft",
    "ttft_dev",
    "log_tps",
    "n_obs_30",
    "age_days",
    "size_rank",
    "is_reasoning",
    "tokens",
    "dow",
]
FEATURES = NUMERIC + CATEGORICAL


def _series_features(group: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """Rolling features and next-week target for one (model, length) series."""
    g = group.set_index(C.DATE).sort_index()
    daily = g[["log_e", "log_ttft", "log_tps"]].asfreq("D")
    e = daily["log_e"]
    feats = pd.DataFrame(index=daily.index)
    feats["mean_7"] = e.rolling(7, min_periods=1).mean()
    feats["mean_14"] = e.rolling(14, min_periods=1).mean()
    feats["mean_30"] = e.rolling(30, min_periods=1).mean()
    feats["std_7"] = e.rolling(7, min_periods=2).std()
    feats["std_30"] = e.rolling(30, min_periods=2).std()
    feats["min_30"] = e.rolling(30, min_periods=1).min()
    feats["max_30"] = e.rolling(30, min_periods=1).max()
    feats["n_obs_30"] = e.rolling(30, min_periods=1).count()
    previous_week = e.shift(7).rolling(7, min_periods=1).mean()
    feats["trend"] = (feats["mean_7"] - previous_week).fillna(0.0)
    feats["ttft_dev"] = daily["log_ttft"] - daily["log_ttft"].rolling(30, min_periods=1).mean()
    # Mean log energy over the next `horizon` days (t+1 .. t+horizon), requiring at least 3 observations.
    feats["target_mean"] = e.shift(-horizon).rolling(horizon, min_periods=3).mean()
    feats = feats.loc[g.index]
    out = g.join(feats)
    out["dev_30"] = out["log_e"] - out["mean_30"]
    out["age_days"] = (out.index - out.index.min()).days.astype(float)
    out["dow"] = out.index.day_of_week.astype(float)
    return out.reset_index()


def build_features(df: pd.DataFrame, horizon: int = C.HORIZON_DAYS) -> pd.DataFrame:
    """Feature table with one row per observed (model, length, date) and the relative target ``y``."""
    base = df[[C.MODEL, C.LENGTH, C.DATE, C.ENERGY, C.TTFT, C.TPS, C.TOKENS, "size_rank", "is_reasoning", *CATEGORICAL]]
    base = base.copy()
    base["log_e"] = np.log(base[C.ENERGY])
    base["log_ttft"] = np.log(base[C.TTFT].clip(lower=0.05))
    base["log_tps"] = np.log(base[C.TPS].clip(lower=0.5))
    base["tokens"] = base[C.TOKENS].astype(float)
    base["is_reasoning"] = base["is_reasoning"].astype(float)
    parts = [_series_features(group, horizon) for _, group in base.groupby([C.MODEL, C.LENGTH], sort=False)]
    feats = pd.concat(parts, ignore_index=True)
    for column in CATEGORICAL:
        feats[column] = feats[column].astype("category")
    # Predict the change from the latest observation: the level is known, the drift is learned.
    feats["y"] = feats["target_mean"] - feats["log_e"]
    return feats


def _regressor(quantile: float) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        loss="quantile",
        quantile=quantile,
        learning_rate=0.05,
        max_iter=300,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        categorical_features="from_dtype",
        random_state=0,
    )


@dataclass
class DriftGuard:
    """Upper-bound forecaster: conformalised quantile gradient boosting for next-week energy per query.

    * P50 is the latest observation. Our time-based tests showed that persistence is the best point forecast for this
      data (the series behave close to a random walk), so DriftGuard does not try to beat it.
    * P90 is a gradient-boosted 90% quantile of the log change over the next week, widened with normalised split
      conformal prediction (scores scaled by each series' recent volatility). It answers "how high could this
      model's footprint go next week?" with a calibrated coverage close to 90%.
    """

    horizon: int = C.HORIZON_DAYS
    coverage: float = 0.90
    calibration_days: int = 84
    conformal_shift: float = 0.0
    naive_margin: float = 0.0
    scale_floor: float = 0.02
    trained_until: pd.Timestamp | None = None
    _q: HistGradientBoostingRegressor | None = field(default=None, repr=False)

    def _scale(self, rows: pd.DataFrame) -> np.ndarray:
        return np.maximum(rows["std_30"].fillna(rows["std_30"].median()).to_numpy(), self.scale_floor)

    @staticmethod
    def _conformal_level(n: int, coverage: float) -> float:
        return min(1.0, np.ceil((n + 1) * coverage) / n)

    def fit(self, feats: pd.DataFrame, as_of: pd.Timestamp) -> DriftGuard:
        """Train on rows whose target window ended on or before ``as_of`` (no look-ahead)."""
        usable = feats[(feats[C.DATE] + pd.Timedelta(days=self.horizon) <= as_of) & feats["y"].notna()]
        if len(usable) < 500:
            raise ValueError(f"Not enough history to train DriftGuard before {as_of.date()} ({len(usable)} rows).")
        # Calibrate on the most recent weeks: at most `calibration_days`, and never more than a third of the history.
        span = (usable[C.DATE].max() - usable[C.DATE].min()).days
        cal_start = usable[C.DATE].max() - pd.Timedelta(days=int(min(self.calibration_days, span / 3)))
        train = usable[usable[C.DATE] < cal_start]
        calib = usable[usable[C.DATE] >= cal_start]
        if len(train) < 300 or len(calib) < 100:
            raise ValueError(f"Not enough history to train and calibrate DriftGuard before {as_of.date()}.")

        self._q = _regressor(self.coverage).fit(train[FEATURES], train["y"])
        y = calib["y"].to_numpy()
        scores = (y - self._q.predict(calib[FEATURES])) / self._scale(calib)
        level = self._conformal_level(len(scores), self.coverage)
        self.conformal_shift = float(np.quantile(scores, level))
        self.naive_margin = float(np.quantile(y, level))
        self.trained_until = as_of
        log.info("DriftGuard trained on %d rows until %s (shift %.3f)", len(train), as_of.date(), self.conformal_shift)
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        """Return P50 (latest value) and calibrated P90 energy, in Wh per query, for each feature row."""
        if self._q is None:
            raise RuntimeError("DriftGuard must be fitted before predict().")
        base = rows["log_e"].to_numpy()
        upper = base + self._q.predict(rows[FEATURES]) + self.conformal_shift * self._scale(rows)
        p50 = np.exp(base)
        return pd.DataFrame({"energy_p50": p50, "energy_p90": np.maximum(np.exp(upper), p50)}, index=rows.index)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: Path) -> DriftGuard:
        model = joblib.load(path)
        if not isinstance(model, DriftGuard):
            raise TypeError(f"{path} does not contain a DriftGuard model.")
        return model


def latest_rows(feats: pd.DataFrame, as_of: pd.Timestamp, lookback_days: int = 7) -> pd.DataFrame:
    """Most recent feature row of every series observed in the ``lookback_days`` before ``as_of``."""
    recent = feats[(feats[C.DATE] <= as_of) & (feats[C.DATE] > as_of - pd.Timedelta(days=lookback_days))]
    return recent.sort_values(C.DATE).groupby([C.MODEL, C.LENGTH], observed=True).tail(1)


def rolling_predictions(feats: pd.DataFrame, start: pd.Timestamp, step_days: int = 28, **params) -> pd.DataFrame:
    """Out-of-sample bounds for every row after ``start``, refitting DriftGuard every ``step_days`` days.

    This mirrors production use: the model is retrained and recalibrated every four weeks and used in between. Each
    test row only ever sees a model trained on data whose targets ended before the row's date.
    """
    last_date = feats.loc[feats["target_mean"].notna(), C.DATE].max()
    parts = []
    for refit in pd.date_range(start, last_date, freq=f"{step_days}D"):
        model = DriftGuard(**params).fit(feats, refit)
        block = feats[
            (feats[C.DATE] > refit)
            & (feats[C.DATE] <= refit + pd.Timedelta(days=step_days))
            & feats["target_mean"].notna()
        ]
        if block.empty:
            continue
        block = block.copy()
        block["upper_driftguard"] = np.log(model.predict(block)["energy_p90"].to_numpy())
        block["upper_constant"] = block["log_e"] + model.naive_margin
        block["refit"] = refit
        parts.append(block)
    return pd.concat(parts, ignore_index=True)


def evaluate(preds: pd.DataFrame) -> pd.DataFrame:
    """Accuracy of point forecasts and upper bounds on out-of-sample rows from ``rolling_predictions``.

    Point forecasts are compared on the log scale (0.10 is roughly a 10% error). Upper bounds are compared on coverage
    (share of weeks where the real footprint stayed below the bound; the target is 90%) and on their average margin
    above the latest value (lower is better at equal coverage).
    """
    truth = preds["target_mean"].to_numpy()
    last = preds["log_e"].to_numpy()
    rows = []
    for name, guess in {"Last value (persistence)": last, "14-day average": preds["mean_14"].to_numpy()}.items():
        err = guess - truth
        rows.append(
            {
                "method": name,
                "kind": "point",
                "mae_log": float(np.mean(np.abs(err))),
                "median_abs_error_pct": float(np.median(np.abs(np.expm1(err))) * 100),
            }
        )
    for name, column in {"Constant safety margin": "upper_constant", "DriftGuard P90": "upper_driftguard"}.items():
        upper = preds[column].to_numpy()
        rows.append(
            {
                "method": name,
                "kind": "upper bound",
                "coverage_pct": float(np.mean(truth <= upper) * 100),
                "mean_margin_pct": float(np.mean(np.expm1(upper - last)) * 100),
                "median_margin_pct": float(np.median(np.expm1(upper - last)) * 100),
            }
        )
    report = pd.DataFrame(rows)
    report.attrs["n_test"] = len(preds)
    return report


def evaluate_by_volatility(preds: pd.DataFrame) -> pd.DataFrame:
    """Coverage and margin of each upper bound for stable, medium and volatile series (terciles of 30-day volatility).

    A constant margin over-protects stable models and under-protects volatile ones. A good risk model keeps coverage
    close to the target in every group.
    """
    test = preds.copy()
    truth = test["target_mean"].to_numpy()
    last = test["log_e"].to_numpy()
    volatility = test["std_30"].fillna(test["std_30"].median())
    test["group"] = pd.qcut(volatility, 3, labels=["Stable", "Medium", "Volatile"])
    test["cov_dg"] = truth <= test["upper_driftguard"].to_numpy()
    test["cov_c"] = truth <= test["upper_constant"].to_numpy()
    test["margin_dg"] = np.expm1(test["upper_driftguard"].to_numpy() - last) * 100
    test["margin_c"] = np.expm1(test["upper_constant"].to_numpy() - last) * 100
    out = test.groupby("group", observed=True).agg(
        coverage_driftguard=("cov_dg", "mean"),
        coverage_constant=("cov_c", "mean"),
        margin_driftguard=("margin_dg", "mean"),
        margin_constant=("margin_c", "mean"),
        rows=("cov_dg", "size"),
    )
    out[["coverage_driftguard", "coverage_constant"]] *= 100
    return out.reset_index()
