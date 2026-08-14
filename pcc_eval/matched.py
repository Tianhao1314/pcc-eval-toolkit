"""Matched-quality rate comparison for single operating points.

Fixed-rate learned codecs produce ONE (rate, quality) point per input —
not enough for BD-rate (which needs two curves). The honest single-point
alternative: interpolate the *reference curve* at the test point's quality
and report the rate ratio.

Rules that keep this metric defensible:

* Interpolation happens **only on the reference curve** — no assumption is
  made about the shape of the test codec's (unknown) curve.
* If the test point's quality lies outside the reference curve's range, the
  metric **refuses** (extrapolation forbidden) instead of guessing a slope.
* The result is a statement about ONE quality level, not an average over a
  range — it must never be presented as a BD-rate.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import Akima1DInterpolator


@dataclass
class MatchedQuality:
    ratio_percent: float  # (rate_test / rate_ref_at_same_quality - 1) * 100
    ref_rate: float       # interpolated reference rate at the test quality
    quality: float
    ok: bool = True


@dataclass
class Refused:
    reason: str
    ok: bool = False


def matched_quality_ratio(ref_rate, ref_quality, test_point):
    """Rate overhead of a single (rate, quality) test point vs a reference curve.

    Parameters
    ----------
    ref_rate, ref_quality : sequences describing the reference curve (>=4 points)
    test_point : (rate, quality) tuple of the codec under test
    """
    r = np.asarray(ref_rate, dtype=float)
    q = np.asarray(ref_quality, dtype=float)
    if len(r) < 4:
        return Refused(f"reference has {len(r)} points, need >= 4")
    order = np.argsort(q)
    q, r = q[order], r[order]

    rate_t, qual_t = float(test_point[0]), float(test_point[1])
    if not (q[0] <= qual_t <= q[-1]):
        return Refused(
            f"test quality {qual_t:.2f} outside reference range "
            f"{q[0]:.2f}-{q[-1]:.2f} (extrapolation forbidden)"
        )

    f = Akima1DInterpolator(q, np.log10(r))
    ref_at_q = 10.0 ** float(f(qual_t))
    return MatchedQuality(
        ratio_percent=(rate_t / ref_at_q - 1.0) * 100.0,
        ref_rate=ref_at_q,
        quality=qual_t,
    )
