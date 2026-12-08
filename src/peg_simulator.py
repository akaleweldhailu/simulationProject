"""Parameterized Event Graph (PEG) discrete-event simulator for a re-entrant wafer fab.

Implements Course Chapter 5.5 formalism:
- Explicit parameterized events scheduled on a next-event priority queue
- Machine and step indices passed via event parameters (machine_id, lot_ids, step_idx)
- Batch processing (Diffusion), sequence-dependent setups (Lithography),
  unplanned breakdowns (MTBF/MTTR), and preventive maintenance (PM)
- Exact continuous-time WIP and machine-state integration with warm-up windowing
"""

from __future__ import annotations

from dataclasses import dataclass, field
import heapq
from typing import Callable, Protocol

import numpy as np

from src.entities import Lot, MachineState, StepSpec, WorkstationSpec
from src.fab_config import FabConfig
from src.input_modeling import FittedDistribution


def _fast_sample_fitted(dist: FittedDistribution, rng: np.random.Generator) -> float:
    """Sample directly with NumPy Generator using fitted SciPy parameters (avoids SciPy .rvs overhead)."""
    fam = dist.family
    p = dist.params
    if fam == "expon":
        # (loc, scale)
        val = p[0] + rng.exponential(p[1])
    elif fam == "erlang":
        # (k, loc, scale)
        val = p[1] + rng.gamma(p[0], p[2])
    elif fam == "weibull_min":
        # (c, loc, scale)
        val = p[1] + p[2] * rng.weibull(p[0])
    elif fam == "lognorm":
        # (s, loc, scale) -> scale * exp(s * N(0,1)) + loc
        val = p[1] + p[2] * np.exp(p[0] * rng.standard_normal())
    elif fam == "triang":
        # (c, loc, scale)
        left = p[1]
        right = p[1] + p[2]
        mode = p[1] + p[0] * p[2]
        val = rng.triangular(left, mode, right)
    else:
        val = float(dist.sample(rng))
    return max(float(val), 1e-6)


class DispatchSelector(Protocol):
    """Protocol for dispatching rule callbacks used by the PEG engine."""

    def __call__(
        self,
        queue: list[Lot],
        workstation: WorkstationSpec,
        machine: MachineState,
        sim_time: float,
        force_partial_batch: bool,
    ) -> list[Lot] | None: ...


@dataclass
class SimulationResult:
    """KPIs and time-series outputs from a single simulation replication."""

    config_name: str
    dispatch_rule: str
    lot_release_policy: str
    seed: int
    horizon_min: float
    warmup_min: float
    total_arrivals: int
    total_completed: int
    post_warmup_completed: int
    mean_cycle_time_hours: float
    p95_cycle_time_hours: float
    mean_wip: float
    on_time_delivery_rate: float
    throughput_lots_per_day: float
    workstation_utilization: dict[str, float]
    bottleneck_workstation: str
    bottleneck_utilization: float
    daily_series: list[dict[str, float]] = field(default_factory=list)
    completed_cycle_times_hours: list[float] = field(default_factory=list)


def _default_fifo_selector(
    queue: list[Lot],
    workstation: WorkstationSpec,
    machine: MachineState,
    sim_time: float,
    force_partial_batch: bool,
) -> list[Lot] | None:
    """Built-in FIFO selector (supports same-step batching up to batch_max)."""
    if not queue:
        return None
    queue.sort(key=lambda lot: (lot.queue_enter_time, lot.lot_id))
    lead = queue[0]
    if workstation.batch_max <= 1:
        return [lead]

    lead_proc = lead.current_step.base_proc_time_min
    compatible = [lot for lot in queue if abs(lot.current_step.base_proc_time_min - lead_proc) < 1e-3]
    if len(compatible) >= workstation.batch_max or force_partial_batch:
        return compatible[: workstation.batch_max]
    if len(compatible) >= max(1, workstation.batch_min) and (sim_time - lead.queue_enter_time) >= 45.0:
        return compatible[: workstation.batch_max]
    return None


