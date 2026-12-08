"""Validation and warm-up detection tests (Commit 6)."""

import numpy as np

from src.validation import detect_warmup_welch, validate_minifab_benchmark


def test_welch_warmup_detects_stabilization() -> None:
    rng = np.random.default_rng(12)
    # 15-day transient ramp followed by steady-state around WIP=40
    days = np.arange(1, 91)
    true_curve = 40.0 * (1.0 - np.exp(-days / 5.0))
    matrix = true_curve + rng.normal(0.0, 1.5, size=(20, 90))
    res = detect_warmup_welch(matrix, window=5)
    assert 5 <= res["recommended_warmup_days"] <= 30
    assert abs(res["tail_steady_state_wip"] - 40.0) < 2.0


def test_minifab_benchmark_validates_against_published_targets() -> None:
    report = validate_minifab_benchmark(n_reps=10, horizon_days=90.0, warmup_days=10.0)
    assert report["simulated_bn_mode"] == "Lithography"
    assert report["util_within_published_range"], f"Litho util out of range: {report}"
    assert report["ct_within_published_range"], f"CT out of range: {report}"
