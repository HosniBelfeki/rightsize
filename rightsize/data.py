"""Load and clean ``master_environmental_dataset.csv``.

The raw file mixes several text encodings for numbers: percentages ("76%"), thousands separators ("1,079"), a Unicode
minus sign ("−11") and "--" for missing values. It also contains a few hundred duplicate rows and two spellings of
the same model. This module turns it into a typed, de-duplicated table with a few derived columns.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from rightsize import config as C

log = logging.getLogger(__name__)

# Spelling variants of the same deployment.
MODEL_ALIASES = {"Gemini 2.5 Pro (AI_Studio)": "Gemini 2.5 Pro (AI Studio)"}

_EFFORT_RE = re.compile(r"(?:Reasoning\s+)?\((minimal|low|medium|high)\)", re.IGNORECASE)
_REASONING_HINTS = ("Reasoning", "Thinking", " R1", "o1", "o3", "o4", "GPT-5", "Kimi K2", "Speciale")


def to_number(series: pd.Series) -> pd.Series:
    """Convert a column of numbers written as text into floats; unparsable values become NaN."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    text = (
        series.astype("string")
        .str.strip()
        .str.replace("−", "-", regex=False)
        .str.replace(",", "", regex=False)
        .str.replace("%", "", regex=False)
        .replace({"--": pd.NA, "": pd.NA, "nan": pd.NA})
    )
    return pd.to_numeric(text, errors="coerce").astype(float)


def parse_context_window(value: object) -> float:
    """Return a context window in thousands of tokens ("128k" -> 128, "1m" -> 1000)."""
    if not isinstance(value, str):
        return np.nan
    text = value.strip().lower()
    try:
        if text.endswith("m"):
            return float(text[:-1]) * 1000.0
        if text.endswith("k"):
            return float(text[:-1])
        return float(text) / 1000.0
    except ValueError:
        return np.nan


def split_effort(model: str) -> tuple[str, str | None]:
    """Split "GPT-5 mini (high)" into ("GPT-5 mini", "high"). Models without an effort level return None."""
    match = _EFFORT_RE.search(model)
    if not match:
        return model, None
    base = (model[: match.start()] + model[match.end() :]).strip()
    base = re.sub(r"\s{2,}", " ", base)
    return base, match.group(1).lower()


def is_reasoning_model(model: str) -> bool:
    """Heuristic flag for models that spend tokens on a thinking phase before answering."""
    base, effort = split_effort(model)
    if effort is not None and effort != "minimal":
        return True
    return any(hint in f" {model}" for hint in _REASONING_HINTS) and effort != "minimal"