class PEGSimulator:
    """Next-event Parameterized Event Graph simulator for semiconductor wafer fabs."""

    def __init__(
        self,
        config: FabConfig,
        seed: int = 42,
        dispatch_rule: str = "FIFO",
        selector: DispatchSelector | None = None,
        lot_release_policy: str = "open",
        conwip_cap: int | None = None,
        batch_wait_timeout_min: float = 45.0,
        record_single_run_arrivals: bool = True,
    ) -> None:
        self.config = config
        self.seed = seed
        self.dispatch_rule = dispatch_rule
        self.selector = selector or _default_fifo_selector
        self.lot_release_policy = lot_release_policy.lower()
        self.conwip_cap = conwip_cap
        self.batch_wait_timeout_min = batch_wait_timeout_min
        self.record_single_run_arrivals = record_single_run_arrivals

        # Separate RNG streams for Common Random Numbers (CRN) across scenarios
        ss = np.random.SeedSequence(seed)
        child_seeds = ss.spawn(4)
        self.rng_arrivals = np.random.default_rng(child_seeds[0])
        self.rng_process = np.random.default_rng(child_seeds[1])
        self.rng_failures = np.random.default_rng(child_seeds[2])
        self.rng_products = np.random.default_rng(child_seeds[3])

        self.now: float = 0.0
        self._event_seq: int = 0
        self._event_heap: list[tuple[float, int, str, tuple]] = []

        self.machines: dict[str, MachineState] = {}
        self.ws_machines: dict[str, list[str]] = {}
        self.queues: dict[str, list[Lot]] = {}
        self.pm_pending: dict[str, bool] = {}
        self.active_tokens: dict[str, int] = {}
        self.remaining_service: dict[str, tuple[tuple[int, ...], int, float]] = {}

        self.lots: dict[int, Lot] = {}
        self.release_backlog: list[Lot] = []
        self._next_lot_id: int = 1
        self._active_wip: int = 0
        self._total_arrivals: int = 0
        self._total_completed: int = 0
        self._post_warmup_lots: list[Lot] = []

        self._wip_area_post: float = 0.0
        self._daily_series: list[dict[str, float]] = []
        self._completed_since_day: int = 0
        self._batch_timer_seq: dict[str, int] = {}
        self._batch_timer_armed: dict[str, bool] = {}

        self._ws_busy_count: dict[str, int] = {}
        self._ws_down_count: dict[str, int] = {}
        self._ws_pm_count: dict[str, int] = {}
        self._ws_post_busy_min: dict[str, float] = {}

        self._product_names = list(config.product_mix.keys())
        probs = np.array([config.product_mix[p] for p in self._product_names], dtype=float)
        self._product_probs = probs / probs.sum()

        self._init_resources()

    def _init_resources(self) -> None:
        for ws_name, ws in self.config.workstations.items():
            self.queues[ws_name] = []
            self.ws_machines[ws_name] = []
            self._batch_timer_seq[ws_name] = 0
            self._batch_timer_armed[ws_name] = False
            self._ws_busy_count[ws_name] = 0
            self._ws_down_count[ws_name] = 0
            self._ws_pm_count[ws_name] = 0
            self._ws_post_busy_min[ws_name] = 0.0
            for idx in range(ws.machine_count):
                m_id = f"{ws_name}_{idx + 1}"
                self.machines[m_id] = MachineState(machine_id=m_id, workstation=ws_name)
                self.ws_machines[ws_name].append(m_id)
                self.pm_pending[m_id] = False
                self.active_tokens[m_id] = 0

    def _schedule(self, event_time: float, event_type: str, params: tuple = ()) -> None:
        self._event_seq += 1
        heapq.heappush(self._event_heap, (event_time, self._event_seq, event_type, params))

    def _sample_interarrival(self) -> float:
        base_mean = self.config.mean_interarrival_min / max(self.config.arrival_rate_scale, 1e-6)
        if not self.config.stochastic:
            return base_mean
        fitted = self.config.fitted_streams
        if fitted and self.config.arrival_stream_name in fitted:
            dist = fitted[self.config.arrival_stream_name]
            raw = _fast_sample_fitted(dist, self.rng_arrivals)
            scale_ratio = base_mean / max(dist.sample_mean, 1e-6)
            return max(1e-3, raw * scale_ratio)
        return float(self.rng_arrivals.exponential(base_mean))

    def _sample_step_service_time(self, step: StepSpec) -> float:
        if not self.config.stochastic:
            return step.total_nominal_time_min
        fitted = self.config.fitted_streams
        if fitted and step.proc_stream and step.proc_stream in fitted:
            dist = fitted[step.proc_stream]
            draw = _fast_sample_fitted(dist, self.rng_process)
            proc_scaled = draw * (step.base_proc_time_min / max(dist.sample_mean, 1e-6))
        else:
            proc_scaled = float(
                step.base_proc_time_min * np.exp(-0.5 * 0.12**2 + 0.12 * self.rng_process.standard_normal())
            )
        return max(0.5, step.load_time_min + proc_scaled + step.unload_time_min)

    def _sample_ttf(self, ws: WorkstationSpec) -> float | None:
        if not self.config.enable_breakdowns or ws.mtbf_min is None:
            return None
        effective_mtbf = ws.mtbf_min / max(self.config.breakdown_rate_scale, 1e-6)
        if not self.config.stochastic:
            return effective_mtbf
        return float(self.rng_failures.exponential(effective_mtbf))

    def _sample_ttr(self, ws: WorkstationSpec) -> float:
        mttr = ws.mttr_min or 45.0
        if not self.config.stochastic:
            return mttr
        sigma = 0.32
        return float(self.rng_failures.lognormal(mean=np.log(mttr) - 0.5 * sigma**2, sigma=sigma))

    def _compute_setup_time(self, ws: WorkstationSpec, machine: MachineState, lead_lot: Lot) -> float:
        step_op = lead_lot.current_step.operation
        if machine.last_product is None or machine.last_operation is None:
            return 0.0
        diff_prod = machine.last_product != lead_lot.product
        diff_step = machine.last_operation != step_op
        if diff_prod and diff_step:
            return ws.setup_diff_step_diff_prod_min
        if diff_step:
            return ws.setup_diff_step_same_prod_min
        if diff_prod:
            return ws.setup_same_step_diff_prod_min
        return 0.0

    def _advance_clock(self, new_time: float) -> None:
        dt = new_time - self.now
        if dt <= 0:
            self.now = new_time
            return
        w_start = max(self.now, self.config.warmup_min)
        w_end = min(new_time, self.config.horizon_min)
        post_dt = max(0.0, w_end - w_start)

        if post_dt > 0.0:
            self._wip_area_post += self._active_wip * post_dt
            for ws_name, busy_cnt in self._ws_busy_count.items():
                if busy_cnt > 0:
                    self._ws_post_busy_min[ws_name] += busy_cnt * post_dt
        self.now = new_time

    def _release_lot(self, lot: Lot) -> None:
        lot.release_time = self.now
        self._active_wip += 1
        first_step = lot.current_step
        self._schedule(self.now, "ENTER_QUEUE", (lot.lot_id, first_step.workstation, 0))

    def _handle_arrival(self) -> None:
        lot_id = self._next_lot_id
        self._next_lot_id += 1
        self._total_arrivals += 1

        product = str(self.rng_products.choice(self._product_names, p=self._product_probs))
        route = self.config.routes[product]
        rpt = sum(s.total_nominal_time_min for s in route)
        due_date = self.now + self.config.due_date_allowance_factor * rpt

        lot = Lot(
            lot_id=lot_id,
            product=product,
            arrival_time=self.now,
            release_time=self.now,
            due_date=due_date,
            route=route,
            remaining_proc_time=rpt,
        )
        self.lots[lot_id] = lot

        if self.lot_release_policy == "conwip" and self.conwip_cap is not None:
            if self._active_wip < self.conwip_cap:
                self._release_lot(lot)
            else:
                self.release_backlog.append(lot)
        else:
            self._release_lot(lot)

        if self.record_single_run_arrivals:
            next_arr = self.now + self._sample_interarrival()
            if next_arr < self.config.horizon_min:
                self._schedule(next_arr, "ARRIVAL", ())

    def _try_dispatch(self, ws_name: str, force_partial_batch: bool = False) -> None:
        queue = self.queues[ws_name]
        if not queue:
            return
        ws = self.config.workstations[ws_name]
        idle_machines = [
            self.machines[m_id] for m_id in self.ws_machines[ws_name] if self.machines[m_id].is_available
        ]
        if not idle_machines:
            return

        for machine in idle_machines:
            if not queue:
                break
            selected = self.selector(queue, ws, machine, self.now, force_partial_batch)
            if not selected:
                if ws.batch_max > 1 and not self._batch_timer_armed[ws_name] and queue:
                    self._batch_timer_armed[ws_name] = True
                    self._batch_timer_seq[ws_name] += 1
                    b_seq = self._batch_timer_seq[ws_name]
                    self._schedule(self.now + self.batch_wait_timeout_min, "BATCH_TIMEOUT", (ws_name, b_seq))
                break

            # Clear pending batch timeout since a batch is starting now
            self._batch_timer_armed[ws_name] = False
            self._batch_timer_seq[ws_name] += 1

            selected_ids = {lot.lot_id for lot in selected}
            self.queues[ws_name] = [lot for lot in queue if lot.lot_id not in selected_ids]
            queue = self.queues[ws_name]

            lead = selected[0]
            setup_t = self._compute_setup_time(ws, machine, lead)
            # For a batch, run time is driven by the lead step (max sample across batch)
            service_t = max(self._sample_step_service_time(lot.current_step) for lot in selected)
            total_t = setup_t + service_t

            for lot in selected:
                lot.total_wait_time += self.now - lot.queue_enter_time
                lot.total_service_time += total_t

            machine.busy = True
            self._ws_busy_count[ws_name] += 1
            machine.current_lots = [lot.lot_id for lot in selected]
            machine.last_product = lead.product
            machine.last_operation = lead.current_step.operation
            machine.setup_time_min += setup_t
            if self.now >= self.config.warmup_min:
                machine.post_warmup_setup_min += setup_t
            machine.active_finish_time = self.now + total_t
            self.active_tokens[machine.machine_id] += 1
            token = self.active_tokens[machine.machine_id]
            self._schedule(
                self.now + total_t,
                "FINISH_SERVICE",
                (machine.machine_id, tuple(machine.current_lots), lead.current_step_idx, token),
            )

    def _handle_enter_queue(self, lot_id: int, ws_name: str, step_idx: int) -> None:
        lot = self.lots[lot_id]
        lot.current_step_idx = step_idx
        lot.queue_enter_time = self.now
        self.queues[ws_name].append(lot)
        self._try_dispatch(ws_name)

    def _handle_finish_service(
        self, machine_id: str, lot_ids: tuple[int, ...], _lead_step_idx: int, token: int
    ) -> None:
        if token != self.active_tokens[machine_id]:
            return
        machine = self.machines[machine_id]
        if machine.down or machine.in_pm:
            return

        machine.busy = False
        self._ws_busy_count[machine.workstation] -= 1
        machine.current_lots = []
        machine.active_finish_time = None
        machine.completed_batches += 1

        for lot_id in lot_ids:
            lot = self.lots[lot_id]
            cur_idx = lot.current_step_idx
            step_nominal = lot.route[cur_idx].total_nominal_time_min
            lot.remaining_proc_time = max(0.0, lot.remaining_proc_time - step_nominal)
            lot.current_step_idx = cur_idx + 1
            if lot.is_finished:
                lot.completion_time = self.now
                self._active_wip -= 1
                self._total_completed += 1
                self._completed_since_day += 1
                if self.now >= self.config.warmup_min:
                    self._post_warmup_lots.append(lot)
                if self.lot_release_policy == "conwip" and self.release_backlog:
                    next_lot = self.release_backlog.pop(0)
                    self._release_lot(next_lot)
            else:
                next_step = lot.current_step
                self._schedule(self.now, "ENTER_QUEUE", (lot.lot_id, next_step.workstation, lot.current_step_idx))

        if self.pm_pending[machine_id]:
            self.pm_pending[machine_id] = False
            self._start_pm(machine_id)
        else:
            self._try_dispatch(machine.workstation)

    def _handle_breakdown(self, machine_id: str) -> None:
        machine = self.machines[machine_id]
        ws = self.config.workstations[machine.workstation]
        if machine.down:
            return
        machine.down = True
        if machine.busy and machine.active_finish_time is not None:
            self._ws_busy_count[machine.workstation] -= 1
            remaining = max(0.0, machine.active_finish_time - self.now)
            self.active_tokens[machine_id] += 1
            lot_ids = tuple(machine.current_lots)
            step_idx = self.lots[lot_ids[0]].current_step_idx
            self.remaining_service[machine_id] = (lot_ids, step_idx, remaining)
        ttr = self._sample_ttr(ws)
        self._schedule(self.now + ttr, "REPAIR_DONE", (machine_id,))

    def _handle_repair_done(self, machine_id: str) -> None:
        machine = self.machines[machine_id]
        ws = self.config.workstations[machine.workstation]
        machine.down = False
        if machine_id in self.remaining_service:
            self._ws_busy_count[machine.workstation] += 1
            lot_ids, step_idx, remaining = self.remaining_service.pop(machine_id)
            machine.active_finish_time = self.now + remaining
            self.active_tokens[machine_id] += 1
            token = self.active_tokens[machine_id]
            self._schedule(self.now + remaining, "FINISH_SERVICE", (machine_id, lot_ids, step_idx, token))
        elif self.pm_pending[machine_id]:
            self.pm_pending[machine_id] = False
            self._start_pm(machine_id)
        else:
            self._try_dispatch(machine.workstation)

        ttf = self._sample_ttf(ws)
        if ttf is not None and (self.now + ttf) < self.config.horizon_min:
            self._schedule(self.now + ttf, "BREAKDOWN", (machine_id,))

    def _start_pm(self, machine_id: str) -> None:
        machine = self.machines[machine_id]
        ws = self.config.workstations[machine.workstation]
        machine.in_pm = True
        self._schedule(self.now + ws.pm_duration_min, "PM_END", (machine_id,))

    def _handle_pm_start(self, machine_id: str) -> None:
        machine = self.machines[machine_id]
        if machine.is_available:
            self._start_pm(machine_id)
        else:
            self.pm_pending[machine_id] = True

    def _handle_pm_end(self, machine_id: str) -> None:
        machine = self.machines[machine_id]
        ws = self.config.workstations[machine.workstation]
        machine.in_pm = False
        if ws.pm_interval_min and (self.now + ws.pm_interval_min) < self.config.horizon_min:
            self._schedule(self.now + ws.pm_interval_min, "PM_START", (machine_id,))
        self._try_dispatch(machine.workstation)

    def _seed_initial_events(self) -> None:
        first_arr = 0.0 if not self.record_single_run_arrivals else self._sample_interarrival()
        self._schedule(first_arr, "ARRIVAL", ())

        for ws_name, ws in self.config.workstations.items():
            for idx, m_id in enumerate(self.ws_machines[ws_name]):
                ttf = self._sample_ttf(ws)
                if ttf is not None and ttf < self.config.horizon_min:
                    self._schedule(ttf, "BREAKDOWN", (m_id,))
                if self.config.enable_pm and ws.pm_interval_min is not None:
                    # Stagger initial PM across machines in the tool group
                    stagger = ws.pm_interval_min * ((idx + 1) / (ws.machine_count + 1))
                    if stagger < self.config.horizon_min:
                        self._schedule(stagger, "PM_START", (m_id,))

        if self.config.horizon_min >= 1440.0:
            self._schedule(1440.0, "SAMPLE_DAY", (1,))

    def run(self) -> SimulationResult:
        """Execute the Parameterized Event Graph simulation until horizon_min."""
        self._seed_initial_events()

        while self._event_heap:
            ev_time, _, ev_type, params = heapq.heappop(self._event_heap)
            if ev_time > self.config.horizon_min:
                break
            self._advance_clock(ev_time)

            if ev_type == "ARRIVAL":
                self._handle_arrival()
            elif ev_type == "ENTER_QUEUE":
                self._handle_enter_queue(*params)
            elif ev_type == "BATCH_TIMEOUT":
                ws_name, b_seq = params
                if b_seq == self._batch_timer_seq[ws_name]:
                    self._batch_timer_armed[ws_name] = False
                    self._try_dispatch(ws_name, force_partial_batch=True)
            elif ev_type == "FINISH_SERVICE":
                self._handle_finish_service(*params)
            elif ev_type == "BREAKDOWN":
                self._handle_breakdown(*params)
            elif ev_type == "REPAIR_DONE":
                self._handle_repair_done(*params)
            elif ev_type == "PM_START":
                self._handle_pm_start(*params)
            elif ev_type == "PM_END":
                self._handle_pm_end(*params)
            elif ev_type == "SAMPLE_DAY":
                day_idx = params[0]
                self._daily_series.append(
                    {
                        "day": float(day_idx),
                        "time_min": float(self.now),
                        "wip": float(self._active_wip),
                        "backlog": float(len(self.release_backlog)),
                        "completed_today": float(self._completed_since_day),
                        "cum_completed": float(self._total_completed),
                    }
                )
                self._completed_since_day = 0
                if (self.now + 1440.0) <= self.config.horizon_min:
                    self._schedule(self.now + 1440.0, "SAMPLE_DAY", (day_idx + 1,))

        self._advance_clock(self.config.horizon_min)
        return self._summarize()

    def _summarize(self) -> SimulationResult:
        eval_duration = max(1e-6, self.config.horizon_min - self.config.warmup_min)
        eval_days = eval_duration / 1440.0
        lots = self._post_warmup_lots if self._post_warmup_lots else [
            lot for lot in self.lots.values() if lot.completion_time is not None
        ]

        ct_hours = [lot.cycle_time_min / 60.0 for lot in lots]
        mean_ct = float(np.mean(ct_hours)) if ct_hours else 0.0
        p95_ct = float(np.percentile(ct_hours, 95)) if ct_hours else 0.0
        otd = float(np.mean([1.0 if lot.is_on_time else 0.0 for lot in lots])) if lots else 0.0
        mean_wip = self._wip_area_post / eval_duration
        throughput = len(self._post_warmup_lots) / eval_days if self.config.warmup_min > 0 else len(lots) / eval_days

        ws_util: dict[str, float] = {}
        for ws_name, m_ids in self.ws_machines.items():
            busy_sum = self._ws_post_busy_min[ws_name]
            ws_util[ws_name] = busy_sum / (len(m_ids) * eval_duration)

        bn_ws = max(ws_util, key=ws_util.get)
        return SimulationResult(
            config_name=self.config.name,
            dispatch_rule=self.dispatch_rule,
            lot_release_policy=self.lot_release_policy,
            seed=self.seed,
            horizon_min=self.config.horizon_min,
            warmup_min=self.config.warmup_min,
            total_arrivals=self._total_arrivals,
            total_completed=self._total_completed,
            post_warmup_completed=len(self._post_warmup_lots),
            mean_cycle_time_hours=mean_ct,
            p95_cycle_time_hours=p95_ct,
            mean_wip=mean_wip,
            on_time_delivery_rate=otd,
            throughput_lots_per_day=throughput,
            workstation_utilization=ws_util,
            bottleneck_workstation=bn_ws,
            bottleneck_utilization=ws_util[bn_ws],
            daily_series=self._daily_series,
            completed_cycle_times_hours=ct_hours,
        )
