"""Chapter 8 statistical output analysis: 95% CIs, paired t-tests, batch means, and OLS response surface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm


DEFAULT_METRICS = (
    "mean_cycle_time_hours",
    "mean_wip",
    "on_time_delivery_rate",
    "bottleneck_utilization",
    "throughput_lots_per_day",
)


def required_replications(values: np.ndarray, rel_precision: float = 0.05, confidence: float = 0.95) -> int:
    """Estimate number of replications needed for a target relative half-width."""
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    if n < 2:
        return max(n, 30)
    mean_v = float(np.mean(arr))
    std_v = float(np.std(arr, ddof=1))
    if mean_v <= 0 or std_v <= 0:
        return n
    t_crit = float(stats.t.ppf(0.5 + confidence / 2.0, df=n - 1))
    n_req = int(np.ceil((t_crit * std_v / (rel_precision * mean_v)) ** 2))
    return max(2, n_req)


def batch_means_ci(series: np.ndarray | list[float], n_batches: int = 10, confidence: float = 0.95) -> dict[str, float]:
    """Compute batch-means mean and confidence interval for a steady-state sequence."""
    arr = np.asarray(series, dtype=float)
    if len(arr) < n_batches * 2:
        n_batches = max(2, len(arr) // 2)
    usable = (len(arr) // n_batches) * n_batches
    batches = arr[:usable].reshape(n_batches, -1)
    b_means = np.mean(batches, axis=1)
    grand_mean = float(np.mean(b_means))
    se = float(stats.sem(b_means))
    t_crit = float(stats.t.ppf(0.5 + confidence / 2.0, df=n_batches - 1))
    hw = t_crit * se
    return {
        "n_batches": float(n_batches),
        "mean": grand_mean,
        "ci_low": grand_mean - hw,
        "ci_high": grand_mean + hw,
        "half_width": hw,
    }


def compute_kpi_confidence_intervals(
    rep_df: pd.DataFrame,
    metrics: tuple[str, ...] = DEFAULT_METRICS,
    confidence: float = 0.95,
    rel_precision: float = 0.05,
) -> pd.DataFrame:
    """Compute mean, std, 95% CI bounds, and required replications per scenario and KPI."""
    rows: list[dict[str, Any]] = []
    for scenario_name, grp in rep_df.groupby("scenario", sort=False):
        n = len(grp)
        t_crit = float(stats.t.ppf(0.5 + confidence / 2.0, df=max(1, n - 1)))
        for metric in metrics:
            if metric not in grp.columns:
                continue
            vals = grp[metric].to_numpy(dtype=float)
            mean_v = float(np.mean(vals))
            std_v = float(np.std(vals, ddof=1)) if n > 1 else 0.0
            se = std_v / np.sqrt(n) if n > 1 else 0.0
            hw = t_crit * se
            rows.append(
                {
                    "scenario": str(scenario_name),
                    "metric": metric,
                    "n_reps": n,
                    "mean": round(mean_v, 4),
                    "std": round(std_v, 4),
                    "ci_low": round(mean_v - hw, 4),
                    "ci_high": round(mean_v + hw, 4),
                    "half_width": round(hw, 4),
                    "n_required_5pct": required_replications(vals, rel_precision=rel_precision, confidence=confidence),
                }
            )
    return pd.DataFrame(rows)


def paired_ttest_vs_baseline(
    rep_df: pd.DataFrame,
    baseline: str = "FIFO_Baseline",
    metrics: tuple[str, ...] = ("mean_cycle_time_hours", "mean_wip", "on_time_delivery_rate", "throughput_lots_per_day"),
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Run CRN paired t-tests comparing each scenario against baseline aligned by seed."""
    base_df = rep_df[rep_df["scenario"] == baseline].sort_values("seed")
    if base_df.empty:
        raise ValueError(f"Baseline scenario '{baseline}' not found in replication DataFrame.")

    rows: list[dict[str, Any]] = []
    for scenario_name, grp in rep_df.groupby("scenario", sort=False):
        if str(scenario_name) == baseline:
            continue
        merged = pd.merge(
            base_df[["seed", *metrics]],
            grp.sort_values("seed")[["seed", *metrics]],
            on="seed",
            suffixes=("_base", "_alt"),
        )
        n = len(merged)
        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=max(1, n - 1)))

        for metric in metrics:
            diff = merged[f"{metric}_alt"].to_numpy(dtype=float) - merged[f"{metric}_base"].to_numpy(dtype=float)
            mean_diff = float(np.mean(diff))
            se_diff = float(stats.sem(diff)) if n > 1 else 0.0
            hw = t_crit * se_diff
            if n > 1 and np.std(diff, ddof=1) > 0:
                t_stat, p_val = stats.ttest_rel(
                    merged[f"{metric}_alt"].to_numpy(dtype=float),
                    merged[f"{metric}_base"].to_numpy(dtype=float),
                )
            else:
                t_stat, p_val = 0.0, 1.0
            rows.append(
                {
                    "scenario": str(scenario_name),
                    "baseline": baseline,
                    "metric": metric,
                    "n_pairs": n,
                    "mean_diff": round(mean_diff, 4),
                    "ci95_diff_low": round(mean_diff - hw, 4),
                    "ci95_diff_high": round(mean_diff + hw, 4),
                    "t_stat": round(float(t_stat), 4),
                    "p_value": round(float(p_val), 6),
                    "significant": bool(float(p_val) < alpha),
                }
            )
    return pd.DataFrame(rows)


