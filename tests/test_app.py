"""Smoke test: the Streamlit app renders every tab without raising."""

from __future__ import annotations

from pathlib import Path

import pytest

from rightsize import config as C

APP = Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py"


@pytest.mark.skipif(
    not ((C.RAW_CSV.exists() or C.RAW_PARQUET.exists()) and (C.RESULTS_DIR / "backtest_summary.csv").exists()),
    reason="needs the dataset and the pipeline results",
)
def test_app_renders():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.tabs) == 5
    assert any("RightSize" in m.value for m in at.markdown)
    # Change the task and the metric, then re-run.
    at.selectbox[0].set_value("writing").run()
    at.radio[0].set_value("water").run()
    assert not at.exception, [e.value for e in at.exception]
