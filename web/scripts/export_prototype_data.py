"""PROTOTYPE: dump a static JSON snapshot of the engine's outputs for the React UI prototype.

Run from the repo root:  .venv/bin/python web/scripts/export_prototype_data.py
Writes web/src/data/snapshot.json. Answer length is fixed to Medium; the UI recomputes floors/latency client-side.
"""

from __future__ import annotations

import json
import math

import pandas as pd

from rightsize import config as C
from rightsize import data as D
from rightsize import ecolabel as E
from rightsize import optimizer as O
from rightsize import router as R
from rightsize import service

OUT = C.ROOT / "web" / "src" / "data" / "snapshot.json"


def num(x, nd=5):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, nd)


def main() -> None:
    df = D.load_clean()
    cand = service.latest_candidates("Medium", df)
    snapshot_date = str(df[C.DATE].max().date())

    models = []
    for _, r in cand.iterrows():
        row = {
            "model": r[C.MODEL],
            "provider": r[C.COMPANY],
            "size": r.get(C.SIZE),
            "ttft": num(r[C.TTFT], 2),
            "tps": num(r.get(C.TPS), 1),
            "cv": num(r["energy_cv"], 3),
            "impact": {},
            "quality": {},
            "imputed": {},
        }
        for metric in C.IMPACTS:
            row["impact"][metric] = {mode: num(O.impact(cand.loc[[_]], metric, mode).iloc[0]) for mode in O.MODES}
        for task in C.TASKS:
            row["quality"][task] = num(r[f"q_{task}"], 2)
            row["imputed"][task] = bool(r[f"imp_{task}"]) if pd.notna(r[f"imp_{task}"]) else False
        models.append(row)

    labels = {}
    for task in C.TASKS:
        lab = E.eco_labels(cand, task, "robust", C.DEFAULT_QUALITY_FLOOR)
        labels[task] = {m: {"label": l, "score": num(s, 1)} for m, l, s in zip(lab[C.MODEL], lab["label"], lab["eco_score"])}

    summary = pd.read_csv(C.RESULTS_DIR / "backtest_summary.csv").to_dict(orient="records")
    weekly = pd.read_parquet(C.RESULTS_DIR / "backtest_weekly.parquet")
    weekly = weekly[weekly["available"]]
    agg = (
        weekly.groupby(["date", "policy"])
        .agg(realized=("realized", "mean"), baseline=("baseline_realized", "mean"))
        .reset_index()
    )
    agg["savings"] = 1 - agg["realized"] / agg["baseline"]
    series = {}
    for policy, g in agg.groupby("policy"):
        series[policy] = [{"date": str(d.date()), "savings": num(s, 4)} for d, s in zip(g["date"], g["savings"])]

    prompts = pd.read_csv(C.ROUTER_EVAL_DIR / "test.csv")
    samples = []
    for _, p in prompts.groupby("task").head(2).iterrows():
        d = R.route(p["prompt"])
        samples.append(
            {
                "prompt": p["prompt"],
                "lang": p["lang"],
                "task": d.task,
                "confidence": num(d.confidence, 2),
                "length": d.length,
                "difficulty": d.difficulty,
                "matches": [w for ws in d.matches.values() for w in ws],
            }
        )

    payload = {
        "snapshot_date": snapshot_date,
        "length": "Medium",
        "tasks": [{"key": t.key, "label": t.label, "description": t.description, "benchmarks": list(t.benchmarks)} for t in C.TASKS.values()],
        "metrics": {k: {"unit": v["unit"], "label": v["label"]} for k, v in C.IMPACTS.items()},
        "modes": O.MODE_LABELS,
        "difficulty_floor": C.DIFFICULTY_FLOOR,
        "models": models,
        "eco_labels": labels,
        "backtest": {"summary": summary, "weekly": series},
        "router_samples": samples,
        "router": {
            "keywords": R.KEYWORDS,
            "patterns": [list(p) for p in R.PATTERNS],
            "hard_hints": R.HARD_HINTS,
            "easy_hints": R.EASY_HINTS,
            "hard_tasks": sorted(R.HARD_TASKS),
            "long_hints": list(R.LONG_HINTS),
            "short_hints": list(R.SHORT_HINTS),
            "min_score": R.MIN_SCORE,
        },
    }
    OUT.write_text(json.dumps(payload, indent=1, default=str))
    print(f"wrote {OUT} ({len(models)} models, {len(samples)} samples)")


if __name__ == "__main__":
    main()
