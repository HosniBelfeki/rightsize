"""Eco-label, difficulty-aware routing, short-answer lever and the downloadable footprint report."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest

from rightsize import config as C
from rightsize import data as D
from rightsize import ecolabel as E
from rightsize import optimizer as O
from rightsize import report as RP
from rightsize import router as R


@pytest.fixture
def clean(raw_frame) -> pd.DataFrame:
    return D.clean(raw_frame)


@pytest.fixture
def cand(clean) -> pd.DataFrame:
    return O.build_candidates(clean, clean[C.DATE].max(), "Medium")


# ----------------------------------------------------------------------------------------------- eco-label (DEA)
def test_dea_single_input_matches_ratio():
    # One input and one output: CCR efficiency is the output/input ratio relative to the best unit.
    x = np.array([[1.0], [2.0], [4.0]])
    y = np.array([10.0, 10.0, 10.0])
    eff, cross = E.dea_scores(x, y)
    np.testing.assert_allclose(eff, [1.0, 0.5, 0.25], atol=1e-6)
    np.testing.assert_allclose(cross, [1.0, 0.5, 0.25], atol=1e-6)


def test_dea_dominated_unit_scores_lower():
    x = np.array([[1.0, 1.0], [2.0, 2.0], [1.0, 3.0]])
    y = np.array([5.0, 5.0, 5.0])
    eff, cross = E.dea_scores(x, y)
    assert eff[0] == pytest.approx(1.0, abs=1e-6)
    assert eff[1] < eff[0] and cross[1] < cross[0]
    assert ((cross > 0) & (cross <= 1 + 1e-9)).all()


def test_grade_splits_models_into_fifths():
    labels = E.grade(pd.Series(np.linspace(100, 1, 10)))
    assert labels.tolist() == ["A", "A", "B", "B", "C", "C", "D", "D", "E", "E"]


def test_eco_labels_on_candidates(cand):
    eco = E.eco_labels(cand, "coding", quality_floor=0.0)  # grade every model to test the DEA ranking itself
    assert set(eco["label"]) <= set(E.LABELS)
    assert eco["eco_score"].is_monotonic_decreasing
    assert eco.iloc[0]["label"] == "A" and eco.iloc[-1]["label"] == "E"
    by_model = eco.set_index(C.MODEL)
    # "Mid" (78 points for 2 Wh) is far more eco-efficient than "Big (high)" (85 points for 20 Wh).
    assert by_model.loc["Mid", "eco_score"] > by_model.loc["Big (high)", "eco_score"]
    with pytest.raises(ValueError):
        E.eco_labels(cand, "poetry")


# ------------------------------------------------------------------------------------------ difficulty routing
@pytest.mark.parametrize(
    "prompt, difficulty",
    [
        ("What is the capital of Australia?", "easy"),
        ("Qui a écrit Les Misérables ?", "easy"),
        ("Translate this sentence into French", "easy"),
        ("Prove that the square root of 2 is irrational, step by step", "hard"),
        ("Design a system architecture for payments and explain the trade-offs", "hard"),
        ("Démontrer ce théorème étape par étape", "hard"),
        ("Write a Python function that parses a CSV file and returns the five largest rows", "medium"),
    ],
)
def test_difficulty(prompt, difficulty):
    assert R.route(prompt).difficulty == difficulty


def test_long_requests_are_hard_and_hard_tasks_are_never_easy():
    assert R.route("word " * 300).difficulty == "hard"
    # A short maths question has an easy signal ("quick") but stays at least medium.
    decision = R.route("quick question: solve this equation")
    assert decision.task == "math"
    assert decision.difficulty == "medium"


def test_quality_floor_follows_difficulty():
    assert R.route("What is the capital of Peru?").quality_floor == C.DIFFICULTY_FLOOR["easy"] == 0.80
    assert R.route("Prove this theorem step by step").quality_floor == C.DIFFICULTY_FLOOR["hard"] == 0.95


def test_easy_floor_never_costs_more(cand):
    easy = O.recommend(cand, "coding", O.Constraints(C.DIFFICULTY_FLOOR["easy"], 30), "carbon")
    hard = O.recommend(cand, "coding", O.Constraints(C.DIFFICULTY_FLOOR["hard"], 30), "carbon")
    assert easy.choice["impact"] <= hard.choice["impact"]
    assert hard.quality_retained >= 0.95


def test_french_summaries_follow_the_evaluated_router():
    # Summaries are routed to long documents by the router evaluated on the held-out prompt set.
    assert R.route("Résume ce rapport de 80 pages en une page").task == "long_context"
    assert R.route("Reformule ce message pour qu'il soit plus court").task == "writing"


# -------------------------------------------------------------------------------------------- short answers
def test_length_profile_and_short_saving(clean):
    profile = O.length_profile(clean, "Mid", clean[C.DATE].max(), "carbon")
    assert profile[C.LENGTH].tolist() == ["Short", "Medium"]
    assert profile["impact"].is_monotonic_increasing
    saving = O.shorter_answer_saving(profile, "Medium")
    assert saving == pytest.approx(0.5, abs=0.1)  # the fixture's Short rows use half the energy
    assert O.shorter_answer_saving(profile, "Long") is None
    assert O.length_profile(clean, "No such model", clean[C.DATE].max()).empty


# -------------------------------------------------------------------------------------------------- report
@pytest.fixture
def team(cand):
    mix = {"coding": 60, "general": 40}
    cons = O.Constraints(0.0, 30)
    free = O.team_plan(cand, mix, None, cons, "carbon", "expected")
    plan = O.team_plan(cand, mix, free.baseline_impact_per_request * 0.5, cons, "carbon", "expected")
    report = RP.build_team_report(
        cand, mix, plan, 100_000, cons, "carbon", "expected", {"Budget": "50%"}, {"car_t_per_year": 4.6}
    )
    return plan, report


def test_report_matches_plan(team):
    plan, report = team
    summary = report.summary.set_index("metric")
    assert set(summary.index) == {"carbon", "energy", "water"}
    assert summary.loc["carbon", "saving_pct"] == pytest.approx(plan.savings * 100, abs=1e-6)
    assert summary.loc["carbon", "plan_per_month"] == pytest.approx(plan.impact_per_request * 100_000, rel=1e-9)
    assert report.allocation["requests_per_month"].sum() == pytest.approx(100_000, abs=2)
    assert (summary["saved_per_year"] >= 0).all()


def test_report_csv_and_pdf(team):
    _, report = team
    text = RP.to_csv(report).decode("utf-8-sig")
    assert text.startswith("# RightSize team footprint report")
    table = pd.read_csv(io.StringIO(text), comment="#")
    assert "TOTAL (plan)" in set(table["task"])
    assert {"carbon_per_month_gCO2e", "energy_per_month_Wh", "water_per_month_mL"} <= set(table.columns)
    pdf = RP.to_pdf(report)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


def test_difficulty_is_measured_on_the_held_out_set():
    report = R.evaluate(C.ROUTER_EVAL_DIR / "test.csv")["difficulty"]
    # Values when the estimator was first measured (untuned): 57.5% exact, 100% within one level.
    assert report["accuracy"] >= 0.5
    assert report["within_one_level"] >= 0.95
    assert report["hard_rated_easy"] == 0  # the costly mistake: a hard request served at the easy floor


def test_eco_label_only_grades_models_above_the_floor(cand):
    eco = E.eco_labels(cand, "coding", quality_floor=0.9).set_index(C.MODEL)
    # Fixture coding scores: Slow thinker 88 (best), Big (high) 85, Big (low) 80, Mid 78, Fast 50, Small 40.
    assert eco.loc["Small", "label"] == E.BELOW_FLOOR and pd.isna(eco.loc["Small", "eco_score"])
    assert eco.loc["Mid", "label"] == E.BELOW_FLOOR  # 78 / 88 < 0.9
    graded = eco[eco["label"] != E.BELOW_FLOOR]
    assert set(graded.index) == {"Slow thinker", "Big (high)", "Big (low)"}
    assert (graded["quality_vs_best"] >= 0.9).all()
    assert "A" in set(graded["label"])


def test_eco_label_supports_every_planning_mode(cand):
    for mode in O.MODES:
        assert not E.eco_labels(cand, "general", mode, 0.5).empty
    with pytest.raises(ValueError):
        E.eco_labels(cand, "general", "optimistic")


def test_grade_starts_at_a_for_small_groups():
    assert E.grade(pd.Series([90.0, 40.0])).tolist() == ["A", "C"]
    assert E.grade(pd.Series([50.0])).tolist() == ["A"]
