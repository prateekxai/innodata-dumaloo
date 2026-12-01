"""Wilson intervals and the cluster bootstrap by base scene (rules.md 9.2).

The 8 variants of a scene are correlated, so every interval on an effect resamples whole scenes.
Bootstrap randomness comes from an explicit PCG64 generator with a fixed seed (rules.md 4.1).
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from ..core.seeds import np_rng
from ..core.vtf_adapter import wilson as vtf_wilson


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval (vtf `evidence/audit.py::wilson`)."""
    return vtf_wilson(k, n)


def rate(k: int, n: int) -> dict[str, float | int | None]:
    lo, hi = wilson(k, n)
    return {"correct": k, "n": n, "acc": round(k / n, 4) if n else None, "lo": round(lo, 4), "hi": round(hi, 4)}


def cluster_bootstrap(
    matrix: np.ndarray, stat: Callable[[np.ndarray], np.ndarray], resamples: int = 2000, seed: int = 20261201
) -> np.ndarray:
    """Bootstrap a statistic of a (scenes x cells) matrix of 0/1/NaN by resampling scenes.

    `stat` maps a (B, scenes, cells) array to (B, k). Returns the (resamples, k) draws.
    """
    gen = np_rng(seed)
    n = matrix.shape[0]
    idx = gen.integers(0, n, size=(resamples, n))
    draws = matrix[idx]  # (B, n, cells)
    return stat(draws)


def percentile_ci(draws: np.ndarray, level: float = 0.95) -> tuple[np.ndarray, np.ndarray]:
    lo = np.nanpercentile(draws, 100 * (1 - level) / 2, axis=0)
    hi = np.nanpercentile(draws, 100 * (1 + level) / 2, axis=0)
    return lo, hi


def clean(x: float) -> float | None:
    """JSON-safe float: None for NaN or infinity."""
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), 4)
