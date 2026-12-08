"""Tests for Commit 7 & 8 experiment runner and scenario comparison."""

from src.experiments import DEFAULT_SCENARIOS, ScenarioSpec, run_experiment_suite
from src.scenario_comparison import (
    build_scenario_comparison_table,
    run_breakdown_sensitivity_sweep,
    run_conwip_sensitivity_sweep,
)


def test_default_scenarios_include_required_rules_and_policies() -> None:
    names = {s.name for s in DEFAULT_SCENARIOS}
    assert {"FIFO_Baseline", "SPT", "EDD", "CR", "CONWIP_EDD", "High_Breakdown_Stress"}.issubset(names)


def test_experiment_suite_crn_and_comparison_table(tmp_path) -> None:
    specs = (
        ScenarioSpec(name="FIFO_Baseline", dispatch_rule="FIFO"),
        ScenarioSpec(name="EDD", dispatch_rule="EDD"),
        ScenarioSpec(name="CONWIP_EDD", dispatch_rule="EDD", lot_release_policy="conwip", conwip_cap=90),
    )
    rep_df, daily_df = run_experiment_suite(
        scenarios=specs,
        n_replications=2,
        horizon_days=45.0,
        warmup_days=5.0,
        base_seed=5100,
        output_dir=tmp_path,
    )
    assert len(rep_df) == 6
    assert (tmp_path / "replications.csv").exists()
    assert (tmp_path / "daily_series.csv").exists()
    assert not daily_df.empty

    # Common random numbers check: seeds match across scenarios
    fifo_seeds = rep_df.loc[rep_df["scenario"] == "FIFO_Baseline", "seed"].tolist()
    edd_seeds = rep_df.loc[rep_df["scenario"] == "EDD", "seed"].tolist()
    assert fifo_seeds == edd_seeds

    table = build_scenario_comparison_table(rep_df)
    assert len(table) == 3
    assert {"ct_mean_h", "ct_ci95_hw_h", "otd_mean_pct", "ct_delta_vs_base_pct", "otd_delta_vs_base_pts"}.issubset(
        table.columns
    )


def test_sensitivity_sweeps_return_expected_rows() -> None:
    conwip_df = run_conwip_sensitivity_sweep(
        caps=(80, 100), n_replications=2, horizon_days=40.0, warmup_days=5.0
    )
    assert len(conwip_df) == 3

    bd_df = run_breakdown_sensitivity_sweep(
        scales=(0.0, 1.5), n_replications=2, horizon_days=40.0, warmup_days=5.0
    )
    assert len(bd_df) == 4
