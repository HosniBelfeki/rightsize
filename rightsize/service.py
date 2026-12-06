"""Shared entry points used by the web app and the command-line interface."""

from __future__ import annotations

import logging

import pandas as pd

from rightsize import config as C
from rightsize import data as D
from rightsize import optimizer as O

log = logging.getLogger(__name__)


def risk_ratios(length: str) -> pd.Series | None:
    """DriftGuard's P90/P50 ratio per model for one answer length, from the pipeline output (None if absent)."""
    path = C.RESULTS_DIR / "risk_ratio.csv"
    if not path.exists():
        log.warning("%s not found: run `python -m rightsize.pipeline`; using a constant safety margin.", path.name)
        return None
    table = pd.read_csv(path)
    return table[table[C.LENGTH] == length].set_index(C.MODEL)["risk_ratio"]


def latest_candidates(length: str = C.DEFAULT_LENGTH, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every model in the latest snapshot for ``length``, scored and priced for the decision engine."""
    if length not in C.LENGTH_ORDER:
        raise ValueError(f"Unknown answer length {length!r}; choose from {C.LENGTH_ORDER}")
    df = df if df is not None else D.load_clean()
    return O.build_candidates(df, df[C.DATE].max(), length, risk_ratio=risk_ratios(length))
