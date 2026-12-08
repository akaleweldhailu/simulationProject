"""Core domain entities for the Parameterized Event Graph (PEG) wafer fab simulator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StepSpec:
    """Single processing step in a product's re-entrant fab route."""

    step_idx: int
    layer: int
    workstation: str
    operation: str
    base_proc_time_min: float
    load_time_min: float
    unload_time_min: float
    batch_max: int = 1
    proc_stream: str | None = None

    @property
    def total_nominal_time_min(self) -> float:
        return self.load_time_min + self.base_proc_time_min + self.unload_time_min


@dataclass(frozen=True)
class WorkstationSpec:
    """Configuration for a semiconductor tool group (workstation)."""

    name: str
    machine_count: int
    batch_min: int = 1
    batch_max: int = 1
    load_time_min: float = 0.0
    unload_time_min: float = 0.0
    mtbf_min: float | None = None
    mttr_min: float | None = None
    pm_interval_min: float | None = None
    pm_duration_min: float = 0.0
    setup_same_step_diff_prod_min: float = 0.0
    setup_diff_step_same_prod_min: float = 0.0
    setup_diff_step_diff_prod_min: float = 0.0


@dataclass
class Lot:
    """Wafer lot entity moving through the re-entrant job shop."""

    lot_id: int
    product: str
    arrival_time: float
    release_time: float
    due_date: float
    route: tuple[StepSpec, ...]
    current_step_idx: int = 0
    queue_enter_time: float = 0.0
    completion_time: float | None = None
    remaining_proc_time: float = 0.0
    total_wait_time: float = 0.0
    total_service_time: float = 0.0

    def __post_init__(self) -> None:
        if self.remaining_proc_time == 0.0 and self.route:
            self.remaining_proc_time = sum(s.total_nominal_time_min for s in self.route)

    @property
    def current_step(self) -> StepSpec:
        return self.route[self.current_step_idx]

    @property
    def is_finished(self) -> bool:
        return self.current_step_idx >= len(self.route)

    @property
    def cycle_time_min(self) -> float:
        if self.completion_time is None:
            raise ValueError(f"Lot {self.lot_id} has not completed yet.")
        return self.completion_time - self.arrival_time

    @property
    def is_on_time(self) -> bool:
        if self.completion_time is None:
            return False
        return self.completion_time <= self.due_date


@dataclass
class MachineState:
    """Runtime state and utilization accumulators for a single fab tool."""

    machine_id: str
    workstation: str
    busy: bool = False
    down: bool = False
    in_pm: bool = False
    current_lots: list[int] = field(default_factory=list)
    active_finish_time: float | None = None
    last_product: str | None = None
    last_operation: str | None = None
    busy_time_min: float = 0.0
    setup_time_min: float = 0.0
    down_time_min: float = 0.0
    pm_time_min: float = 0.0
    completed_batches: int = 0
    # Warm-up window tracking (recorded post-warmup)
    post_warmup_busy_min: float = 0.0
    post_warmup_setup_min: float = 0.0
    post_warmup_down_min: float = 0.0
    post_warmup_pm_min: float = 0.0

    @property
    def is_available(self) -> bool:
        return not self.busy and not self.down and not self.in_pm
