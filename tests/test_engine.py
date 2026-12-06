from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from rightsize import backtest as B
from rightsize import config as C
from rightsize import data as D
from rightsize import forecast as F
from rightsize import optimizer as O
from rightsize import quality as Q
from rightsize import router as R


@pytest.fixture
def clean(raw_frame) -> pd.DataFrame:
    return D.clean(raw_frame)


@pytest.fixture
def cand(clean) -> pd.DataFrame:
    return O.build_candidates(clean, clean[C.DATE].max(), "Medium")


def test_task_quality_is_relative_and_imputed(clean):
    snap = D.snapshot(clean, clean[C.DATE].max(), "Medium")
    q = Q.task_quality(snap)
    assert np.isclose(q["rel_coding"].max(), 1.0)
    mid = q.set_index(C.MODEL).loc["Mid"]
    assert bool(mid["imp_writing"])  # IFBench was missing for "Mid"
    assert np.isfinite(mid["q_writing"])


def test_recommend_respects_floor_and_latency(cand):
    rec = O.recommend(cand, "coding", O.Constraints(quality_floor=0.9, max_ttft=30), "carbon")
    assert rec.baseline[C.MODEL] == "Big (high)"  # "Slow thinker" is better but too slow
    assert rec.choice[C.MODEL] == "Mid"  # 78 / 85 = 0.92 >= 0.9 and greenest
    assert rec.quality_retained >= 0.9
    assert 0 < rec.savings < 1
    assert (rec.ranked.loc[rec.ranked["feasible"], C.TTFT] <= 30).all()


def test_recommend_without_latency_cap_uses_slow_model_as_baseline(cand):
    rec = O.recommend(cand, "coding", O.Constraints(quality_floor=0.9, max_ttft=None), "carbon")
    assert rec.baseline[C.MODEL] == "Slow thinker"


def test_provider_filter(cand):
    rec = O.recommend(cand, "general", O.Constraints(quality_floor=0.5, max_ttft=None, companies=["Meta"]), "energy")
    assert rec.choice[C.COMPANY] == "Meta"


def test_impact_modes(cand):
    cand = cand.assign(energy_p90=cand["energy_p50"] * 1.5)
    assert (O.impact(cand, "energy", "robust") > O.impact(cand, "energy", "expected")).all()
    with pytest.raises(ValueError):
        O.impact(cand, "noise")


def test_team_plan_budget_and_shares(cand):
    mix = {"coding": 50, "general": 50}
    free = O.team_plan(cand, mix, None, O.Constraints(0.0, 30), "carbon", "expected")
    tight = O.team_plan(cand, mix, free.baseline_impact_per_request * 0.3, O.Constraints(0.0, 30), "carbon", "expected")
    assert tight.status == "optimal"
    assert tight.impact_per_request <= free.baseline_impact_per_request * 0.3 + 1e-9
    assert tight.quality <= free.quality + 1e-9
    shares = tight.allocation.groupby("task")["share"].sum()
    np.testing.assert_allclose(shares.to_numpy(), 1.0, atol=1e-6)


def test_pareto_front_is_monotonic():
    pts = pd.DataFrame({"impact": [1, 2, 3, 4, 2.5], "quality": [10, 20, 15, 30, 25]})
    front = O.pareto_front(pts)
    assert front["quality"].is_monotonic_increasing
    assert 3 not in set(front["impact"])


def test_driftguard_has_no_lookahead(clean):
    feats = F.build_features(clean)
    as_of = clean[C.DATE].min() + pd.Timedelta(days=90)
    guard = F.DriftGuard(calibration_days=21).fit(feats, as_of)
    assert guard.trained_until == as_of
    rows = F.latest_rows(feats, as_of)
    pred = guard.predict(rows)
    assert (pred["energy_p90"] >= pred["energy_p50"]).all()
    # The target of a training row must end before as_of.
    usable = feats[(feats[C.DATE] + pd.Timedelta(days=guard.horizon) <= as_of) & feats["y"].notna()]
    assert usable[C.DATE].max() <= as_of - pd.Timedelta(days=guard.horizon)


def test_backtest_runs_and_rightsize_saves(clean):
    cfg = B.BacktestConfig(warmup_days=60, tasks=("coding", "general"))
    weekly = B.run(clean, cfg)
    summary = B.summarise(weekly).set_index("policy")
    assert summary.loc["rightsize", "savings_pct"] > 0
    assert summary.loc["rightsize", "below_floor_pct"] == 0
    assert summary.loc["best", "savings_pct"] == pytest.approx(0)


@pytest.mark.parametrize(
    "prompt, task",
    [
        ("Debug this Python function, it throws an exception", "coding"),
        ("Write a polite email to reschedule the meeting", "writing"),
        ("Solve this equation and prove the result", "math"),
        ("Summarise the attached contract PDF", "long_context"),
        ("Rédiger une lettre de motivation", "writing"),
        ("hello there", "general"),
    ],
)
def test_router(prompt, task):
    assert R.route(prompt).task == task


def test_router_length_hints():
    assert R.route("Give me a brief answer").length == "Short"
    assert R.route("Write a detailed, comprehensive article about solar power").length == "Long"


def test_cautious_bound_is_above_robust(cand):
    assert (cand["energy_cautious"] >= cand["energy_p90"]).all()
    np.testing.assert_allclose(cand["energy_cv"], 0.3, rtol=1e-9)  # fixture: std = 30% of the mean


def test_cautious_mode_penalises_uncertain_estimates(cand):
    cand = cand.copy()
    # Make the greenest qualifying coding model ("Mid") very uncertain: the cautious mode should move away from it.
    mid = cand[C.MODEL] == "Mid"
    cand.loc[mid, "energy_cv"] = 3.0
    cand.loc[mid, "energy_cautious"] = cand.loc[mid, "energy_p90"] * (1 + O.Z90 * 3.0)
    expected = O.recommend(cand, "coding", O.Constraints(0.9, 30), "energy", "expected")
    cautious = O.recommend(cand, "coding", O.Constraints(0.9, 30), "energy", "cautious")
    assert expected.choice[C.MODEL] == "Mid"
    assert cautious.choice[C.MODEL] != "Mid"


def test_router_accuracy_on_held_out_set():
    report = R.evaluate(C.ROUTER_EVAL_DIR / "test.csv")
    assert report["n"] == 80
    assert report["accuracy"] >= 0.9  # regression guard; 0.975 when the keywords were frozen


def test_each_length_uses_its_own_latest_snapshot(clean):
    from rightsize import service

    # Make Short rows stop 30 days before the end, as Extra Long rows do in the real dataset.
    cutoff = clean[C.DATE].max() - pd.Timedelta(days=30)
    df = clean[~((clean[C.LENGTH] == "Short") & (clean[C.DATE] > cutoff))]
    assert service.latest_date(df, "Short") == cutoff
    assert not service.latest_candidates("Short", df).empty
    with pytest.raises(ValueError):
        service.latest_date(df, "Extra Long")
