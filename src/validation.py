"""Warm-up detection (Welch's method) and benchmark validation against published KPIs."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import os
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.dispatching import run_fab_simulation
from src.fab_config import (
    DEFAULT_PARAMS_PATH,
    build_minifab_config,
    build_scaled_fab_config,
    load_benchmark_json,
)


def detect_warmup_welch(
    daily_wip_matrix: np.ndarray, window: int = 5, rel_tol: float = 0.08
) -> dict[str, Any]:
    """Apply Welch's moving-average procedure to identify steady-state warm-up cutoff.

    Args:
        daily_wip_matrix: Array of shape (n_replications, n_days) containing daily WIP.
        window: Half-width parameter w for Welch's moving average.
        rel_tol: Maximum relative drift against tail steady-state mean to declare warm-up complete.
    """
    mat = np.asarray(daily_wip_matrix, dtype=float)
    if mat.ndim != 2 or mat.shape[1] < 10:
        raise ValueError("daily_wip_matrix must be 2D with at least 10 days.")

    n_reps, n_days = mat.shape
    ensemble_mean = np.mean(mat, axis=0)
    welch_ma = np.zeros(n_days, dtype=float)

    for i in range(n_days):
        if i == 0:
            welch_ma[i] = ensemble_mean[0]
        elif i < window:
            welch_ma[i] = float(np.mean(ensemble_mean[: 2 * i + 1]))
        else:
            hi = min(n_days, i + window + 1)
            lo = max(0, i - window)
            welch_ma[i] = float(np.mean(ensemble_mean[lo:hi]))

    tail_mean = float(np.mean(ensemble_mean[max(1, n_days // 2) :]))
    cutoff_day = max(1, n_days // 10)
    if tail_mean > 0:
        rel_diff = np.abs(welch_ma - tail_mean) / tail_mean
        # First day from which remaining curve stays mostly within tolerance
        for d in range(1, n_days - window):
            if np.mean(rel_diff[d : n_days - window] <= rel_tol * 1.5) >= 0.85 and rel_diff[d] <= rel_tol:
                cutoff_day = d + 1
                break

    curve_df = pd.DataFrame(
        {
            "day": np.arange(1, n_days + 1),
            "ensemble_wip_mean": np.round(ensemble_mean, 4),
            "welch_moving_avg": np.round(welch_ma, 4),
        }
    )
    return {
        "recommended_warmup_days": int(cutoff_day),
        "tail_steady_state_wip": round(tail_mean, 3),
        "n_replications": n_reps,
        "curve": curve_df,
    }


def _run_minifab_rep(args: tuple[int, float, float]) -> dict[str, Any]:
    seed, horizon_days, warmup_days = args
    cfg = build_minifab_config(stochastic=True, horizon_days=horizon_days, warmup_days=warmup_days)
    res = run_fab_simulation(cfg, seed=seed, dispatch_rule="FIFO", batch_wait_timeout_min=150.0)
    return {
        "seed": seed,
        "cycle_time_hours": res.mean_cycle_time_hours,
        "wip": res.mean_wip,
        "bottleneck": res.bottleneck_workstation,
        "bottleneck_util": res.bottleneck_utilization,
        "litho_util": res.workstation_utilization["Lithography"],
        "diffusion_util": res.workstation_utilization["Diffusion"],
        "implant_util": res.workstation_utilization["Ion_Implant"],
        "daily_wip": [r["wip"] for r in res.daily_series],
    }


def validate_minifab_benchmark(
    n_reps: int = 30, horizon_days: float = 90.0, warmup_days: float = 10.0, base_seed: int = 1000
) -> dict[str, Any]:
    """Validate simulated Mini-Fab KPIs against published NIST/Spier-Kempf targets."""
    targets = load_benchmark_json(DEFAULT_PARAMS_PATH)["minifab_core"]["published_validation_targets"]
    tasks = [(base_seed + i, horizon_days, warmup_days) for i in range(n_reps)]

    max_workers = min(n_reps, max(1, (os.cpu_count() or 2) - 1))
    if n_reps >= 6 and max_workers > 1:
        with ProcessPoolExecutor(max_workers=max_workers) as ex:
            rows = list(ex.map(_run_minifab_rep, tasks))
    else:
        rows = [_run_minifab_rep(t) for t in tasks]

    df = pd.DataFrame(rows)
    ct_vals = df["cycle_time_hours"].to_numpy()
    litho_vals = df["litho_util"].to_numpy()

    ct_mean = float(np.mean(ct_vals))
    ct_se = float(stats.sem(ct_vals)) if n_reps > 1 else 0.0
    ct_ci = stats.t.interval(0.95, df=max(1, n_reps - 1), loc=ct_mean, scale=max(ct_se, 1e-9))

    litho_mean = float(np.mean(litho_vals))
    ct_low, ct_high = targets["expected_cycle_time_hours_range"]
    u_low, u_high = targets["bottleneck_utilization_range"]

    # Two-sided t-test against midpoint of published CT range (20.5h)
    ct_mid = 0.5 * (ct_low + ct_high)
    t_stat, p_val = stats.ttest_1samp(ct_vals, popmean=ct_mid) if n_reps > 1 else (0.0, 1.0)

    wip_matrix = np.array(df["daily_wip"].tolist(), dtype=float)
    welch = detect_warmup_welch(wip_matrix, window=5)

    return {
        "n_replications": n_reps,
        "published_ct_range_hours": [ct_low, ct_high],
        "simulated_ct_mean_hours": round(ct_mean, 3),
        "simulated_ct_95ci_hours": [round(float(ct_ci[0]), 3), round(float(ct_ci[1]), 3)],
        "ct_within_published_range": bool(ct_low <= ct_mean <= ct_high),
        "published_bn": targets["bottleneck_workstation"],
        "simulated_bn_mode": str(df["bottleneck"].mode().iloc[0]),
        "published_bn_util_range": [u_low, u_high],
        "simulated_litho_util_mean": round(litho_mean, 4),
        "util_within_published_range": bool(u_low <= litho_mean <= u_high),
        "ttest_vs_midpoint_stat": round(float(t_stat), 4),
        "ttest_vs_midpoint_pvalue": round(float(p_val), 4),
        "welch_recommended_warmup_days": welch["recommended_warmup_days"],
        "replications_df": df.drop(columns=["daily_wip"]),
    }


def _run_scaled_rep(args: tuple[int, float, float]) -> dict[str, Any]:
    seed, horizon_days, warmup_days = args
    cfg = build_scaled_fab_config(stochastic=True, horizon_days=horizon_days, warmup_days=warmup_days)
    res = run_fab_simulation(cfg, seed=seed, dispatch_rule="FIFO")
    lambda_per_hr = res.throughput_lots_per_day / 24.0
    littles_wip = lambda_per_hr * res.mean_cycle_time_hours
    rel_err = abs(res.mean_wip - littles_wip) / max(res.mean_wip, 1e-6)
    return {
        "seed": seed,
        "cycle_time_hours": res.mean_cycle_time_hours,
        "wip": res.mean_wip,
        "littles_wip": littles_wip,
        "littles_rel_error": rel_err,
        "otd": res.on_time_delivery_rate,
        "bottleneck": res.bottleneck_workstation,
        "bottleneck_util": res.bottleneck_utilization,
        "daily_wip": [r["wip"] for r in res.daily_series],
    }


def validate_scaled_fab_baseline(
    n_reps: int = 6, horizon_days: float = 180.0, warmup_days: float = 20.0, base_seed: int = 2000
) -> dict[str, Any]:
    """Validate steady-state conservation (Little's Law), warm-up, and bottleneck on 120-step fab."""
    tasks = [(base_seed + i, horizon_days, warmup_days) for i in range(n_reps)]
    max_workers = min(n_reps, max(1, (os.cpu_count() or 2) - 1))
    if n_reps >= 2 and max_workers > 1:
        with ProcessPoolExecutor(max_workers=max_workers) as ex:
            rows = list(ex.map(_run_scaled_rep, tasks))
    else:
        rows = [_run_scaled_rep(t) for t in tasks]

    df = pd.DataFrame(rows)
    wip_matrix = np.array(df["daily_wip"].tolist(), dtype=float)
    welch = detect_warmup_welch(wip_matrix, window=7)

    return {
        "n_replications": n_reps,
        "mean_cycle_time_hours": round(float(df["cycle_time_hours"].mean()), 3),
        "mean_wip": round(float(df["wip"].mean()), 3),
        "mean_otd": round(float(df["otd"].mean()), 4),
        "mean_littles_rel_error": round(float(df["littles_rel_error"].mean()), 4),
        "bottleneck": str(df["bottleneck"].mode().iloc[0]),
        "mean_bottleneck_util": round(float(df["bottleneck_util"].mean()), 4),
        "welch_recommended_warmup_days": welch["recommended_warmup_days"],
        "welch_curve": welch["curve"],
    }
