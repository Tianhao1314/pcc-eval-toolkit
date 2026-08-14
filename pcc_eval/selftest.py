"""Sanity suite with analytically known answers.

Run:  python -m pcc_eval.selftest
Every release of an evaluation tool should be able to prove, in one command,
that identical curves give exactly 0.00% and scaled rates give exactly the
scale factor. If your BD implementation cannot pass these, no number it
produces can be trusted.
"""
from __future__ import annotations

import sys

import numpy as np

from .bdrate import bd_rate, bd_quality
from .matched import matched_quality_ratio


def _curve(n=6):
    rate = np.geomspace(0.1, 2.0, n)
    quality = 30 + 8 * np.log10(rate / rate[0])  # smooth, monotone
    return rate, quality


def main() -> int:
    failures = 0

    def check(name, got, expect, tol=1e-6):
        nonlocal failures
        ok = abs(got - expect) <= tol
        failures += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: got {got:+.4f}, expect {expect:+.4f}")

    r, q = _curve()

    print("bd_rate:")
    check("identical curves", bd_rate(r, q, r, q).value, 0.0)
    check("rate x1.10", bd_rate(r, q, r * 1.10, q).value, 10.0, tol=1e-4)
    check("rate x0.50", bd_rate(r, q, r * 0.50, q).value, -50.0, tol=1e-4)

    print("bd_quality:")
    check("+1 dB shift", bd_quality(r, q, r, q + 1.0).value, 1.0, tol=1e-4)

    print("gates:")
    g = bd_rate(r[:3], q[:3], r, q)
    print(f"  [{'PASS' if not g.ok else 'FAIL'}] refuses <4 anchor points ({g})")
    failures += 0 if not g.ok else 1
    g = bd_rate(r, q, r, q + 100)
    print(f"  [{'PASS' if not g.ok else 'FAIL'}] refuses disjoint quality ranges ({g})")
    failures += 0 if not g.ok else 1

    print("matched_quality:")
    m = matched_quality_ratio(r, q, (float(r[2]) * 1.2, float(q[2])))
    check("point at 1.2x reference rate", m.ratio_percent, 20.0, tol=1e-4)
    m = matched_quality_ratio(r, q, (1.0, q[-1] + 5))
    print(f"  [{'PASS' if not m.ok else 'FAIL'}] refuses extrapolation ({m})")
    failures += 0 if not m.ok else 1

    print("SELFTEST", "PASS" if failures == 0 else f"FAIL ({failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
