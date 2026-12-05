from __future__ import annotations

import numpy as np
import pandas as pd

from rightsize import config as C
from rightsize import data as D


def test_to_number_handles_dataset_formats():
    series = pd.Series(["76%", "1,079", "−11", "--", "", "3.5", None])
    out = D.to_number(series)
    assert out.iloc[0] == 76
    assert out.iloc[1] == 1079
    assert out.iloc[2] == -11
    assert out.iloc[3:5].isna().all()
    assert out.iloc[5] == 3.5
    assert np.isnan(out.iloc[6])


def test_context_window_parsing():
    assert D.parse_context_window("128k") == 128
    assert D.parse_context_window("1m") == 1000
    assert np.isnan(D.parse_context_window(None))


def test_split_effort():
    assert D.split_effort("GPT-5 mini (high)") == ("GPT-5 mini", "high")
    assert D.split_effort("Grok 3 mini Reasoning (low) Fast") == ("Grok 3 mini Fast", "low")
    assert D.split_effort("Claude 4.5 Sonnet") == ("Claude 4.5 Sonnet", None)


def test_clean_removes_duplicates_and_aliases(raw_frame):
    df = D.clean(raw_frame)
    assert not df.duplicated([C.DATE, C.MODEL, C.LENGTH]).any()
    assert "Gemini 2.5 Pro (AI_Studio)" not in set(df[C.MODEL])
    assert "Chatbot Arena" not in df.columns  # empty column dropped
    assert pd.api.types.is_datetime64_any_dtype(df[C.DATE])
    assert df[C.TPS].max() == 1079


def test_impact_factors_reproduce_dataset(raw_frame):
    df = D.clean(raw_frame)
    np.testing.assert_allclose(df[C.ENERGY] * df["carbon_per_wh"], df[C.CARBON], rtol=1e-9)
    np.testing.assert_allclose(df[C.ENERGY] * df["water_per_wh"], df[C.WATER], rtol=1e-9)


def test_frozen_period_detection(raw_frame):
    df = D.clean(raw_frame)
    assert not df["is_frozen"].any()
    # Freeze the last 30 days: copy the values of the day before.
    frozen_start = df[C.DATE].max() - pd.Timedelta(days=29)
    pivot = df[df[C.DATE] == frozen_start - pd.Timedelta(days=1)].set_index([C.MODEL, C.LENGTH])[C.ENERGY]
    mask = df[C.DATE] >= frozen_start
    df.loc[mask, C.ENERGY] = [pivot[(m, length)] for m, length in zip(df.loc[mask, C.MODEL], df.loc[mask, C.LENGTH])]
    assert D.detect_frozen_start(df) == frozen_start


def test_snapshot_uses_no_future_rows(raw_frame):
    df = D.clean(raw_frame)
    date = pd.Timestamp("2025-10-01")
    snap = D.snapshot(df, date, "Medium")
    assert (snap[C.DATE] <= date).all()
    assert snap[C.MODEL].is_unique
