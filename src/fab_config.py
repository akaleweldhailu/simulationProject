"""Wafer fab configuration builders (NIST Mini-Fab benchmark & 120-step scaled fab)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.entities import StepSpec, WorkstationSpec
from src.input_modeling import FittedDistribution, fit_all_streams


DEFAULT_PARAMS_PATH = Path(__file__).resolve().parents[1] / "data" / "minifab_parameters.json"
DEFAULT_OBS_PATH = Path(__file__).resolve().parents[1] / "data" / "fab_observations.csv"


@dataclass(frozen=True)
class FabConfig:
    """Complete simulation configuration for a semiconductor wafer fab."""

    name: str
    workstations: dict[str, WorkstationSpec]
    routes: dict[str, tuple[StepSpec, ...]]
    product_mix: dict[str, float]
    mean_interarrival_min: float
    due_date_allowance_factor: float
    batch_wait_timeout_min: float
    horizon_min: float
    warmup_min: float
    stochastic: bool = True
    enable_breakdowns: bool = True
    enable_pm: bool = True
    breakdown_rate_scale: float = 1.0
    arrival_rate_scale: float = 1.0
    fitted_streams: dict[str, FittedDistribution] | None = None
    arrival_stream_name: str = "interarrival_scaled"


def load_benchmark_json(path: Path = DEFAULT_PARAMS_PATH) -> dict[str, Any]:
    """Load the published Mini-Fab and scaled fab parameter JSON."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _build_workstations(
    raw_ws: dict[str, Any],
    machine_counts: dict[str, int] | None = None,
    setup_scale: float = 1.0,
) -> dict[str, WorkstationSpec]:
    workstations: dict[str, WorkstationSpec] = {}
    for ws_name, cfg in raw_ws.items():
        setups = cfg.get("setup_times_min", {})
        count = machine_counts[ws_name] if machine_counts and ws_name in machine_counts else int(cfg["count"])
        workstations[ws_name] = WorkstationSpec(
            name=ws_name,
            machine_count=count,
            batch_min=int(cfg.get("batch_min", 1)),
            batch_max=int(cfg.get("batch_max", 1)),
            load_time_min=float(cfg.get("load_time_min", 0.0)),
            unload_time_min=float(cfg.get("unload_time_min", 0.0)),
            mtbf_min=float(cfg["mtbf_min"]) if cfg.get("mtbf_min") is not None else None,
            mttr_min=float(cfg["mttr_min"]) if cfg.get("mttr_min") is not None else None,
            pm_interval_min=float(cfg["pm_interval_min"]) if cfg.get("pm_interval_min") is not None else None,
            pm_duration_min=float(cfg.get("pm_duration_min", 0.0)),
            setup_same_step_diff_prod_min=float(setups.get("same_step_diff_product", 0.0)) * setup_scale,
            setup_diff_step_same_prod_min=float(setups.get("diff_step_same_product", 0.0)) * setup_scale,
            setup_diff_step_diff_prod_min=float(setups.get("diff_step_diff_product", 0.0)) * setup_scale,
        )
    return workstations


def _step_stream_name(workstation: str, base_step_num: int) -> str:
    if workstation == "Diffusion":
        return "proc_diffusion_min"
    if workstation == "Ion_Implant":
        return "proc_implant_step2_min" if base_step_num == 2 else "proc_implant_step4_min"
    return "proc_litho_step3_min" if base_step_num == 3 else "proc_litho_step6_min"


