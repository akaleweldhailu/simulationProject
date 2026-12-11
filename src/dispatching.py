"""Dispatching rules (FIFO, SPT, EDD, CR) and CONWIP lot-release control."""

from __future__ import annotations

from typing import Callable

from src.entities import Lot, MachineState, WorkstationSpec
from src.fab_config import FabConfig
from src.peg_simulator import DispatchSelector, PEGSimulator, SimulationResult


VALID_RULES = ("FIFO", "SPT", "EDD", "CR")
VALID_RELEASE_POLICIES = ("open", "conwip")


def _priority_key(rule: str, lot: Lot, sim_time: float) -> tuple[float, ...]:
    r = rule.upper()
    if r == "FIFO":
        return (lot.queue_enter_time, float(lot.lot_id))
    if r == "SPT":
        return (lot.current_step.total_nominal_time_min, lot.queue_enter_time, float(lot.lot_id))
    if r == "EDD":
        return (lot.due_date, lot.queue_enter_time, float(lot.lot_id))
    if r == "CR":
        rem = max(lot.remaining_proc_time, 1e-6)
        cr = (lot.due_date - sim_time) / rem
        return (cr, lot.queue_enter_time, float(lot.lot_id))
    raise ValueError(f"Unknown dispatching rule '{rule}'. Choose from {VALID_RULES}.")


def make_selector(rule: str, batch_wait_timeout_min: float = 45.0) -> DispatchSelector:
    """Create a dispatching selector function for single and batch workstations."""
    norm_rule = rule.upper()
    if norm_rule not in VALID_RULES:
        raise ValueError(f"Unknown dispatching rule '{rule}'. Choose from {VALID_RULES}.")

    def _select(
        queue: list[Lot],
        workstation: WorkstationSpec,
        machine: MachineState,
        sim_time: float,
        force_partial_batch: bool,
    ) -> list[Lot] | None:
        if not queue:
            return None

        ordered = sorted(queue, key=lambda lot: _priority_key(norm_rule, lot, sim_time))
        lead = ordered[0]

        if workstation.batch_max <= 1:
            return [lead]

        # Batch workstation (e.g. Diffusion): group compatible-recipe lots up to batch_max
        lead_proc = lead.current_step.base_proc_time_min
        compatible = [
            lot for lot in ordered if abs(lot.current_step.base_proc_time_min - lead_proc) < 1e-3
        ]
        if len(compatible) >= workstation.batch_max or force_partial_batch:
            return compatible[: workstation.batch_max]
        oldest_wait = max(sim_time - lot.queue_enter_time for lot in compatible)
        if len(compatible) >= max(1, workstation.batch_min) and oldest_wait >= batch_wait_timeout_min:
            return compatible[: workstation.batch_max]
        return None

    return _select


def run_fab_simulation(
    config: FabConfig,
    seed: int = 42,
    dispatch_rule: str = "FIFO",
    lot_release_policy: str = "open",
    conwip_cap: int | None = None,
    batch_wait_timeout_min: float | None = None,
) -> SimulationResult:
    """Convenience runner combining FabConfig, dispatching rule, and PEGSimulator."""
    policy = lot_release_policy.lower()
    if policy not in VALID_RELEASE_POLICIES:
        raise ValueError(f"Unknown lot release policy '{lot_release_policy}'.")
    timeout = config.batch_wait_timeout_min if batch_wait_timeout_min is None else batch_wait_timeout_min
    selector = make_selector(dispatch_rule, batch_wait_timeout_min=timeout)
    sim = PEGSimulator(
        config=config,
        seed=seed,
        dispatch_rule=dispatch_rule.upper(),
        selector=selector,
        lot_release_policy=policy,
        conwip_cap=conwip_cap,
        batch_wait_timeout_min=timeout,
    )
    return sim.run()
