"""Bjontegaard-Delta metrics with hard validity gates.

BD-rate answers: "over the quality range both codecs cover, how much more
(or less) bitrate does the test codec spend, on average?" It is the standard
scalar for comparing rate-distortion curves in image/video/point-cloud
compression (Bjontegaard, VCEG-M33, 2001).

Design decisions in this implementation:

* **Akima interpolation** in the (quality, log-rate) plane — smoother and
  less overshoot-prone than the classic cubic polynomial fit, and the de
  facto standard in modern evaluation stacks.
* **Hard gates, no silent fallbacks.** A BD number is only produced when
  both curves have >= MIN_POINTS points and their quality ranges overlap.
  Anything else returns a `GateFailure` with the reason. A metric that
  quietly extrapolates from 2 points produces plausible-looking nonsense —
  refusing loudly is a feature.
* **No extrapolation, ever.** Integration happens strictly inside the
  overlapping quality interval.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy.interpolate import Akima1DInterpolator

MIN_POINTS = 4  # Akima needs >=3; we require 4 so no segment is degenerate.

_trapz = getattr(np, "trapezoid", None) or np.trapz  # numpy 2.x renamed trapz -> trapezoid


@dataclass
class GateFailure:
    """Why a BD number was refused. Truthy check: `if result.ok: ...`"""

    reason: str
    ok: bool = False

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"no BD: {self.reason}"


@dataclass
class BDResult:
    value: float  # BD-rate in percent (negative = test codec is better)
    quality_lo: float  # integration interval actually used
    quality_hi: float
    ok: bool = True


def _prep(rate: Sequence[float], quality: Sequence[float]):
    r = np.asarray(rate, dtype=float)
    q = np.asarray(quality, dtype=float)
    if r.shape != q.shape or r.ndim != 1:
        raise ValueError("rate and quality must be 1-D sequences of equal length")
    if np.any(r <= 0):
        raise ValueError("rates must be positive (they are log-transformed)")
    order = np.argsort(q)
    q, r = q[order], r[order]
    if np.any(np.diff(q) <= 0):
        raise ValueError("quality values must be strictly monotonic after sorting")
    return q, np.log10(r)


def bd_rate(rate_anchor, quality_anchor, rate_test, quality_test,
            min_points: int = MIN_POINTS):
    """BD-rate of *test* against *anchor*, in percent.

    Returns a `BDResult`, or a `GateFailure` explaining why the number
    cannot be computed honestly.
    """
    if len(rate_anchor) < min_points:
        return GateFailure(f"anchor has {len(rate_anchor)} points, need >= {min_points}")
    if len(rate_test) < min_points:
        return GateFailure(f"test has {len(rate_test)} points, need >= {min_points}")

    qa, la = _prep(rate_anchor, quality_anchor)
    qt, lt = _prep(rate_test, quality_test)

    lo, hi = max(qa[0], qt[0]), min(qa[-1], qt[-1])
    if lo >= hi:
        return GateFailure(
            f"no quality overlap (anchor {qa[0]:.2f}-{qa[-1]:.2f} vs test {qt[0]:.2f}-{qt[-1]:.2f})"
        )

    fa = Akima1DInterpolator(qa, la)
    ft = Akima1DInterpolator(qt, lt)
    grid = np.linspace(lo, hi, 1000)
    avg_diff = float(_trapz(ft(grid) - fa(grid), grid) / (hi - lo))
    return BDResult(value=(10.0 ** avg_diff - 1.0) * 100.0, quality_lo=lo, quality_hi=hi)


def bd_quality(rate_anchor, quality_anchor, rate_test, quality_test,
               min_points: int = MIN_POINTS):
    """BD-PSNR analogue: average quality difference over the shared log-rate range."""
    if len(rate_anchor) < min_points:
        return GateFailure(f"anchor has {len(rate_anchor)} points, need >= {min_points}")
    if len(rate_test) < min_points:
        return GateFailure(f"test has {len(rate_test)} points, need >= {min_points}")

    qa, la = _prep(rate_anchor, quality_anchor)
    qt, lt = _prep(rate_test, quality_test)
    # invert axes: quality as a function of log-rate
    oa, ot = np.argsort(la), np.argsort(lt)
    la, qa = la[oa], qa[oa]
    lt, qt = lt[ot], qt[ot]
    if np.any(np.diff(la) <= 0) or np.any(np.diff(lt) <= 0):
        return GateFailure("rate values are not strictly monotonic in quality")

    lo, hi = max(la[0], lt[0]), min(la[-1], lt[-1])
    if lo >= hi:
        return GateFailure("no rate overlap")

    fa = Akima1DInterpolator(la, qa)
    ft = Akima1DInterpolator(lt, qt)
    grid = np.linspace(lo, hi, 1000)
    avg = float(_trapz(ft(grid) - fa(grid), grid) / (hi - lo))
    return BDResult(value=avg, quality_lo=lo, quality_hi=hi)
