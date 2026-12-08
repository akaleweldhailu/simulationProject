"""Tests for Commit 10 publication plot generation."""

from pathlib import Path
import pandas as pd

from src.plots import generate_all_plots


def test_generate_all_seven_plots(tmp_path) -> None:
    rep_df = pd.DataFrame(
        [
            {
                "scenario": "FIFO_Baseline",
                "seed": 1,
                "util_Diffusion": 0.55,
                "util_Ion_Implant": 0.62,
                "util_Lithography": 0.87,
                "mean_cycle_time_hours": 90.0,
                "on_time_delivery_rate": 0.88,
            },
            {
                "scenario": "EDD",
                "seed": 1,
                "util_Diffusion": 0.55,
                "util_Ion_Implant": 0.62,
                "util_Lithography": 0.87,
                "mean_cycle_time_hours": 84.0,
                "on_time_delivery_rate": 0.98,
            },
        ]
    )
    daily_df = pd.DataFrame(
        [
            {"scenario": sc, "replication": 0, "day": d, "wip": 85.0 + (d % 5)}
            for sc in ("FIFO_Baseline", "EDD")
            for d in range(1, 31)
        ]
    )
    summary_df = pd.DataFrame(
        [
            {"scenario": "FIFO_Baseline", "ct_mean_h": 90.0, "ct_ci95_hw_h": 2.0, "otd_mean_pct": 88.0, "otd_ci95_hw_pct": 1.5},
            {"scenario": "EDD", "ct_mean_h": 84.0, "ct_ci95_hw_h": 1.8, "otd_mean_pct": 98.0, "otd_ci95_hw_pct": 0.8},
        ]
    )
    val_report = {
        "published_ct_range_hours": [18.0, 29.0],
        "simulated_ct_mean_hours": 27.2,
        "simulated_ct_95ci_hours": [25.8, 28.6],
        "published_bn_util_range": [0.72, 0.90],
        "simulated_litho_util_mean": 0.77,
    }
    conwip_df = pd.DataFrame(
        [
            {"scenario": f"CONWIP_{c}", "ct_mean_h": 80.0 + 0.02 * (c - 90) ** 2, "ct_ci95_hw_h": 1.5, "otd_mean_pct": 95.0 - 0.1 * abs(c - 95)}
            for c in (75, 85, 95, 105, 120)
        ]
    )
    bd_df = pd.DataFrame(
        [
            {"dispatch_rule": r, "breakdown_scale": s, "ct_mean_h": 82.0 + 6.0 * s, "ct_ci95_hw_h": 1.5, "otd_mean_pct": 96.0 - 4.0 * s}
            for r in ("FIFO", "EDD")
            for s in (0.0, 1.0, 2.0)
        ]
    )
    obs_csv = Path(__file__).resolve().parents[1] / "data" / "fab_observations.csv"
    paths = generate_all_plots(
        rep_df=rep_df,
        daily_df=daily_df,
        summary_df=summary_df,
        validation_report=val_report,
        conwip_df=conwip_df,
        bd_df=bd_df,
        obs_csv=obs_csv,
        plots_dir=tmp_path,
        warmup_days=5.0,
    )
    assert len(paths) == 7
    assert all(p.exists() and p.stat().st_size > 1000 for p in paths)