def fit_response_surface_regression(
    df: pd.DataFrame, x_col: str, y_col: str, degree: int = 2
) -> dict[str, Any]:
    """Fit a polynomial OLS response surface (y ~ x + x^2) using statsmodels."""
    sub = df[[x_col, y_col]].dropna()
    x = sub[x_col].to_numpy(dtype=float)
    y = sub[y_col].to_numpy(dtype=float)
    if len(x) < degree + 2:
        raise ValueError("Not enough points for polynomial regression.")

    cols = {"const": np.ones_like(x), "x1": x}
    if degree >= 2:
        cols["x2"] = x**2
    X = pd.DataFrame(cols)
    model = sm.OLS(y, X).fit()

    x_grid = np.linspace(float(np.min(x)), float(np.max(x)), 100)
    grid_cols = {"const": np.ones_like(x_grid), "x1": x_grid}
    if degree >= 2:
        grid_cols["x2"] = x_grid**2
    y_pred = model.predict(pd.DataFrame(grid_cols))

    return {
        "x_col": x_col,
        "y_col": y_col,
        "n_points": int(len(x)),
        "r_squared": round(float(model.rsquared), 4),
        "adj_r_squared": round(float(model.rsquared_adj), 4),
        "params": {k: round(float(v), 6) for k, v in model.params.items()},
        "bse": {k: round(float(v), 6) for k, v in model.bse.items()},
        "pvalues": {k: round(float(v), 6) for k, v in model.pvalues.items()},
        "x_grid": x_grid,
        "y_pred": np.asarray(y_pred, dtype=float),
    }


def save_response_surface_results(
    conwip_df: pd.DataFrame,
    bd_df: pd.DataFrame,
    output_csv: Path | str,
) -> pd.DataFrame:
    """Fit quadratic OLS response surfaces for CONWIP cap & breakdown scale and save to CSV."""
    rows: list[dict[str, Any]] = []

    def _append_model(model_name: str, reg: dict[str, Any]) -> None:
        for term, coef in reg["params"].items():
            rows.append(
                {
                    "model": model_name,
                    "term": term,
                    "coefficient": coef,
                    "std_err": reg["bse"][term],
                    "p_value": reg["pvalues"][term],
                    "r_squared": reg["r_squared"],
                    "n_points": reg["n_points"],
                }
            )

    conwip_sub = conwip_df[conwip_df["scenario"].astype(str).str.startswith("CONWIP_")].copy()
    if len(conwip_sub) >= 4:
        conwip_sub["cap"] = conwip_sub["scenario"].astype(str).str.replace("CONWIP_", "", regex=False).astype(float)
        _append_model("ct_vs_conwip_cap", fit_response_surface_regression(conwip_sub, x_col="cap", y_col="ct_mean_h"))

    if "dispatch_rule" in bd_df.columns:
        for rule, grp in bd_df.groupby("dispatch_rule", sort=False):
            if len(grp) >= 4:
                _append_model(
                    f"ct_vs_breakdown_scale_{rule}",
                    fit_response_surface_regression(grp, x_col="breakdown_scale", y_col="ct_mean_h"),
                )
    elif len(bd_df) >= 4:
        _append_model(
            "ct_vs_breakdown_scale",
            fit_response_surface_regression(bd_df, x_col="breakdown_scale", y_col="ct_mean_h"),
        )

    out_df = pd.DataFrame(
        rows,
        columns=["model", "term", "coefficient", "std_err", "p_value", "r_squared", "n_points"],
    )
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out, index=False)
    return out_df


def save_analysis_tables(
    rep_df: pd.DataFrame,
    output_dir: Path | str,
    baseline: str = "FIFO_Baseline",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute and export 95% CI KPI table and paired t-test table to CSV."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ci_df = compute_kpi_confidence_intervals(rep_df)
    ttest_df = paired_ttest_vs_baseline(rep_df, baseline=baseline)
    ci_df.to_csv(out / "kpi_confidence_intervals.csv", index=False)
    ttest_df.to_csv(out / "paired_ttests_vs_fifo.csv", index=False)
    return ci_df, ttest_df
