"""Unit tests for Ch. 3 input modeling and goodness-of-fit module."""

from pathlib import Path
import numpy as np
import pytest

from src.input_modeling import (
    CANDIDATE_FAMILIES,
    estimate_time_varying_rates,
    fit_all_streams,
    fit_candidate_distributions,
    select_best_distribution,
)


def test_fit_exponential_recovers_mean_and_passes_gof() -> None:
    rng = np.random.default_rng(42)
    samples = rng.exponential(scale=60.0, size=600)
    candidates = fit_candidate_distributions(samples, stream_name="arrivals")
    families = {c.family for c in candidates}
    assert families == set(CANDIDATE_FAMILIES)

    best = select_best_distribution(samples, stream_name="arrivals")
    assert best.ks_pvalue > 0.05
    assert abs(best.sample_mean - 60.0) < 8.0

    # Verify seeded variate generation produces reproducible positive draws
    draw_a = best.sample(np.random.default_rng(7), size=20)
    draw_b = best.sample(np.random.default_rng(7), size=20)
    assert np.allclose(draw_a, draw_b)
    assert np.all(draw_a > 0)


def test_fit_lognormal_processing_times() -> None:
    rng = np.random.default_rng(123)
    samples = rng.lognormal(mean=np.log(50.0), sigma=0.18, size=500)
    best = select_best_distribution(samples, stream_name="proc_implant")
    assert best.ks_pvalue > 0.05
    assert best.family in {"lognorm", "weibull_min", "erlang"}
    assert best.ad_stat >= 0.0


def test_fit_weibull_ttf() -> None:
    rng = np.random.default_rng(99)
    samples = 720.0 * rng.weibull(a=1.6, size=500)
    best = select_best_distribution(samples, stream_name="ttf")
    assert best.ks_pvalue > 0.05


def test_time_varying_arrival_rate_estimation() -> None:
    timestamps = [10.0, 25.0, 45.0, 75.0, 130.0]
    df = estimate_time_varying_rates(timestamps, bin_width_min=60.0)
    assert len(df) == 3
    assert df["count"].tolist() == [3, 1, 1]
    assert df["rate_per_hour"].tolist() == [3.0, 1.0, 1.0]


def test_rejects_insufficient_samples() -> None:
    with pytest.raises(ValueError):
        fit_candidate_distributions([1.0, 2.0, 3.0], stream_name="too_short")


def test_fab_observations_dataset_fits_cleanly() -> None:
    csv_path = Path(__file__).resolve().parents[1] / "data" / "fab_observations.csv"
    assert csv_path.exists(), "data/fab_observations.csv must exist"
    fitted, summary = fit_all_streams(csv_path)
    assert len(fitted) >= 8
    assert (summary["ks_pvalue"] >= 0.05).all()
