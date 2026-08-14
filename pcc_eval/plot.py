"""Multi-panel rate-distortion overlay plots with BD annotations.

One panel per sequence plus an average panel; the anchor curve is the
reference (labelled +0.00%), each test codec's legend carries its BD-rate —
or the gate-failure reason, verbatim, when a BD number would be dishonest.
"""
from __future__ import annotations

import math
from typing import Dict, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .bdrate import bd_rate

Curve = Tuple[Sequence[float], Sequence[float]]  # (rates, qualities)

_COLORS = ["#d62728", "#1f77b4", "#2ca02c", "#9467bd", "#8c564b"]


def average_curve(curves: Dict[str, Curve]) -> Curve:
    """Average aligned rate points across sequences (rank-aligned)."""
    n = min(len(c[0]) for c in curves.values())
    rates = np.mean([np.sort(np.asarray(c[0], float))[:n] for c in curves.values()], axis=0)
    quals = np.mean(
        [np.asarray(c[1], float)[np.argsort(c[0])][:n] for c in curves.values()], axis=0
    )
    return rates.tolist(), quals.tolist()


def plot_rd(
    anchor: Dict[str, Curve],
    tests: Dict[str, Dict[str, Curve]],
    out_path: str,
    anchor_label: str = "Anchor",
    xlabel: str = "rate (bpp)",
    ylabel: str = "quality (dB)",
    title: str = "",
    with_average: bool = True,
):
    """Render the overlay figure.

    anchor: {sequence: (rates, qualities)}
    tests:  {codec_name: {sequence: (rates, qualities)}}
    """
    names = list(anchor.keys())
    panels = names + (["average"] if with_average else [])
    cols = min(3, len(panels))
    rows = math.ceil(len(panels) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(5.5 * cols, 4.4 * rows), squeeze=False)
    flat = axes.ravel()

    anchor_all = dict(anchor)
    tests_all = {k: dict(v) for k, v in tests.items()}
    if with_average:
        anchor_all["average"] = average_curve(anchor)
        for k in tests_all:
            tests_all[k]["average"] = average_curve(tests[k])

    for i, seq in enumerate(panels):
        ax = flat[i]
        ra, qa = anchor_all[seq]
        ax.plot(ra, qa, "o-", color="#444444", lw=1.6, ms=4,
                label=f"{anchor_label} (+0.00%)")
        for j, (name, curves) in enumerate(tests_all.items()):
            if seq not in curves:
                continue
            rt, qt = curves[seq]
            res = bd_rate(ra, qa, rt, qt)
            label = f"{name} (BD {res.value:+.2f}%)" if res.ok else f"{name} ({res.reason})"
            style = "s-" if len(rt) > 1 else "s"
            ax.plot(rt, qt, style, color=_COLORS[j % len(_COLORS)], lw=1.6, ms=5, label=label)
        ax.set_title(seq)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.4)
        ax.legend(fontsize=8, loc="lower right")

    for k in range(len(panels), len(flat)):
        flat[k].axis("off")
    if title:
        fig.suptitle(title, fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.96] if title else None)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path
