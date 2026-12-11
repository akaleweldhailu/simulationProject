"""Unit tests for Commit 9 statistical output analysis module."""

import numpy as np
import pandas as pd

from src.output_analysis import (
    batch_means_ci,
    compute_kpi_confidence_intervals,
    fit_response_surface_regression,
    paired_ttest_vs_baseline,
    save_response_surface_results,
)


def _synthetic_replications() -> pd.DataFrame:
    rng = np.random.default_rng(2026)
    rows = []
    for rep in range(30):
        seed = 5000 + rep
        base_ct = 90.0 + rng.normal(0.0, 3.0)
        edd_ct = base_ct - 5.5 + rng.normal(0.0, 1.0)
        rows.append(
            {
                "scenario": "FIFO_Baseline",
                "seed": seed,
                "mean_cycle_time_hours": base_ct,
                "mean_wip": base_ct * 1.07,
                "on_time_delivery_rate": 0.87 + rng.normal(0.0, 0.02),
                "bottleneck_utilization": 0.87,
                "throughput_lots_per_day": 25.5,
            }
        )
        rows.append(
            {
                "scenario": "EDD",
                "seed": seed,
                "mean_cycle_time_hours": edd_ct,
                "mean_wip": edd_ct * 1.07,
                "on_time_delivery_rate": 0.97 + rng.normal(0.0, 0.01),
                "bottleneck_utilization": 0.87,
                "throughput_lots_per_day": 25.6,
            }
        )
    return pd.DataFrame(rows)


def test_ci_and_paired_ttest_detect_significant_difference() -> None:
    df = _synthetic_replications()
    ci_df = compute_kpi_confidence_intervals(df)
    assert not ci_df.empty
    assert (ci_df["ci_low"] <= ci_df["mean"]).all()
    assert (ci_df["mean"] <= ci_df["ci_high"]).all()

    tt_df = paired_ttest_vs_baseline(df, baseline="FIFO_Baseline")
    ct_row = tt_df[tt_df["metric"] == "mean_cycle_time_hours"].iloc[0]
    assert ct_row["mean_diff"] < -3.0
    assert ct_row["significant"]
    assert ct_row["p_value"] < 0.001


def test_batch_means_and_response_surface() -> None:
    rng = np.random.default_rng(7)
    series = 50.0 + rng.normal(0.0, 2.0, size=200)
    bm = batch_means_ci(series, n_batches=10)
    assert bm["ci_low"] < 50.0 < bm["ci_high"]

    x = np.array([70.0, 80.0, 90.0, 100.0, 110.0, 120.0])
    y = 0.01 * (x - 95.0) ** 2 + 82.0
    reg = fit_response_surface_regression(pd.DataFrame({"cap": x, "ct": y}), x_col="cap", y_col="ct")
    assert reg["r_squared"] > 0.99


def test_save_response_surface_results(tmp_path) -> None:
    conwip_df = pd.DataFrame(
        [{"scenario": f"CONWIP_{c}", "ct_mean_h": 80.0 + 0.01 * (c - 95) ** 2} for c in (75, 85, 95, 105, 120)]
    )
    bd_df = pd.DataFrame(
        [
            {"dispatch_rule": r, "breakdown_scale": s, "ct_mean_h": 82.0 + 4.0 * s + s**2}
            for r in ("FIFO", "EDD")
            for s in (0.0, 0.5, 1.0, 1.5, 2.0)
        ]
    )
    out_csv = tmp_path / "response_surface.csv"
    df = save_response_surface_results(conwip_df, bd_df, out_csv)
    assert out_csv.exists()
    assert list(df.columns) == ["model", "term", "coefficient", "std_err", "p_value", "r_squared", "n_points"]
    assert {"ct_vs_conwip_cap", "ct_vs_breakdown_scale_FIFO", "ct_vs_breakdown_scale_EDD"}.issubset(set(df["model"]))
