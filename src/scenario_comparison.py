"""Scenario comparison tables and CONWIP / breakdown sensitivity sweeps."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy import stats

from src.experiments import ScenarioSpec, run_experiment_suite


def _ci95_halfwidth(values: np.ndarray) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    se = float(stats.sem(values))
    t_crit = float(stats.t.ppf(0.975, df=n - 1))
    return t_crit * se


def build_scenario_comparison_table(
    rep_df: pd.DataFrame, baseline_name: str = "FIFO_Baseline"
) -> pd.DataFrame:
    """Aggregate replication metrics per scenario with 95% CIs and deltas vs. baseline."""
    rows: list[dict[str, float | str | int]] = []
    for scenario_name, grp in rep_df.groupby("scenario", sort=False):
        n = len(grp)
        ct = grp["mean_cycle_time_hours"].to_numpy(dtype=float)
        wip = grp["mean_wip"].to_numpy(dtype=float)
        otd = grp["on_time_delivery_rate"].to_numpy(dtype=float)
        bn_u = grp["bottleneck_utilization"].to_numpy(dtype=float)
        tput = grp["throughput_lots_per_day"].to_numpy(dtype=float)

        rows.append(
            {
                "scenario": str(scenario_name),
                "n_reps": n,
                "ct_mean_h": round(float(np.mean(ct)), 3),
                "ct_ci95_hw_h": round(_ci95_halfwidth(ct), 3),
                "wip_mean": round(float(np.mean(wip)), 2),
                "wip_ci95_hw": round(_ci95_halfwidth(wip), 2),
                "otd_mean_pct": round(float(np.mean(otd)) * 100.0, 2),
                "otd_ci95_hw_pct": round(_ci95_halfwidth(otd) * 100.0, 2),
                "bn_util_pct": round(float(np.mean(bn_u)) * 100.0, 2),
                "throughput_lots_day": round(float(np.mean(tput)), 3),
            }
        )

    table = pd.DataFrame(rows)
    if baseline_name in set(table["scenario"]):
        base_row = table.loc[table["scenario"] == baseline_name].iloc[0]
        table["ct_delta_vs_base_pct"] = (
            (table["ct_mean_h"] - float(base_row["ct_mean_h"])) / float(base_row["ct_mean_h"]) * 100.0
        ).round(2)
        table["otd_delta_vs_base_pts"] = (
            table["otd_mean_pct"] - float(base_row["otd_mean_pct"])
        ).round(2)
    return table


def run_conwip_sensitivity_sweep(
    caps: Iterable[int] = (75, 85, 95, 105, 120),
    dispatch_rule: str = "EDD",
    n_replications: int = 10,
    horizon_days: float = 180.0,
    warmup_days: float = 20.0,
    output_csv: Path | str | None = None,
) -> pd.DataFrame:
    """Evaluate cycle time, throughput, and OTD across CONWIP WIP caps vs. open release."""
    specs = [
        ScenarioSpec(
            name=f"CONWIP_{cap}",
            dispatch_rule=dispatch_rule,
            lot_release_policy="conwip",
            conwip_cap=int(cap),
        )
        for cap in caps
    ]
    specs.append(
        ScenarioSpec(
            name="Open_Release",
            dispatch_rule=dispatch_rule,
            lot_release_policy="open",
            conwip_cap=None,
        )
    )
    rep_df, _ = run_experiment_suite(
        scenarios=specs,
        n_replications=n_replications,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        base_seed=6000,
    )
    summary = build_scenario_comparison_table(rep_df, baseline_name="Open_Release")
    if output_csv is not None:
        out = Path(output_csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        summary.to_csv(out, index=False)
    return summary


def run_breakdown_sensitivity_sweep(
    scales: Iterable[float] = (0.0, 0.5, 1.0, 1.5, 2.0, 2.5),
    n_replications: int = 10,
    horizon_days: float = 180.0,
    warmup_days: float = 20.0,
    output_csv: Path | str | None = None,
) -> pd.DataFrame:
    """Evaluate cycle time and OTD sensitivity across breakdown frequency multipliers."""
    specs = []
    for rule in ("FIFO", "EDD"):
        for sc in scales:
            specs.append(
                ScenarioSpec(
                    name=f"{rule}_bd_{sc:.1f}x",
                    dispatch_rule=rule,
                    lot_release_policy="open",
                    breakdown_rate_scale=float(sc),
                    enable_breakdowns=sc > 0.0,
                )
            )
    rep_df, _ = run_experiment_suite(
        scenarios=specs,
        n_replications=n_replications,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        base_seed=7000,
    )
    rows = []
    for spec in specs:
        sub = rep_df[rep_df["scenario"] == spec.name]
        rows.append(
            {
                "scenario": spec.name,
                "dispatch_rule": spec.dispatch_rule,
                "breakdown_scale": spec.breakdown_rate_scale,
                "ct_mean_h": round(float(sub["mean_cycle_time_hours"].mean()), 3),
                "ct_ci95_hw_h": round(_ci95_halfwidth(sub["mean_cycle_time_hours"].to_numpy()), 3),
                "otd_mean_pct": round(float(sub["on_time_delivery_rate"].mean()) * 100.0, 2),
                "wip_mean": round(float(sub["mean_wip"].mean()), 2),
            }
        )
    df = pd.DataFrame(rows)
    if output_csv is not None:
        out = Path(output_csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
    return df
