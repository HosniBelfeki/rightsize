"""End-to-end pipeline: clean the data, evaluate the models, run the backtest and export everything the app needs.

Usage::

    python -m rightsize.pipeline            # full run (about 3 to 5 minutes)
    python -m rightsize.pipeline --quick    # skip the sensitivity analysis
"""

from __future__ import annotations

import argparse
import json
import logging
import platform
import sys
import time
import warnings

import pandas as pd

from rightsize import __version__
from rightsize import backtest as B
from rightsize import config as C
from rightsize import data as D
from rightsize import forecast as F
from rightsize import quality as Q
from rightsize import router as R

log = logging.getLogger("rightsize.pipeline")


def _write_json(name: str, payload: dict) -> None:
    path = C.RESULTS_DIR / name
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    log.info("Wrote %s", path.relative_to(C.ROOT))


def _write_csv(name: str, frame: pd.DataFrame) -> None:
    path = C.RESULTS_DIR / name
    frame.to_csv(path, index=False)
    log.info("Wrote %s", path.relative_to(C.ROOT))


def ensure_raw_parquet() -> None:
    """Keep a compressed Parquet copy of the raw CSV so the repository stays small (75 MB CSV vs a few MB)."""
    if C.RAW_CSV.exists() and not C.RAW_PARQUET.exists():
        raw = pd.read_csv(C.RAW_CSV, low_memory=False, dtype=str, encoding="utf-8")
        raw.to_parquet(C.RAW_PARQUET, index=False, compression="zstd")
        log.info("Saved compressed copy %s", C.RAW_PARQUET.relative_to(C.ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="skip the sensitivity analysis")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    warnings.filterwarnings("ignore", category=UserWarning)
    started = time.time()
    C.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    C.MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Data
    ensure_raw_parquet()
    raw = D.load_raw()
    df = D.clean(raw)
    C.PROCESSED.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(C.PROCESSED, index=False)
    live = df[~df["is_frozen"]]
    live_end = D.live_end(df)
    frozen_from = D.detect_frozen_start(df)
    latest = df[C.DATE].max()
    _write_json(
        "data_quality.json",
        {
            "raw_rows": len(raw),
            "raw_columns": raw.shape[1],
            "clean_rows": len(df),
            "duplicates_removed": int(raw.duplicated([C.DATE, C.MODEL, C.LENGTH]).sum()),
            "models": int(df[C.MODEL].nunique()),
            "models_latest_snapshot": int(df.loc[df[C.DATE] == latest, C.MODEL].nunique()),
            "first_date": df[C.DATE].min().date(),
            "latest_date": latest.date(),
            "frozen_from": frozen_from.date() if frozen_from is not None else None,
            "live_end": live_end.date(),
            "live_rows": len(live),
            "frozen_rows": int(df["is_frozen"].sum()),
        },
    )

    # 2. Quality imputation model
    snap = D.snapshot(df, live_end, C.DEFAULT_LENGTH)
    report = Q.evaluate_imputation(snap)
    _write_json(
        "imputation.json",
        {
            "snapshot": live_end.date(),
            "mae_imputer_points": report.mae_imputer,
            "mae_column_mean_points": report.mae_column_mean,
            "error_reduction_pct": report.improvement * 100,
            "held_out_cells": report.n_cells,
        },
    )

    # 2b. Router accuracy: the test set was never used to tune the keywords; the dev set was.
    _write_json(
        "router_eval.json",
        {split: R.evaluate(C.ROUTER_EVAL_DIR / f"{split}.csv") for split in ("test", "dev")},
    )

    # 3. DriftGuard: time-based hold-out evaluation, then a final model trained on all live data
    feats = F.build_features(live)
    split = pd.Timestamp("2026-01-15")
    preds = F.rolling_predictions(feats, split, step_days=28)
    _write_csv("forecast_eval.csv", F.evaluate(preds))
    _write_csv("forecast_volatility.csv", F.evaluate_by_volatility(preds))

    guard = F.DriftGuard().fit(feats, live_end + pd.Timedelta(days=1))
    guard.save(C.MODELS_DIR / "driftguard.joblib")
    rows = F.latest_rows(feats, live_end)
    pred = guard.predict(rows)
    risk = pd.DataFrame(
        {
            C.MODEL: rows[C.MODEL].to_numpy(),
            C.LENGTH: rows[C.LENGTH].to_numpy(),
            "risk_ratio": (pred["energy_p90"] / pred["energy_p50"]).to_numpy(),
        }
    )
    _write_csv("risk_ratio.csv", risk)

    # 4. Walk-forward backtest
    weekly = B.run(live, B.BacktestConfig(), feats)
    weekly.to_parquet(C.RESULTS_DIR / "backtest_weekly.parquet", index=False)
    _write_csv("backtest_summary.csv", B.summarise(weekly))
    _write_csv("backtest_regret.csv", B.regret(weekly))

    if not args.quick:
        rows_sens = []
        scenarios = [
            {"quality_floor": 0.80},
            {"quality_floor": 0.95},
            {"max_ttft": None},
            {"max_ttft": 10.0},
            {"metric": "water"},
            {"metric": "energy"},
            {"length": "Long"},
        ]
        for scenario in scenarios:
            cfg = B.BacktestConfig(**scenario)
            summary = B.summarise(B.run(live, cfg, feats), cfg.quality_floor)
            for _, r in summary.iterrows():
                rows_sens.append({"scenario": json.dumps(scenario), **r.to_dict()})
        _write_csv("backtest_sensitivity.csv", pd.DataFrame(rows_sens))

    _write_json(
        "metadata.json",
        {
            "rightsize_version": __version__,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "pandas": pd.__version__,
            "generated_at": pd.Timestamp.now().isoformat(timespec="seconds"),
            "runtime_seconds": round(time.time() - started, 1),
            "driftguard_trained_until": guard.trained_until.date(),
            "backtest_split_for_forecast_eval": split.date(),
        },
    )
    log.info("Pipeline finished in %.0f s", time.time() - started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
