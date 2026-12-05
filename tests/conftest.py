from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rightsize import config as C  # noqa: E402


def _row(date: str, model: str, company: str, length: str, energy: float, ttft: float, scores: dict[str, str]) -> dict:
    row = {
        C.DATE: date,
        C.MODEL: model,
        C.API_ID: model.lower().replace(" ", "-"),
        C.COMPANY: company,
        C.SIZE: "Large",
        C.HARDWARE: "DGX H200/H100",
        C.HOST: "Azure",
        C.LENGTH: length,
        C.TOKENS: C.LENGTH_TOKENS[length],
        C.CONTEXT: "128k",
        C.ENERGY: energy,
        C.ENERGY_STD: energy * 0.3,
        C.TTFT: ttft,
        C.TPS: "1,079" if model == "Fast" else "100",
        C.PUE: 1.12,
        C.CIF: 0.35,
        C.WUE_SITE: 0.3,
        C.WUE_SOURCE: 3.142,
        "Chatbot Arena": "--",
    }
    row[C.CARBON] = energy * 0.35
    row[C.WATER] = energy * (0.3 / 1.12 + 3.142)
    row.update(scores)
    return row


@pytest.fixture
def raw_frame() -> pd.DataFrame:
    """A small raw table that reproduces the quirks of the real file."""
    rng = np.random.default_rng(0)
    models = [
        (
            "Big (high)",
            "OpenAI",
            20.0,
            25.0,
            {
                "Artificial Analysis Intelligence Index": "60",
                "LiveCodeBench (Coding)": "85%",
                "IFBench (Instruction Following)": "70%",
            },
        ),
        (
            "Big (low)",
            "OpenAI",
            5.0,
            5.0,
            {
                "Artificial Analysis Intelligence Index": "55",
                "LiveCodeBench (Coding)": "80%",
                "IFBench (Instruction Following)": "66%",
            },
        ),
        (
            "Mid",
            "Google",
            2.0,
            2.0,
            {
                "Artificial Analysis Intelligence Index": "50",
                "LiveCodeBench (Coding)": "78%",
                "IFBench (Instruction Following)": "--",
            },
        ),
        (
            "Small",
            "Meta",
            0.5,
            0.5,
            {
                "Artificial Analysis Intelligence Index": "30",
                "LiveCodeBench (Coding)": "40%",
                "IFBench (Instruction Following)": "40%",
            },
        ),
        (
            "Fast",
            "Meta",
            1.0,
            0.4,
            {
                "Artificial Analysis Intelligence Index": "35",
                "LiveCodeBench (Coding)": "50%",
                "IFBench (Instruction Following)": "45%",
            },
        ),
        (
            "Slow thinker",
            "Anthropic",
            8.0,
            90.0,
            {
                "Artificial Analysis Intelligence Index": "62",
                "LiveCodeBench (Coding)": "88%",
                "IFBench (Instruction Following)": "72%",
            },
        ),
    ]
    rows = []
    for day in pd.date_range("2025-09-10", periods=120, freq="D"):
        date = f"{day.month}/{day.day}/{day.year}"
        for name, company, energy, ttft, scores in models:
            for length in ("Short", "Medium"):
                factor = 0.5 if length == "Short" else 1.0
                noise = float(np.exp(rng.normal(0, 0.05)))
                rows.append(_row(date, name, company, length, energy * factor * noise, ttft, scores))
    frame = pd.DataFrame(rows)
    frame = pd.concat([frame, frame.iloc[:3]], ignore_index=True)  # duplicates, as in the real file
    frame.loc[0, C.MODEL] = "Gemini 2.5 Pro (AI_Studio)"
    return frame
