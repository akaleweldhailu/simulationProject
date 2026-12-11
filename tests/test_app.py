"""Dashboard UI tests (Task 6) using Streamlit AppTest."""

from __future__ import annotations

from pathlib import Path
import pytest

streamlit = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def _by_label(widgets, label: str):
    for w in widgets:
        if getattr(w, "label", None) == label:
            return w
    raise KeyError(f"Widget with label '{label}' not found.")


def _metric_value(app: AppTest, label: str) -> str:
    for m in app.metric:
        if m.label == label:
            return str(m.value)
    raise KeyError(f"Metric '{label}' not found.")


def test_dashboard_startup_and_conwip_slider_state() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=180)
    at.run()
    assert not at.exception

    release_sb = _by_label(at.selectbox, "Lot Release Policy")
    assert release_sb.value == "open"
    assert _by_label(at.slider, "CONWIP WIP Cap (lots)").disabled is True

    release_sb.select("conwip").run()
    assert not at.exception
    assert _by_label(at.slider, "CONWIP WIP Cap (lots)").disabled is False


def test_dashboard_live_simulation_and_minifab_breakdown_sensitivity() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=180)
    at.run()
    assert not at.exception

    # (c) Clicking "Run Live Simulation" with defaults produces core KPI metrics
    _by_label(at.button, "Run Live Simulation").click().run()
    assert not at.exception
    metric_labels = {m.label for m in at.metric}
    assert {"Mean Cycle Time", "Mean WIP", "On-Time Delivery"}.issubset(metric_labels)

    # (d) On 6-Step Mini-Fab, breakdown scale 0.25 vs 2.5 yields different Mean Cycle Time
    _by_label(at.selectbox, "Fab Model").select("6-Step Mini-Fab")
    _by_label(at.slider, "Breakdown Frequency Scale").set_value(0.25)
    _by_label(at.button, "Run Live Simulation").click().run()
    assert not at.exception
    ct_low = float(_metric_value(at, "Mean Cycle Time").replace(" h", ""))

    _by_label(at.slider, "Breakdown Frequency Scale").set_value(2.5)
    _by_label(at.button, "Run Live Simulation").click().run()
    assert not at.exception
    ct_high = float(_metric_value(at, "Mean Cycle Time").replace(" h", ""))

    assert ct_low != ct_high
