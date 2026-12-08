"""30-replication experiment runner with Common Random Numbers (CRN) across fab scenarios."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any

import pandas as pd

from src.dispatching import run_fab_simulation
from src.fab_config import build_scaled_fab_config


@dataclass(frozen=True)
class ScenarioSpec:
    """Definition of a what-if simulation scenario."""

    name: str
    dispatch_rule: str = "FIFO"
    lot_release_policy: str = "open"
    conwip_cap: int | None = None
    breakdown_rate_scale: float = 1.0
    arrival_rate_scale: float = 1.0
    enable_breakdowns: bool = True
    description: str = ""


DEFAULT_SCENARIOS: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        name="FIFO_Baseline",
        dispatch_rule="FIFO",
        lot_release_policy="open",
        description="Baseline open-release fab with First-In-First-Out dispatching",
    ),
    ScenarioSpec(
        name="SPT",
        dispatch_rule="SPT",
        lot_release_policy="open",
        description="Shortest Processing Time dispatching at each tool group",
    ),
    ScenarioSpec(
        name="EDD",
        dispatch_rule="EDD",
        lot_release_policy="open",
        description="Earliest Due Date dispatching across all 120 steps",
    ),
    ScenarioSpec(
        name="CR",
        dispatch_rule="CR",
        lot_release_policy="open",
        description="Critical Ratio (slack / remaining work) dispatching",
    ),
    ScenarioSpec(
        name="CONWIP_EDD",
        dispatch_rule="EDD",
        lot_release_policy="conwip",
        conwip_cap=95,
        description="CONWIP lot release cap (95 lots) paired with EDD dispatching",
    ),
    ScenarioSpec(
        name="High_Breakdown_Stress",
        dispatch_rule="FIFO",
        lot_release_policy="open",
        breakdown_rate_scale=2.0,
        description="2x unplanned breakdown frequency stress test under FIFO",
    ),
)


def _execute_single_replication(args: tuple[ScenarioSpec, int, int, float, float]) -> dict[str, Any]:
    spec, rep_idx, seed, horizon_days, warmup_days = args
    cfg = build_scaled_fab_config(
        stochastic=True,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        enable_breakdowns=spec.enable_breakdowns,
        breakdown_rate_scale=spec.breakdown_rate_scale,
        arrival_rate_scale=spec.arrival_rate_scale,
    )
    res = run_fab_simulation(
        config=cfg,
        seed=seed,
        dispatch_rule=spec.dispatch_rule,
        lot_release_policy=spec.lot_release_policy,
        conwip_cap=spec.conwip_cap,
    )
    row: dict[str, Any] = {
        "scenario": spec.name,
        "replication": rep_idx,
        "seed": seed,
        "dispatch_rule": spec.dispatch_rule,
        "lot_release_policy": spec.lot_release_policy,
        "conwip_cap": spec.conwip_cap if spec.conwip_cap is not None else -1,
        "breakdown_rate_scale": spec.breakdown_rate_scale,
        "total_arrivals": res.total_arrivals,
        "post_warmup_completed": res.post_warmup_completed,
        "mean_cycle_time_hours": res.mean_cycle_time_hours,
        "p95_cycle_time_hours": res.p95_cycle_time_hours,
        "mean_wip": res.mean_wip,
        "on_time_delivery_rate": res.on_time_delivery_rate,
        "throughput_lots_per_day": res.throughput_lots_per_day,
        "bottleneck_workstation": res.bottleneck_workstation,
        "bottleneck_utilization": res.bottleneck_utilization,
    }
    for ws_name, util in res.workstation_utilization.items():
        row[f"util_{ws_name}"] = util
    row["daily_series"] = res.daily_series
    return row


def run_experiment_suite(
    scenarios: tuple[ScenarioSpec, ...] | list[ScenarioSpec] = DEFAULT_SCENARIOS,
    n_replications: int = 30,
    horizon_days: float = 180.0,
    warmup_days: float = 20.0,
    base_seed: int = 5000,
    max_workers: int | None = None,
    output_dir: Path | str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run all scenarios across n_replications using Common Random Numbers (CRN).

    Returns:
        (replications_df, daily_wip_df)
    """
    tasks = [
        (spec, rep_idx, base_seed + rep_idx, horizon_days, warmup_days)
        for spec in scenarios
        for rep_idx in range(n_replications)
    ]

    workers = max_workers or min(len(tasks), max(1, (os.cpu_count() or 2) - 1))
    if workers > 1 and len(tasks) >= 4:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            raw_rows = list(ex.map(_execute_single_replication, tasks))
    else:
        raw_rows = [_execute_single_replication(t) for t in tasks]

    daily_records: list[dict[str, Any]] = []
    rep_rows: list[dict[str, Any]] = []
    for r in raw_rows:
        series = r.pop("daily_series")
        rep_rows.append(r)
        for pt in series:
            daily_records.append(
                {
                    "scenario": r["scenario"],
                    "replication": r["replication"],
                    "day": int(pt["day"]),
                    "wip": pt["wip"],
                    "completed_today": pt["completed_today"],
                }
            )

    rep_df = pd.DataFrame(rep_rows)
    daily_df = pd.DataFrame(daily_records)

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        rep_df.to_csv(out / "replications.csv", index=False)
        daily_df.to_csv(out / "daily_series.csv", index=False)

    return rep_df, daily_df
