from __future__ import annotations

import json

import pytest

from rightsize import cli
from rightsize import config as C

needs_data = pytest.mark.skipif(not (C.RAW_CSV.exists() or C.RAW_PARQUET.exists()), reason="needs the dataset in data/")


def run(capsys, *argv: str) -> tuple[int, str]:
    code = cli.main(list(argv))
    return code, capsys.readouterr().out


def test_tasks_lists_every_task(capsys):
    code, out = run(capsys, "tasks", "--json")
    assert code == 0
    assert {row["task"] for row in json.loads(out)} == set(C.TASKS)


@needs_data
def test_recommend_json(capsys):
    code, out = run(capsys, "recommend", "--task", "coding", "--floor", "0.9", "--json")
    assert code == 0
    payload = json.loads(out)
    assert payload["task"] == "coding"
    assert payload["quality_kept_pct"] >= 90
    assert 0 <= payload["savings_pct"] <= 100
    assert all(o["quality_vs_best_pct"] >= 90 for o in payload["options"])


@needs_data
def test_route_detects_task(capsys):
    code, out = run(capsys, "route", "Debug this Python function, it raises a KeyError", "--json")
    assert code == 0
    assert json.loads(out)["detected_task"] == "coding"


@needs_data
def test_plan_respects_budget(capsys):
    code, out = run(capsys, "plan", "--mix", "coding=50,general=50", "--budget", "0.5", "--json")
    assert code == 0
    payload = json.loads(out)
    assert payload["impact_per_request"] <= payload["baseline_impact_per_request"] * 0.5 + 1e-6
    shares = {}
    for row in payload["allocation"]:
        shares[row["task"]] = shares.get(row["task"], 0) + row["share_pct"]
    assert all(abs(v - 100) < 0.5 for v in shares.values())


def test_invalid_arguments(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["recommend", "--task", "unknown"])
    assert exc.value.code == 2
    assert cli.main(["recommend", "--task", "coding", "--floor", "1.5"]) == 2
    with pytest.raises(SystemExit):
        cli.main(["plan", "--mix", "coding=abc"])


def test_serve_refuses_unsafe_settings(monkeypatch):
    monkeypatch.delenv("RIGHTSIZE_PROXY_TOKEN", raising=False)
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    # Listening beyond this computer needs an access token; forward mode needs an upstream key.
    assert cli.main(["serve", "--host", "0.0.0.0", "--env-file", "no-such.env"]) == 2
    assert cli.main(["serve", "--mode", "forward", "--env-file", "no-such.env"]) == 2


def test_env_file_parsing(tmp_path):
    from rightsize import envfile

    text = (
        "# comment\n"
        "AI_GATEWAY_API_KEY = abc123\n"
        "export RIGHTSIZE_METRIC='water'\n"
        'RIGHTSIZE_PROXY_TOKEN="tok en"\n'
        "RIGHTSIZE_MAX_TTFT=10 # inline comment\n"
        "not a line\n"
        "1BAD=x\n"
    )
    assert envfile.parse(text) == {
        "AI_GATEWAY_API_KEY": "abc123",
        "RIGHTSIZE_METRIC": "water",
        "RIGHTSIZE_PROXY_TOKEN": "tok en",
        "RIGHTSIZE_MAX_TTFT": "10",
    }
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    environ = {"RIGHTSIZE_METRIC": "energy"}
    loaded = envfile.load(path, environ)
    assert environ["RIGHTSIZE_METRIC"] == "energy"  # existing variables win
    assert environ["AI_GATEWAY_API_KEY"] == "abc123"
    assert "RIGHTSIZE_METRIC" not in loaded
    assert envfile.load(tmp_path / "missing.env", {}) == []
