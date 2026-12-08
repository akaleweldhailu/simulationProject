"""Input modeling, distribution fitting, goodness-of-fit testing, and variate generation.

Implements Course Chapter 3 methods for the Group 3 Semiconductor Wafer Fab project:
- MLE fitting for Exponential, Erlang, Weibull, Lognormal, and Triangular distributions
- Kolmogorov-Smirnov (KS), Chi-square, and Anderson-Darling goodness-of-fit tests
- AIC-based model selection and seeded random variate generation (CRN-ready)
- Time-varying arrival-rate estimation
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


CANDIDATE_FAMILIES = ("expon", "erlang", "weibull_min", "lognorm", "triang")


@dataclass(frozen=True)
class FittedDistribution:
    """Container for a fitted probability distribution and its GoF diagnostics."""

    stream_name: str
    family: str
    params: tuple[float, ...]
    ks_stat: float
    ks_pvalue: float
    chi2_stat: float
    chi2_pvalue: float
    ad_stat: float
    aic: float
    sample_mean: float
    sample_std: float
    n_samples: int

    @property
    def dist(self) -> stats.rv_continuous:
        return getattr(stats, self.family)

    def sample(self, rng: np.random.Generator, size: int | None = None) -> float | np.ndarray:
        """Generate positive random variate(s) using the provided NumPy Generator."""
        if size is None:
            val = float(self.dist.rvs(*self.params, random_state=rng))
            return max(val, 1e-6)
        arr = np.asarray(self.dist.rvs(*self.params, size=size, random_state=rng), dtype=float)
        return np.maximum(arr, 1e-6)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stream": self.stream_name,
            "family": self.family,
            "params": ", ".join(f"{p:.4f}" for p in self.params),
            "n_samples": self.n_samples,
            "sample_mean": round(self.sample_mean, 4),
            "sample_std": round(self.sample_std, 4),
            "ks_stat": round(self.ks_stat, 4),
            "ks_pvalue": round(self.ks_pvalue, 4),
            "chi2_stat": round(self.chi2_stat, 4),
            "chi2_pvalue": round(self.chi2_pvalue, 4),
            "ad_stat": round(self.ad_stat, 4),
            "aic": round(self.aic, 2),
        }


def _anderson_darling_stat(data: np.ndarray, cdf_vals: np.ndarray) -> float:
    """Compute empirical Anderson-Darling A^2 statistic for any continuous CDF."""
    u = np.sort(np.clip(cdf_vals, 1e-12, 1.0 - 1e-12))
    n = len(u)
    idx = np.arange(1, n + 1, dtype=float)
    term = (2.0 * idx - 1.0) * (np.log(u) + np.log(1.0 - u[::-1]))
    return float(-n - np.mean(term))


def _chi_square_gof(
    data: np.ndarray, dist: stats.rv_continuous, params: tuple[float, ...], n_fit_params: int
) -> tuple[float, float]:
    """Compute equal-probability binned Chi-square goodness-of-fit statistic and p-value."""
    n = len(data)
    max_bins = max(5, min(15, n // 15))
    # Reduce bin count until expected count >= 5 and degrees of freedom >= 1
    for k_bins in range(max_bins, 3, -1):
        if k_bins - 1 - n_fit_params < 1:
            continue
        quantiles = np.linspace(0.0, 1.0, k_bins + 1)
        edges = dist.ppf(quantiles, *params)
        edges[0] = -np.inf
        edges[-1] = np.inf
        # Guard against duplicate quantile edges in degenerate fits
        if np.any(np.diff(edges[1:-1]) <= 0):
            continue
        observed, _ = np.histogram(data, bins=edges)
        expected = np.full(k_bins, n / k_bins, dtype=float)
        if np.all(expected >= 5.0):
            stat, pval = stats.chisquare(observed, f_exp=expected, ddof=n_fit_params)
            return float(stat), float(pval)
    return float("nan"), float("nan")


def _fit_single_family(data: np.ndarray, family: str) -> tuple[tuple[float, ...], int]:
    """Fit one candidate distribution with positive-support constraints where appropriate."""
    if family == "expon":
        params = stats.expon.fit(data, floc=0.0)
        return tuple(float(p) for p in params), 1
    if family == "erlang":
        mean_val = float(np.mean(data))
        var_val = float(np.var(data, ddof=1)) if len(data) > 1 else mean_val**2
        k_est = max(1, int(round((mean_val**2) / max(var_val, 1e-9))))
        k_est = min(k_est, 100)
        best_params = None
        best_nll = np.inf
        for k in range(max(1, k_est - 2), min(100, k_est + 3)):
            scale = mean_val / k
            cand = (float(k), 0.0, float(scale))
            nll = -float(np.sum(stats.erlang.logpdf(data, *cand)))
            if np.isfinite(nll) and nll < best_nll:
                best_nll = nll
                best_params = cand
        return best_params if best_params is not None else (float(k_est), 0.0, mean_val / k_est), 2
    if family == "weibull_min":
        params = stats.weibull_min.fit(data, floc=0.0)
        return tuple(float(p) for p in params), 2
    if family == "lognorm":
        params = stats.lognorm.fit(data, floc=0.0)
        return tuple(float(p) for p in params), 2
    if family == "triang":
        d_min = float(np.min(data))
        d_max = float(np.max(data))
        pad = max(1e-4, 0.02 * (d_max - d_min))
        loc = max(0.0, d_min - pad)
        scale = max(1e-4, (d_max + pad) - loc)
        mean_est = float(np.mean(data))
        mode_est = np.clip(3.0 * mean_est - loc - (loc + scale), loc, loc + scale)
        c = float(np.clip((mode_est - loc) / scale, 0.01, 0.99))
        return (c, loc, scale), 3
    raise ValueError(f"Unsupported distribution family: {family}")


def fit_candidate_distributions(
    data: np.ndarray | pd.Series | list[float], stream_name: str = "stream"
) -> list[FittedDistribution]:
    """Fit all 5 candidate distributions and compute KS, Chi-square, AD, and AIC."""
    arr = np.asarray(data, dtype=float)
    arr = arr[np.isfinite(arr) & (arr > 0)]
    if len(arr) < 10:
        raise ValueError(f"Stream '{stream_name}' requires at least 10 positive samples (got {len(arr)}).")

    sample_mean = float(np.mean(arr))
    sample_std = float(np.std(arr, ddof=1))
    results: list[FittedDistribution] = []

    for family in CANDIDATE_FAMILIES:
        dist: stats.rv_continuous = getattr(stats, family)
        try:
            params, n_free = _fit_single_family(arr, family)
            ks_stat, ks_pval = stats.kstest(arr, family, args=params)
            chi2_stat, chi2_pval = _chi_square_gof(arr, dist, params, n_free)
            cdf_vals = dist.cdf(arr, *params)
            ad_stat = _anderson_darling_stat(arr, cdf_vals)
            logpdf_vals = dist.logpdf(arr, *params)
            if np.all(np.isfinite(logpdf_vals)):
                aic = float(2 * n_free - 2.0 * np.sum(logpdf_vals))
            else:
                aic = float("inf")
        except Exception:
            continue

        results.append(
            FittedDistribution(
                stream_name=stream_name,
                family=family,
                params=params,
                ks_stat=float(ks_stat),
                ks_pvalue=float(ks_pval),
                chi2_stat=chi2_stat,
                chi2_pvalue=chi2_pval,
                ad_stat=ad_stat,
                aic=aic,
                sample_mean=sample_mean,
                sample_std=sample_std,
                n_samples=len(arr),
            )
        )

    results.sort(key=lambda r: (r.aic, r.ks_stat))
    return results


def select_best_distribution(
    data: np.ndarray | pd.Series | list[float], stream_name: str = "stream", alpha: float = 0.05
) -> FittedDistribution:
    """Select the best distribution by GoF pass at significance level alpha, then lowest AIC."""
    candidates = fit_candidate_distributions(data, stream_name=stream_name)
    if not candidates:
        raise RuntimeError(f"No candidate distribution could be fitted for '{stream_name}'.")
    passing = [c for c in candidates if c.ks_pvalue >= alpha]
    pool = passing if passing else candidates
    return min(pool, key=lambda c: (c.aic, c.ks_stat))


def fit_all_streams(csv_path: str | Path) -> tuple[dict[str, FittedDistribution], pd.DataFrame]:
    """Read an observations CSV (columns: stream, value_min) and fit best distributions."""
    df = pd.read_csv(csv_path)
    if not {"stream", "value_min"}.issubset(df.columns):
        raise ValueError("Input CSV must contain 'stream' and 'value_min' columns.")

    best_map: dict[str, FittedDistribution] = {}
    rows: list[dict[str, Any]] = []
    for stream_name, group in df.groupby("stream", sort=False):
        best = select_best_distribution(group["value_min"].to_numpy(), stream_name=str(stream_name))
        best_map[str(stream_name)] = best
        rows.append(best.to_dict())

    return best_map, pd.DataFrame(rows)


def estimate_time_varying_rates(
    arrival_timestamps_min: np.ndarray | list[float], bin_width_min: float = 60.0
) -> pd.DataFrame:
    """Estimate piecewise-constant arrival rates (lots/hour) across time bins."""
    ts = np.sort(np.asarray(arrival_timestamps_min, dtype=float))
    if len(ts) == 0:
        return pd.DataFrame(columns=["bin_start_min", "bin_end_min", "count", "rate_per_hour"])

    max_t = float(np.max(ts))
    edges = np.arange(0.0, max_t + bin_width_min, bin_width_min)
    if len(edges) < 2:
        edges = np.array([0.0, bin_width_min])
    counts, _ = np.histogram(ts, bins=edges)
    return pd.DataFrame(
        {
            "bin_start_min": edges[:-1],
            "bin_end_min": edges[1:],
            "count": counts,
            "rate_per_hour": counts * (60.0 / bin_width_min),
        }
    )


def save_fitted_report(csv_path: str | Path, output_csv: str | Path) -> pd.DataFrame:
    """Fit all streams in csv_path and write summary diagnostics to output_csv."""
    _, summary_df = fit_all_streams(csv_path)
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    summary_df.to_csv(out, index=False)
    return summary_df