def build_minifab_config(
    stochastic: bool = True,
    horizon_days: float = 90.0,
    warmup_days: float = 10.0,
    enable_breakdowns: bool = True,
    enable_pm: bool = True,
    params_path: Path = DEFAULT_PARAMS_PATH,
    obs_path: Path = DEFAULT_OBS_PATH,
) -> FabConfig:
    """Build the classic 5-machine, 6-step NIST/Spier-Kempf Mini-Fab configuration."""
    raw = load_benchmark_json(params_path)
    core = raw["minifab_core"]
    workstations = _build_workstations(core["workstations"])

    base_steps: list[StepSpec] = []
    for item in core["steps"]:
        ws_name = item["workstation"]
        ws = workstations[ws_name]
        base_steps.append(
            StepSpec(
                step_idx=int(item["step"]) - 1,
                layer=1,
                workstation=ws_name,
                operation=item["operation"],
                base_proc_time_min=float(item["proc_time_min"]),
                load_time_min=ws.load_time_min,
                unload_time_min=ws.unload_time_min,
                batch_max=ws.batch_max,
                proc_stream=_step_stream_name(ws_name, int(item["step"])),
            )
        )

    routes = {prod: tuple(base_steps) for prod in core["product_mix"]}
    fitted = fit_all_streams(obs_path)[0] if (stochastic and obs_path.exists()) else None

    return FabConfig(
        name="minifab_6step",
        workstations=workstations,
        routes=routes,
        product_mix={k: float(v) for k, v in core["product_mix"].items()},
        mean_interarrival_min=float(core["mean_interarrival_min"]),
        due_date_allowance_factor=float(core["due_date_allowance_factor"]),
        batch_wait_timeout_min=float(core["batch_wait_timeout_min"]),
        horizon_min=horizon_days * 1440.0,
        warmup_min=warmup_days * 1440.0,
        stochastic=stochastic,
        enable_breakdowns=enable_breakdowns,
        enable_pm=enable_pm,
        fitted_streams=fitted,
        arrival_stream_name="interarrival_minifab",
    )


def build_scaled_fab_config(
    stochastic: bool = True,
    horizon_days: float | None = None,
    warmup_days: float | None = None,
    enable_breakdowns: bool = True,
    enable_pm: bool = True,
    breakdown_rate_scale: float = 1.0,
    arrival_rate_scale: float = 1.0,
    params_path: Path = DEFAULT_PARAMS_PATH,
    obs_path: Path = DEFAULT_OBS_PATH,
) -> FabConfig:
    """Build the 120-step (20 mask layers x 6 operations) scaled wafer fab over 6 months."""
    raw = load_benchmark_json(params_path)
    core = raw["minifab_core"]
    scaled = raw["scaled_fab_120"]

    machine_counts = {k: int(v) for k, v in scaled["machine_counts"].items()}
    num_layers = int(scaled["num_layers"])
    proc_scale = float(scaled["layer_proc_time_scale"])
    workstations = _build_workstations(core["workstations"], machine_counts=machine_counts, setup_scale=proc_scale)

    # Slight product-specific layer recipes so SPT/EDD/CR & sequence setups behave realistically
    product_multipliers = {
        "Logic_A": 1.00,
        "Memory_B": 0.92,
        "Analog_C": 1.12,
    }
    routes: dict[str, tuple[StepSpec, ...]] = {}
    for prod, mult in product_multipliers.items():
        steps: list[StepSpec] = []
        idx = 0
        for layer in range(1, num_layers + 1):
            for base in core["steps"]:
                ws_name = base["workstation"]
                ws = workstations[ws_name]
                steps.append(
                    StepSpec(
                        step_idx=idx,
                        layer=layer,
                        workstation=ws_name,
                        operation=f"L{layer:02d}_{base['operation']}",
                        base_proc_time_min=round(float(base["proc_time_min"]) * proc_scale * mult, 3),
                        load_time_min=round(ws.load_time_min * proc_scale, 3),
                        unload_time_min=round(ws.unload_time_min * proc_scale, 3),
                        batch_max=ws.batch_max,
                        proc_stream=_step_stream_name(ws_name, int(base["step"])),
                    )
                )
                idx += 1
        routes[prod] = tuple(steps)

    fitted = fit_all_streams(obs_path)[0] if (stochastic and obs_path.exists()) else None
    h_min = float(horizon_days * 1440.0) if horizon_days is not None else float(scaled["horizon_min"])
    w_min = float(warmup_days * 1440.0) if warmup_days is not None else float(scaled["warmup_min"])

    return FabConfig(
        name="scaled_fab_120step",
        workstations=workstations,
        routes=routes,
        product_mix={k: float(v) for k, v in scaled["product_mix"].items()},
        mean_interarrival_min=float(scaled["mean_interarrival_min"]),
        due_date_allowance_factor=float(scaled["due_date_allowance_factor"]),
        batch_wait_timeout_min=float(scaled["batch_wait_timeout_min"]),
        horizon_min=h_min,
        warmup_min=w_min,
        stochastic=stochastic,
        enable_breakdowns=enable_breakdowns,
        enable_pm=enable_pm,
        breakdown_rate_scale=breakdown_rate_scale,
        arrival_rate_scale=arrival_rate_scale,
        fitted_streams=fitted,
        arrival_stream_name="interarrival_scaled",
    )
