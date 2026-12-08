"""Publication-ready matplotlib plots (6+ required figures) for the wafer fab study."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.input_modeling import fit_all_streams
from src.output_analysis import fit_response_surface_regression


plt.rcParams.update(
    {
        "figure.dpi": 150,
        "axes.grid": True,
        "grid.alpha": 0.28,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
    }
)


def plot_wip_warmup_timeseries(
    daily_df: pd.DataFrame, out_path: Path, warmup_days: float = 20.0
) -> Path:
    """Plot 1: Daily WIP time series across scenarios with warm-up truncation marker."""
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    focus_scenarios = [s for s in ("FIFO_Baseline", "EDD", "CONWIP_EDD", "High_Breakdown_Stress") if s in set(daily_df["scenario"])]
    if not focus_scenarios:
        focus_scenarios = list(daily_df["scenario"].unique())[:4]

    for sc in focus_scenarios:
        sub = daily_df[daily_df["scenario"] == sc]
        stats_df = sub.groupby("day")["wip"].agg(["mean", "std"]).reset_index()
        ax.plot(stats_df["day"], stats_df["mean"], linewidth=2.0, label=sc)
        if sc == focus_scenarios[0]:
            std_vals = stats_df["std"].fillna(0.0)
            ax.fill_between(
                stats_df["day"],
                stats_df["mean"] - std_vals,
                stats_df["mean"] + std_vals,
                alpha=0.14,
            )

    ax.axvline(warmup_days, color="crimson", linestyle="--", linewidth=1.6, label=f"Warm-up cutoff (Day {int(warmup_days)})")
    ax.set_title("Daily Work-In-Process (WIP) Time Series & Warm-Up Truncation")
    ax.set_xlabel("Simulated Day")
    ax.set_ylabel("Active Lots in Fab (WIP)")
    ax.legend(loc="best", frameon=True)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_workstation_utilization(rep_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot 2: Workstation utilization (%) across scenarios showing Lithography bottleneck."""
    ws_cols = [c for c in ("util_Diffusion", "util_Ion_Implant", "util_Lithography") if c in rep_df.columns]
    grouped = rep_df.groupby("scenario", sort=False)[ws_cols].mean() * 100.0

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    x = np.arange(len(grouped))
    width = 0.25
    labels = [c.replace("util_", "").replace("_", " ") for c in ws_cols]
    for idx, (col, lbl) in enumerate(zip(ws_cols, labels)):
        ax.bar(x + (idx - 1) * width, grouped[col], width=width, label=lbl)

    ax.axhline(85.0, color="gray", linestyle=":", linewidth=1.2, label="85% High-Load Threshold")
    ax.set_xticks(x)
    ax.set_xticklabels(grouped.index, rotation=20, ha="right")
    ax.set_ylabel("Utilization (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Tool-Group Utilization by Scenario (Lithography Bottleneck)")
    ax.legend(loc="best", frameon=True)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_validation_real_vs_sim(validation_report: dict[str, Any], out_path: Path) -> Path:
    """Plot 3: Published NIST/Mini-Fab benchmark target range vs. simulated 95% CI."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.4))

    ct_low, ct_high = validation_report["published_ct_range_hours"]
    ct_mean = validation_report["simulated_ct_mean_hours"]
    ct_ci_l, ct_ci_h = validation_report["simulated_ct_95ci_hours"]
    ax1.axhspan(ct_low, ct_high, color="#4C9F70", alpha=0.20, label=f"Published Target [{ct_low}, {ct_high}] h")
    ax1.errorbar(
        [0],
        [ct_mean],
        yerr=[[ct_mean - ct_ci_l], [ct_ci_h - ct_mean]],
        fmt="o",
        color="#1D3557",
        capsize=8,
        markersize=8,
        linewidth=2,
        label=f"Simulated Mean ± 95% CI ({ct_mean:.2f} h)",
    )
    ax1.set_xticks([0])
    ax1.set_xticklabels(["Mini-Fab Cycle Time"])
    ax1.set_ylabel("Cycle Time (Hours)")
    ax1.set_title("Validation: Cycle Time vs. Benchmark")
    ax1.legend(loc="best", fontsize=8.5)

    u_low, u_high = [u * 100.0 for u in validation_report["published_bn_util_range"]]
    u_sim = validation_report["simulated_litho_util_mean"] * 100.0
    ax2.axhspan(u_low, u_high, color="#4C9F70", alpha=0.20, label=f"Published Target [{u_low:.0f}%, {u_high:.0f}%]")
    ax2.bar([0], [u_sim], width=0.35, color="#457B9D", label=f"Simulated Litho ({u_sim:.1f}%)")
    ax2.set_xticks([0])
    ax2.set_xticklabels(["Lithography Bottleneck"])
    ax2.set_ylabel("Utilization (%)")
    ax2.set_ylim(0, 100)
    ax2.set_title("Validation: Bottleneck Utilization")
    ax2.legend(loc="best", fontsize=8.5)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_dispatching_comparison_ci(summary_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot 4: Scenario Cycle Time and On-Time Delivery comparison with 95% CIs."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.6))
    x = np.arange(len(summary_df))
    labels = summary_df["scenario"].tolist()

    ax1.bar(
        x,
        summary_df["ct_mean_h"],
        yerr=summary_df["ct_ci95_hw_h"],
        capsize=4,
        color="#2A6F97",
        alpha=0.88,
    )
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=25, ha="right")
    ax1.set_ylabel("Mean Cycle Time (Hours)")
    ax1.set_title("Cycle Time by Scenario (± 95% CI)")

    ax2.bar(
        x,
        summary_df["otd_mean_pct"],
        yerr=summary_df["otd_ci95_hw_pct"],
        capsize=4,
        color="#2A9D8F",
        alpha=0.88,
    )
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=25, ha="right")
    ax2.set_ylabel("On-Time Delivery (%)")
    ax2.set_ylim(0, 105)
    ax2.set_title("On-Time Delivery Rate by Scenario (± 95% CI)")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_conwip_tradeoff(conwip_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot 5: CONWIP lot-release cap trade-off with OLS response-surface curve."""
    sub = conwip_df[conwip_df["scenario"].str.startswith("CONWIP_")].copy()
    sub["cap"] = sub["scenario"].str.replace("CONWIP_", "", regex=False).astype(float)
    sub = sub.sort_values("cap")

    fig, ax1 = plt.subplots(figsize=(9.2, 4.6))
    ax1.errorbar(
        sub["cap"],
        sub["ct_mean_h"],
        yerr=sub["ct_ci95_hw_h"],
        fmt="o-",
        color="#1D3557",
        capsize=4,
        label="Simulated Mean CT (± 95% CI)",
    )
    if len(sub) >= 4:
        reg = fit_response_surface_regression(sub, x_col="cap", y_col="ct_mean_h", degree=2)
        ax1.plot(
            reg["x_grid"],
            reg["y_pred"],
            linestyle="--",
            color="#E63946",
            label=f"OLS Response Curve ($R^2$={reg['r_squared']:.3f})",
        )

    ax1.set_xlabel("CONWIP WIP Cap (Active Lots)")
    ax1.set_ylabel("Mean Cycle Time (Hours)", color="#1D3557")

    ax2 = ax1.twinx()
    ax2.plot(sub["cap"], sub["otd_mean_pct"], "s--", color="#2A9D8F", label="On-Time Delivery (%)")
    ax2.set_ylabel("On-Time Delivery (%)", color="#2A9D8F")
    ax2.set_ylim(0, 105)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="best", frameon=True)
    ax1.set_title("CONWIP Lot-Release Control: Cycle Time vs. On-Time Delivery")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_breakdown_sensitivity(bd_df: pd.DataFrame, out_path: Path) -> Path:
    """Plot 6: Machine breakdown multiplier sensitivity for FIFO vs. EDD."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.0, 4.4))
    for rule, marker in (("FIFO", "o-"), ("EDD", "s-")):
        sub = bd_df[bd_df["dispatch_rule"] == rule].sort_values("breakdown_scale")
        ax1.errorbar(
            sub["breakdown_scale"],
            sub["ct_mean_h"],
            yerr=sub["ct_ci95_hw_h"],
            fmt=marker,
            capsize=4,
            label=rule,
        )
        ax2.plot(sub["breakdown_scale"], sub["otd_mean_pct"], marker, label=rule)

    ax1.set_xlabel("Breakdown Frequency Multiplier (1.0x = Baseline)")
    ax1.set_ylabel("Mean Cycle Time (Hours)")
    ax1.set_title("Breakdown Stress Test: Cycle Time")
    ax1.legend(loc="best")

    ax2.set_xlabel("Breakdown Frequency Multiplier (1.0x = Baseline)")
    ax2.set_ylabel("On-Time Delivery (%)")
    ax2.set_ylim(0, 105)
    ax2.set_title("Breakdown Stress Test: On-Time Delivery")
    ax2.legend(loc="best")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_input_distributions(obs_csv: Path, out_path: Path) -> Path:
    """Plot 7: Empirical histograms vs. best-fitted PDFs for key fab streams."""
    df = pd.read_csv(obs_csv)
    fitted_map, _ = fit_all_streams(obs_csv)
    streams = [s for s in ("interarrival_scaled", "proc_litho_step3_min", "ttr_implant_min") if s in fitted_map]

    fig, axes = plt.subplots(1, len(streams), figsize=(11.0, 3.8))
    if len(streams) == 1:
        axes = [axes]

    for ax, s_name in zip(axes, streams):
        vals = df.loc[df["stream"] == s_name, "value_min"].to_numpy(dtype=float)
        fit = fitted_map[s_name]
        ax.hist(vals, bins=24, density=True, alpha=0.55, color="#457B9D", edgecolor="white", label="Observed")
        x_grid = np.linspace(float(np.min(vals)), float(np.max(vals)), 200)
        y_pdf = fit.dist.pdf(x_grid, *fit.params)
        ax.plot(x_grid, y_pdf, color="#E63946", linewidth=2.0, label=f"{fit.family}")
        ax.set_title(f"{s_name}\n({fit.family}, KS p={fit.ks_pvalue:.3f})", fontsize=9.5)
        ax.set_xlabel("Duration (min)")
        ax.legend(fontsize=8)
    axes[0].set_ylabel("Density")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def generate_all_plots(
    rep_df: pd.DataFrame,
    daily_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    validation_report: dict[str, Any],
    conwip_df: pd.DataFrame,
    bd_df: pd.DataFrame,
    obs_csv: Path,
    plots_dir: Path,
    warmup_days: float = 20.0,
) -> list[Path]:
    """Generate all 7 required PNG figures and return their file paths."""
    plots_dir.mkdir(parents=True, exist_ok=True)
    return [
        plot_wip_warmup_timeseries(daily_df, plots_dir / "01_wip_warmup_timeseries.png", warmup_days=warmup_days),
        plot_workstation_utilization(rep_df, plots_dir / "02_workstation_utilization.png"),
        plot_validation_real_vs_sim(validation_report, plots_dir / "03_validation_real_vs_sim.png"),
        plot_dispatching_comparison_ci(summary_df, plots_dir / "04_dispatching_ct_otd_ci.png"),
        plot_conwip_tradeoff(conwip_df, plots_dir / "05_conwip_tradeoff_curve.png"),
        plot_breakdown_sensitivity(bd_df, plots_dir / "06_breakdown_sensitivity.png"),
        plot_input_distributions(obs_csv, plots_dir / "07_input_distribution_fit.png"),
    ]