def load_raw(path: Path | None = None) -> pd.DataFrame:
    """Read the raw dataset from CSV or Parquet. Prefers the CSV if both exist."""
    candidates = [path] if path else [C.RAW_CSV, C.RAW_PARQUET]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            candidate = Path(candidate)
            log.info("Reading %s", candidate)
            if candidate.suffix == ".parquet":
                return pd.read_parquet(candidate)
            return pd.read_csv(candidate, low_memory=False, encoding="utf-8")
    raise FileNotFoundError(
        "Dataset not found. Place master_environmental_dataset.csv (or the .parquet copy) in the data/ folder."
    )


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a typed, de-duplicated copy of the raw dataset with derived columns."""
    missing = [c for c in (C.DATE, C.MODEL, C.LENGTH, C.ENERGY) if c not in raw.columns]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")

    df = raw.copy()
    df[C.DATE] = pd.to_datetime(df[C.DATE], format="%m/%d/%Y", errors="coerce")
    bad_dates = int(df[C.DATE].isna().sum())
    if bad_dates:
        log.warning("Dropping %d rows with an unreadable date", bad_dates)
        df = df.dropna(subset=[C.DATE])

    df[C.MODEL] = df[C.MODEL].replace(MODEL_ALIASES)
    text_columns = set(C.ID_COLUMNS)
    df = pd.DataFrame({c: (df[c] if c in text_columns else to_number(df[c])) for c in df.columns})

    # "Chatbot Arena" is empty throughout the file.
    df = df.drop(columns=[c for c in df.columns if df[c].isna().all()])

    before = len(df)
    df = df.sort_values([C.DATE, C.MODEL, C.LENGTH]).drop_duplicates([C.DATE, C.MODEL, C.LENGTH], keep="last")
    log.info("Removed %d duplicate (date, model, length) rows", before - len(df))

    df = df[df[C.ENERGY].notna() & (df[C.ENERGY] > 0)]

    efforts = df[C.MODEL].map(split_effort)
    derived = pd.DataFrame(
        {
            "base_model": efforts.map(lambda pair: pair[0]),
            "effort": efforts.map(lambda pair: pair[1]),
            "is_reasoning": df[C.MODEL].map(is_reasoning_model).astype(bool),
            "context_k": df[C.CONTEXT].map(parse_context_window),
            "size_rank": df[C.SIZE].map(C.SIZE_ORDER).astype(float),
            # Conversion factors from energy to the other impacts, as used by the dataset's methodology.
            "carbon_per_wh": df[C.CIF],
            "water_per_wh": df[C.WUE_SITE] / df[C.PUE] + df[C.WUE_SOURCE],
        },
        index=df.index,
    )
    df = pd.concat([df, derived], axis=1).reset_index(drop=True)
    frozen_from = detect_frozen_start(df)
    df["is_frozen"] = df[C.DATE] >= frozen_from if frozen_from is not None else False
    if frozen_from is not None:
        log.warning("Values stop changing from %s: later snapshots are flagged is_frozen=True", frozen_from.date())
    return df


def detect_frozen_start(df: pd.DataFrame, threshold: float = 0.2, min_days: int = 14) -> pd.Timestamp | None:
    """Return the first date after which per-query energy no longer changes between snapshots.

    For every date, measures the share of (model, length) series whose energy differs from their previous
    observation (about 100% on a normal day). A date counts as fresh when that share reaches ``threshold`` and at least
    30% of the snapshots within a week on either side are fresh too, so a one-off correction inside a frozen stretch is
    ignored. The frozen period starts after the last fresh date, provided it lasts at least ``min_days`` days.
    """
    ordered = df.sort_values(C.DATE)
    changed = ordered.groupby([C.MODEL, C.LENGTH])[C.ENERGY].diff().abs() > 1e-9
    first = ordered.groupby([C.MODEL, C.LENGTH]).cumcount() == 0
    share = changed[~first].groupby(ordered.loc[~first, C.DATE]).mean().sort_index()
    if share.empty:
        return None
    raw_active = (share >= threshold).astype(float)
    support = raw_active.rolling(15, center=True, min_periods=1).mean()
    active = share[(raw_active > 0) & (support >= 0.3)]
    if active.empty:
        return None
    last_active = active.index.max()
    later = share.index[share.index > last_active]
    if later.empty or (share.index.max() - later.min()).days < min_days:
        return None
    return pd.Timestamp(later.min())


def live_end(df: pd.DataFrame) -> pd.Timestamp:
    """Last snapshot date that still carries fresh (non-frozen) measurements."""
    live = df.loc[~df["is_frozen"], C.DATE]
    return pd.Timestamp(live.max())


def load_clean(path: Path | None = None, use_cache: bool = True) -> pd.DataFrame:
    """Load the cleaned table, building and caching it on first use."""
    if use_cache and path is None and C.PROCESSED.exists():
        return pd.read_parquet(C.PROCESSED)
    df = clean(load_raw(path))
    if path is None:
        C.PROCESSED.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(C.PROCESSED, index=False)
    return df


def snapshot(df: pd.DataFrame, date: pd.Timestamp, length: str, lookback_days: int = 7) -> pd.DataFrame:
    """Latest row per model for one output length, using only data on or before ``date``.

    Models with no observation in the last ``lookback_days`` days are treated as unavailable.
    """
    window = df[
        (df[C.LENGTH] == length) & (df[C.DATE] <= date) & (df[C.DATE] > date - pd.Timedelta(days=lookback_days))
    ]
    return window.sort_values(C.DATE).groupby(C.MODEL, as_index=False).tail(1).reset_index(drop=True)
