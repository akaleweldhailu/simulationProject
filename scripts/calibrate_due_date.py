"""Standalone calibration script to sweep due_date_allowance_factor under FIFO.

Usage:
    python scripts/calibrate_due_date.py
    python scripts/calibrate_due_date.py --reps 10 --horizon-days 180
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import dataclasses
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.dispatching import run_fab_simulation
from src.fab_config import build_scaled_fab_config


def _run_one(args: tuple[float, int, float, float]) -> dict[str, float]:
    factor, seed, horizon_days, warmup_days = args
    cfg = dataclasses.replace(
        build_scaled_fab_config(stochastic=True, horizon_days=horizon_days, warmup_days=warmup_days),
        due_date_allowance_factor=factor,
    )
    res = run_fab_simulation(cfg, seed=seed, dispatch_rule="FIFO")
    return {
        "factor": factor,
        "seed": float(seed),
        "otd": res.on_time_delivery_rate,
        "ct_hours": res.mean_cycle_time_hours,
    }


def calibrate_due_date_factor(
    factors: list[float] | None = None,
    n_replications: int = 10,
    horizon_days: float = 180.0,
    warmup_days: float = 20.0,
    base_seed: int = 8000,
    output_csv: Path | str = ROOT / "outputs" / "due_date_calibration.csv",
) -> pd.DataFrame:
    """Sweep due_date_allowance_factor under FIFO and write calibration table."""
    if factors is None:
        factors = [round(1.15 + 0.05 * i, 2) for i in range(10)]  # 1.15 .. 1.60

    tasks = [
        (f, base_seed + rep_idx, horizon_days, warmup_days)
        for f in factors
        for rep_idx in range(n_replications)
    ]
    workers = min(len(tasks), max(1, (os.cpu_count() or 2) - 1))
    print(f"Running due-date calibration: {len(factors)} factors x {n_replications} reps ({len(tasks)} runs)...")
    if workers > 1 and len(tasks) >= 4:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(_run_one, tasks))
    else:
        rows = [_run_one(t) for t in tasks]

    raw_df = pd.DataFrame(rows)
    summary_rows = []
    t_crit = float(stats.t.ppf(0.975, df=max(1, n_replications - 1)))
    for factor, grp in raw_df.groupby("factor", sort=True):
        otd_pct = grp["otd"].to_numpy(dtype=float) * 100.0
        mean_otd = float(np.mean(otd_pct))
        se = float(stats.sem(otd_pct)) if len(otd_pct) > 1 else 0.0
        hw = t_crit * se
        summary_rows.append(
            {
                "factor": round(float(factor), 2),
                "n_reps": int(len(otd_pct)),
                "otd_mean_pct": round(mean_otd, 2),
                "otd_ci95_hw_pct": round(hw, 2),
                "ct_mean_h": round(float(grp["ct_hours"].mean()), 2),
            }
        )

    df = pd.DataFrame(summary_rows)
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(df.to_string(index=False))
    print(f"\nSaved due-date calibration to {out}")
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate scaled_fab_120 due_date_allowance_factor.")
    parser.add_argument("--reps", type=int, default=10, help="Replications per factor")
    parser.add_argument("--horizon-days", type=float, default=180.0, help="Simulated horizon in days")
    parser.add_argument("--warmup-days", type=float, default=20.0, help="Warm-up truncation in days")
    parser.add_argument("--output", default=str(ROOT / "outputs" / "due_date_calibration.csv"))
    args = parser.parse_args()
    calibrate_due_date_factor(
        n_replications=args.reps,
        horizon_days=args.horizon_days,
        warmup_days=args.warmup_days,
        output_csv=args.output,
    )


if __name__ == "__main__":
    main()
