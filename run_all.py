"""Single-command reproduction script for Group 3 Semiconductor Wafer Fab simulation.

Usage:
    python run_all.py              # Full 30-rep, 180-day, 120-step study
    python run_all.py --mode quick # Fast smoke run (3 reps, 45 days) for CI/demo
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time
from typing import Any

from src.experiments import DEFAULT_SCENARIOS, run_experiment_suite
from src.fab_config import DEFAULT_OBS_PATH
from src.input_modeling import save_fitted_report
from src.output_analysis import save_analysis_tables, save_response_surface_results
from src.plots import generate_all_plots
from src.scenario_comparison import (
    build_scenario_comparison_table,
    run_breakdown_sensitivity_sweep,
    run_conwip_sensitivity_sweep,
)
from src.validation import validate_minifab_benchmark


def run_pipeline(mode: str = "full", output_dir: Path | str = "outputs") -> dict[str, Any]:
    """Execute the end-to-end calibration, validation, experiment, analysis, and plotting pipeline."""
    t0 = time.perf_counter()
    out = Path(output_dir)
    plots_dir = out / "plots"
    out.mkdir(parents=True, exist_ok=True)

    if mode == "quick":
        n_reps = 3
        val_reps = 5
        horizon_days = 45.0
        warmup_days = 5.0
        sweep_reps = 2
    elif mode == "full":
        n_reps = 30
        val_reps = 30
        horizon_days = 180.0
        warmup_days = 20.0
        sweep_reps = 30
    else:
        raise ValueError(f"Unsupported mode '{mode}'. Choose 'full' or 'quick'.")

    workers = max(1, (os.cpu_count() or 2) - 1)
    scaled_runs = len(DEFAULT_SCENARIOS) * n_reps + 6 * sweep_reps + 12 * sweep_reps
    est_sec_per_run = 36.0 * (horizon_days / 180.0)
    est_minutes = (scaled_runs * est_sec_per_run / workers) / 60.0
    print(
        f"Starting '{mode}' study: {val_reps} Mini-Fab validation runs + {scaled_runs} scaled-fab runs "
        f"across {workers} worker processes (estimated runtime: ~{est_minutes:.1f} min)..."
    )

    print(f"[1/6] Fitting Ch. 3 input distributions from {DEFAULT_OBS_PATH.name}...")
    fitted_df = save_fitted_report(DEFAULT_OBS_PATH, out / "fitted_distributions.csv")

    print(f"[2/6] Validating 6-step Mini-Fab benchmark ({val_reps} replications)...")
    val_report = validate_minifab_benchmark(n_reps=val_reps, horizon_days=90.0, warmup_days=10.0)
    val_serializable = {k: v for k, v in val_report.items() if k != "replications_df"}
    with open(out / "validation_summary.json", "w", encoding="utf-8") as f:
        json.dump(val_serializable, f, indent=2)
    val_report["replications_df"].to_csv(out / "minifab_validation_reps.csv", index=False)

    print(
        f"[3/6] Running {len(DEFAULT_SCENARIOS)} scenarios x {n_reps} replications "
        f"({horizon_days:.0f} days, 120 steps/lot)..."
    )
    rep_df, daily_df = run_experiment_suite(
        scenarios=DEFAULT_SCENARIOS,
        n_replications=n_reps,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        output_dir=out,
    )

    print("[4/6] Computing scenario comparison table, 95% CIs, and CRN paired t-tests...")
    summary_df = build_scenario_comparison_table(rep_df, baseline_name="FIFO_Baseline")
    summary_df.to_csv(out / "scenario_comparison.csv", index=False)
    ci_df, ttest_df = save_analysis_tables(rep_df, out, baseline="FIFO_Baseline")

    print(f"[5/6] Running CONWIP & breakdown sensitivity sweeps ({sweep_reps} reps each)...")
    conwip_df = run_conwip_sensitivity_sweep(
        n_replications=sweep_reps,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        output_csv=out / "conwip_sensitivity.csv",
    )
    bd_df = run_breakdown_sensitivity_sweep(
        n_replications=sweep_reps,
        horizon_days=horizon_days,
        warmup_days=warmup_days,
        output_csv=out / "breakdown_sensitivity.csv",
    )
    response_surface_df = save_response_surface_results(conwip_df, bd_df, out / "response_surface.csv")

    print("[6/6] Generating 7 publication figures...")
    plot_paths = generate_all_plots(
        rep_df=rep_df,
        daily_df=daily_df,
        summary_df=summary_df,
        validation_report=val_report,
        conwip_df=conwip_df,
        bd_df=bd_df,
        obs_csv=DEFAULT_OBS_PATH,
        plots_dir=plots_dir,
        warmup_days=warmup_days,
    )

    elapsed = round(time.perf_counter() - t0, 2)
    print(f"\nCompleted {mode} pipeline in {elapsed}s -> {out.resolve()}")
    print("\n--- Scenario Comparison Summary ---")
    print(summary_df.to_string(index=False))

    return {
        "mode": mode,
        "elapsed_sec": elapsed,
        "fitted_df": fitted_df,
        "validation": val_serializable,
        "summary_df": summary_df,
        "ci_df": ci_df,
        "ttest_df": ttest_df,
        "response_surface_df": response_surface_df,
        "plot_paths": plot_paths,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproduce all Group 3 Wafer Fab results.")
    parser.add_argument("--mode", choices=("full", "quick"), default="full", help="Execution scale")
    parser.add_argument("--output-dir", default="outputs", help="Target directory for CSVs and plots")
    args = parser.parse_args()
    run_pipeline(mode=args.mode, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
