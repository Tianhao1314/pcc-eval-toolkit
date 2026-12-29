# Rate–distortion evaluation for compression experiments

[English](README.md) · [简体中文](README.zh-CN.md) · [![selftest](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml)

I built **pcc-eval-toolkit** to answer a recurring question in codec evaluation. If one model gives a single operating point and another gives a curve, which comparisons does the data support?

| Available measurements | Report | Implementation |
| --- | --- | --- |
| Two curves with overlapping quality ranges | BD-rate over the shared interval | [bdrate.py](pcc_eval/bdrate.py) |
| One point inside the reference quality range | Rate difference at that quality | [matched.py](pcc_eval/matched.py) |
| Too few points or no shared interval for BD-rate | Reason the comparison failed | [Analytic checks](pcc_eval/selftest.py) |

![Synthetic rate–distortion curves showing valid and rejected comparisons](examples/demo_rd.png)

## Run the synthetic example

```bash
python -m pip install -e .
python -m pcc_eval.selftest
python examples/demo.py
```

The [demo](examples/demo.py) generates three fictional sequences and writes the plot above. The self-test checks analytic cases and deliberately inconsistent toy codecs.

## Compare a curve and a single point

```python
from pcc_eval.bdrate import bd_rate
from pcc_eval.matched import matched_quality_ratio

rate = [0.1, 0.2, 0.4, 0.8]
psnr = [31, 33, 35, 37]
curve = bd_rate(rate, psnr, [r * 1.1 for r in rate], psnr)
point = matched_quality_ratio(rate, psnr, test_point=(0.18, 33))
print(f"{curve.value:+.1f}%")          # +10.0%
print(f"{point.ratio_percent:+.1f}%")  # -10.0%
assert not bd_rate(rate, psnr, [0.18], [33]).ok
```

The first comparison increases all four rates by 10% at fixed quality. The second uses a single measurement at 33 dB, where the reference spends 0.20 bits per point. The 10% saving applies only at that quality.

By default, BD-rate requires four points per curve and a nonzero common quality interval. The implementation uses Akima interpolation of log-rate against quality. The single-point function interpolates only the reference and rejects out-of-range queries. [plot.py](pcc_eval/plot.py) includes the reason for a rejected metric in the legend.

## Check the codec separately

[roundtrip.py](pcc_eval/roundtrip.py) checks encoder and decoder determinism, reconstruction fidelity, byte-for-byte re-encoding and agreement between optional encoder implementations. Failures identify the first differing byte or point. For deterministic, lossless coding with a canonical bitstream, the full suite can be used as follows.

```python
from pcc_eval.roundtrip import verify_roundtrip

# Supply your own encode(cloud) -> bytes and decode(bits) -> cloud.
report = verify_roundtrip(encode, decode, cloud)
assert report.ok, report.summary()
```

For lossy coding, use `lossless=False` and specify a positive `atol` to test a reconstruction tolerance. With no tolerance the fidelity check is skipped. The suite still tests byte-identical re-encoding, a stricter property than deterministic decoding. A lossy codec can legitimately change the bitstream on a second pass. Interpret each check against the codec's contract.

## License

[MIT](LICENSE)
