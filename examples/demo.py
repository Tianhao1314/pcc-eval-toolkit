"""Generate the README demo figure from synthetic (but realistic) RD data.

Two fictional codecs vs an anchor on three fictional sequences, plus a
fixed-rate codec contributing a single operating point per sequence — the
case where BD-rate must refuse and matched-quality takes over.

Run:  python examples/demo.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))  # run without install

import numpy as np

from pcc_eval.bdrate import bd_rate
from pcc_eval.matched import matched_quality_ratio
from pcc_eval.plot import plot_rd

rng = np.random.default_rng(7)
SEQS = ["seq-A (texture-heavy)", "seq-B (smooth)", "seq-C (chroma-hard)"]


def make_curve(base_q, gain, n=7, rate_span=(0.08, 2.2), jitter=0.03):
    rate = np.geomspace(*rate_span, n)
    quality = base_q + gain * np.log10(rate / rate[0]) + rng.normal(0, jitter, n)
    return rate.tolist(), quality.tolist()


anchor, better, single = {}, {}, {}
for i, s in enumerate(SEQS):
    base = 31 + 2.5 * i
    anchor[s] = make_curve(base, 8.0)
    # "better" codec: ~12% cheaper rate at equal quality
    r, q = make_curve(base, 8.0)
    better[s] = ([x * 0.88 for x in r], q)
    # fixed-rate codec: one point, slightly above anchor quality range midpoint
    mid_r, mid_q = anchor[s][0][4] * 1.05, anchor[s][1][4] + 0.15
    single[s] = ([mid_r], [mid_q])

plot_rd(
    anchor,
    {"learned-v2": better, "fixed-rate": single},
    out_path="examples/demo_rd.png",
    anchor_label="G-PCC-like anchor",
    title="pcc-eval-toolkit demo — BD where honest, refusal where not (synthetic data)",
)

print("panel BD / matched-quality summary:")
for s in SEQS:
    res = bd_rate(*anchor[s], *better[s])
    print(f"  {s:24s} learned-v2 BD: {res.value:+.2f}%")
    mq = matched_quality_ratio(anchor[s][0], anchor[s][1],
                               (single[s][0][0], single[s][1][0]))
    tag = f"{mq.ratio_percent:+.2f}% rate at matched quality" if mq.ok else str(mq)
    print(f"  {s:24s} fixed-rate  : {tag}")
print("figure written to examples/demo_rd.png")
