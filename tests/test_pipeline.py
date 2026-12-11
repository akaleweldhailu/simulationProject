"""End-to-end smoke test for the one-command reproduction pipeline and dashboard."""

import py_compile
from pathlib import Path

from run_all import run_pipeline


def test_quick_pipeline_reproduces_all_tables_and_seven_plots(tmp_path) -> None:
    res = run_pipeline(mode="quick", output_dir=tmp_path)
    expected_files = [
        "fitted_distributions.csv",
        "validation_summary.json",
        "minifab_validation_reps.csv",
        "replications.csv",
        "daily_series.csv",
        "scenario_comparison.csv",
        "kpi_confidence_intervals.csv",
        "paired_ttests_vs_fifo.csv",
        "conwip_sensitivity.csv",
        "breakdown_sensitivity.csv",
        "response_surface.csv",
    ]
    for fname in expected_files:
        assert (tmp_path / fname).exists(), f"Missing output file: {fname}"

    assert len(res["plot_paths"]) == 7
    assert all(p.exists() and p.stat().st_size > 1000 for p in res["plot_paths"])


def test_streamlit_app_compiles_cleanly() -> None:
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    py_compile.compile(str(app_path), doraise=True)
