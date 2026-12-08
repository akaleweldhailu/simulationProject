"""Verification tests for the Parameterized Event Graph (PEG) fab simulator."""

import pytest

from src.dispatching import VALID_RULES, make_selector, run_fab_simulation
from src.fab_config import build_minifab_config, build_scaled_fab_config
from src.peg_simulator import PEGSimulator


def test_deterministic_single_lot_matches_exact_minifab_rpt() -> None:
    cfg = build_minifab_config(
        stochastic=False,
        horizon_days=5.0,
        warmup_days=0.0,
        enable_breakdowns=False,
        enable_pm=False,
    )
    sim = PEGSimulator(
        config=cfg,
        seed=1,
        dispatch_rule="FIFO",
        selector=make_selector("FIFO", batch_wait_timeout_min=0.0),
        batch_wait_timeout_min=0.0,
        record_single_run_arrivals=False,
    )
    res = sim.run()
    assert res.total_arrivals == 1
    assert res.total_completed == 1
    # Published Mini-Fab raw processing time = 815 min + 10 min Litho Step 3->6 recipe setup = 825 min
    assert res.mean_cycle_time_hours == pytest.approx(825.0 / 60.0, rel=1e-4)


def test_deterministic_single_lot_completes_all_120_steps() -> None:
    cfg = build_scaled_fab_config(
        stochastic=False,
        horizon_days=10.0,
        warmup_days=0.0,
        enable_breakdowns=False,
        enable_pm=False,
    )
    assert all(len(route) == 120 for route in cfg.routes.values())
    sim = PEGSimulator(
        config=cfg,
        seed=2,
        dispatch_rule="FIFO",
        selector=make_selector("FIFO", batch_wait_timeout_min=0.0),
        batch_wait_timeout_min=0.0,
        record_single_run_arrivals=False,
    )
    res = sim.run()
    assert res.total_completed == 1
    lot = sim.lots[1]
    assert lot.is_finished
    assert lot.current_step_idx == 120


def test_seeded_reproducibility_and_all_dispatch_rules() -> None:
    cfg = build_minifab_config(stochastic=True, horizon_days=20.0, warmup_days=5.0)
    res_a = run_fab_simulation(cfg, seed=101, dispatch_rule="FIFO")
    res_b = run_fab_simulation(cfg, seed=101, dispatch_rule="FIFO")
    assert res_a.mean_cycle_time_hours == pytest.approx(res_b.mean_cycle_time_hours)
    assert res_a.mean_wip == pytest.approx(res_b.mean_wip)

    for rule in VALID_RULES:
        res = run_fab_simulation(cfg, seed=101, dispatch_rule=rule)
        assert res.post_warmup_completed > 50
        assert res.mean_cycle_time_hours >= 10.0
        assert 0.0 <= res.on_time_delivery_rate <= 1.0
        assert 0.0 < res.bottleneck_utilization < 1.0


def test_conwip_caps_active_wip_and_littles_law_consistency() -> None:
    cfg = build_minifab_config(stochastic=True, horizon_days=30.0, warmup_days=5.0)
    cap = 15
    res = run_fab_simulation(cfg, seed=77, dispatch_rule="CR", lot_release_policy="conwip", conwip_cap=cap)
    assert max(row["wip"] for row in res.daily_series) <= cap
    assert res.mean_wip <= cap

    # Little's Law sanity check on open system: L ~= lambda * W
    open_res = run_fab_simulation(cfg, seed=77, dispatch_rule="FIFO", lot_release_policy="open")
    lambda_per_hour = open_res.throughput_lots_per_day / 24.0
    littles_wip = lambda_per_hour * open_res.mean_cycle_time_hours
    assert abs(open_res.mean_wip - littles_wip) / max(open_res.mean_wip, 1e-6) < 0.20


def test_breakdowns_increase_cycle_time() -> None:
    cfg_no_bd = build_minifab_config(stochastic=True, horizon_days=60.0, warmup_days=10.0, enable_breakdowns=False)
    cfg_bd = build_minifab_config(stochastic=True, horizon_days=60.0, warmup_days=10.0, enable_breakdowns=True)
    ct_no_bd = [run_fab_simulation(cfg_no_bd, seed=50 + i, dispatch_rule="FIFO", batch_wait_timeout_min=180.0).mean_cycle_time_hours for i in range(5)]
    ct_bd = [run_fab_simulation(cfg_bd, seed=50 + i, dispatch_rule="FIFO", batch_wait_timeout_min=180.0).mean_cycle_time_hours for i in range(5)]
    assert sum(ct_bd) / len(ct_bd) >= sum(ct_no_bd) / len(ct_no_bd)
