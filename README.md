# pcc-eval-toolkit

[English](README.md) | [简体中文](README.zh-CN.md)
[![selftest](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml)

**Honest rate-distortion evaluation for compression research: Bjontegaard-Delta metrics with hard validity gates, a defensible single-point metric, and publication-style RD overlay plots.**

Built while reproducing a learned point-cloud attribute compression paper, where I kept needing three things the usual snippets don't give you: BD numbers that *refuse* to exist when the data can't support them, a legitimate way to compare a fixed-rate model (one operating point) against a curve, and plots where every legend entry carries its own verdict.

![demo](examples/demo_rd.png)

## Why gates instead of graceful fallbacks

BD-rate integrates the horizontal distance between two interpolated curves over their **shared quality range**. Two failure modes silently produce plausible-looking garbage:

1. **Too few points.** A cubic through 2–3 points is a guess, not a curve. This toolkit requires ≥ 4 points per side — otherwise you get `GateFailure("test has 1 points, need >= 4")`, printed verbatim into the plot legend.
2. **No overlap.** If the test codec's quality range doesn't intersect the anchor's, any number requires extrapolation. Refused.

The same philosophy applies to the single-point metric: `matched_quality_ratio` interpolates **only on the reference curve** (no assumption about the test codec's curve shape) and refuses when the test point lies outside the reference range. It reports "at this quality, X% more rate" — a statement about one quality level, clearly *not* a BD-rate.

## Quick start

```bash
pip install -e .
python -m pcc_eval.selftest       # analytic sanity suite - must print SELFTEST PASS
python examples/demo.py           # renders the figure above from synthetic data
```

```python
from pcc_eval.bdrate import bd_rate
from pcc_eval.matched import matched_quality_ratio

res = bd_rate(rate_anchor, psnr_anchor, rate_test, psnr_test)
if res.ok:
    print(f"BD-rate {res.value:+.2f}% over quality {res.quality_lo:.1f}-{res.quality_hi:.1f} dB")
else:
    print(res)   # e.g. "no BD: no quality overlap (anchor 30.1-38.2 vs test 39.0-41.5)"

mq = matched_quality_ratio(rate_ref, psnr_ref, test_point=(1.24, 38.4))
```

## What's inside

| Module | What it does |
|---|---|
| `pcc_eval.bdrate` | BD-rate & BD-quality, Akima interpolation in the (quality, log-rate) plane, gate-checked |
| `pcc_eval.matched` | Matched-quality rate ratio for single operating points (interpolation-only, refuses extrapolation) |
| `pcc_eval.plot` | Multi-panel RD overlays: per-sequence + average, BD verdicts (or refusal reasons) in the legend |
| `pcc_eval.selftest` | Analytic ground-truth suite: identical curves → exactly 0.00%, rate ×1.1 → exactly +10%, gate refusals |

## Practices this encodes

- **Self-calibrate before you measure.** `anchor-vs-anchor` must be exactly 0.00% — the selftest makes that a one-command proof, and it should run in CI (it does here).
- **A refused metric is a result.** Point-count tables and refusal reasons tell you *which experiments are still missing* — printing `pts=1, need >= 4` next to a sequence is a roadmap, not an error.
- **Single-point comparisons are allowed but labelled.** Fixed-rate learned codecs are common; comparing them honestly against curves is possible without slope assumptions — as long as the metric never masquerades as a BD-rate.

## License

MIT
