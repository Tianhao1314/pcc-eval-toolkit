"""Round-trip and determinism checks for a codec, with hard failure locations.

An RD point from a codec that cannot reproduce its own bitstream is not a
result. This module answers the questions that come *before* any rate or
distortion number is worth reading. You supply two callables::

    encode(cloud) -> bytes
    decode(bytes) -> cloud

and it checks:

* **encoder determinism** — the same input encoded twice is byte identical.
  An encoder that is not deterministic cannot be conformance tested at all,
  and its rate points are not reproducible, including by you next week.
* **decoder determinism** — the same bitstream decoded twice gives the same
  cloud.
* **bit-exact re-encode** — ``encode(decode(bits)) == bits``, byte for byte.
* **reconstruction fidelity** — the decoded cloud against the input, exactly
  or within a tolerance you state.
* **context agreement** — two encoders you supply (CPU and GPU, two seeds,
  two builds) producing the same bitstream.

Design decisions, matching the rest of this toolkit:

* **Failures carry a location, not just a verdict.** A boolean tells you a bug
  exists, which you already knew. Every failure here reports the byte offset
  of the first differing byte with a hex window either side, or the index of
  the first differing point with the values from both sides.
* **Bit-exact re-encode applies to lossy codecs too.** The reconstruction is
  allowed to differ from the input; re-encoding it is not allowed to change
  the bitstream. When it does, encoder and decoder disagree about internal
  state and will drift further apart over a sequence. This is the check that a
  reconstruction-only test cannot see.
* **Nothing claimed, nothing checked.** For a lossy codec with no stated
  tolerance the reconstruction check is *skipped* rather than quietly passed
  or quietly failed — the same refusal philosophy as the BD gates in
  :mod:`pcc_eval.bdrate`.
* **Reordering counts as a difference.** A codec that returns the right set of
  points in a different order is not round-trip correct.

There is no codec in this module. It compares what you hand it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, NamedTuple, Sequence

import numpy as np

MAX_HEX_WINDOW = 8  # bytes shown either side of a bitstream mismatch


class PointCloud(NamedTuple):
    """Geometry, and optionally attributes, as plain arrays."""

    geometry: np.ndarray
    attributes: np.ndarray | None = None


@dataclass
class CheckFailure:
    """Why a check failed, and where. Truthy check: ``if result.ok: ...``"""

    check: str
    reason: str
    location: int | None = None  # byte offset or point index
    ok: bool = False

    def __str__(self) -> str:
        where = "" if self.location is None else f" [at {self.location}]"
        return f"FAIL {self.check}{where}: {self.reason}"


@dataclass
class CheckPass:
    check: str
    detail: str = ""
    ok: bool = True

    def __str__(self) -> str:
        return f"PASS {self.check}" + (f": {self.detail}" if self.detail else "")


@dataclass
class CheckSkipped:
    """Nothing was claimed, so nothing was checked."""

    check: str
    reason: str
    ok: bool = True
    skipped: bool = True

    def __str__(self) -> str:
        return f"SKIP {self.check}: {self.reason}"


@dataclass
class RoundTripReport:
    """The verdict of :func:`verify_roundtrip`, and every check behind it."""

    label: str = ""
    checks: list = field(default_factory=list)
    bitstream_bytes: int = 0
    n_points: int = 0

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    @property
    def failures(self) -> list:
        return [c for c in self.checks if not c.ok]

    def summary(self) -> str:
        head = (f"{self.label or 'round trip'}: {'PASS' if self.ok else 'FAIL'} "
                f"({self.n_points} points, {self.bitstream_bytes} bytes)")
        return "\n".join([head] + [f"  {c}" for c in self.checks])

    def __str__(self) -> str:
        return self.summary()


# ---------------------------------------------------------------------------
# input coercion
# ---------------------------------------------------------------------------

def as_cloud(obj) -> PointCloud:
    """Coerce the usual ways of holding a point cloud into a :class:`PointCloud`.

    Accepts a ``PointCloud``, a bare ``(N, C)`` array, a
    ``(geometry, attributes)`` pair, a mapping with ``geometry`` and optional
    ``attributes`` keys, or any object carrying ``.geometry``.
    """
    if isinstance(obj, PointCloud):
        geom, attrs = obj.geometry, obj.attributes
    elif isinstance(obj, dict):
        if "geometry" not in obj:
            raise ValueError("mapping has no 'geometry' key")
        geom, attrs = obj["geometry"], obj.get("attributes")
    elif hasattr(obj, "geometry"):
        geom, attrs = obj.geometry, getattr(obj, "attributes", None)
    elif isinstance(obj, (tuple, list)) and len(obj) == 2 and not np.isscalar(obj[0]):
        geom, attrs = obj
    else:
        geom, attrs = obj, None

    geom = np.asarray(geom)
    if geom.ndim != 2:
        raise ValueError(f"geometry must be a 2-D (N, C) array, got shape {geom.shape}")
    if attrs is not None:
        attrs = np.asarray(attrs)
        if attrs.ndim != 2:
            attrs = attrs.reshape(len(attrs), -1)
        if len(attrs) != len(geom):
            raise ValueError(
                f"geometry has {len(geom)} points but attributes has {len(attrs)}")
    return PointCloud(geom, attrs)


def _require_bytes(value, who: str) -> bytes:
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise ValueError(f"{who} must return bytes, got {type(value).__name__}")
    return bytes(value)


# ---------------------------------------------------------------------------
# locating the first difference
# ---------------------------------------------------------------------------

def first_byte_difference(a: bytes, b: bytes) -> int | None:
    """Offset of the first differing byte, or ``None`` if equal.

    If one stream is a prefix of the other, the offset is the length of the
    shorter one.
    """
    if a == b:
        return None
    n = min(len(a), len(b))
    if n:
        d = np.flatnonzero(np.frombuffer(a[:n], dtype=np.uint8)
                           != np.frombuffer(b[:n], dtype=np.uint8))
        if d.size:
            return int(d[0])
    return n


def _hex_window(data: bytes, offset: int, width: int = MAX_HEX_WINDOW) -> str:
    lo = max(0, offset - width // 2)
    chunk = data[lo:lo + width]
    if not chunk:
        return "<past end of stream>"
    return " ".join(f"{b:02x}" for b in chunk) + f"  (from offset {lo})"


def _first_row_mismatch(a: np.ndarray, b: np.ndarray, atol: float):
    if a.dtype.kind in "iub" and b.dtype.kind in "iub" and atol == 0:
        bad = np.flatnonzero(np.any(a != b, axis=1))
    else:
        close = np.isclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float),
                           atol=atol, rtol=0.0, equal_nan=True)
        bad = np.flatnonzero(~np.all(close, axis=1))
    return int(bad[0]) if bad.size else None


def first_point_difference(a, b, atol: float = 0.0):
    """First index at which two clouds differ, as ``(index, description)``.

    Geometry is compared before attributes, and both in the order given:
    reordering counts as a difference.
    """
    ca, cb = as_cloud(a), as_cloud(b)

    if len(ca.geometry) != len(cb.geometry):
        return 0, f"point count differs: {len(ca.geometry)} vs {len(cb.geometry)}"
    if ca.geometry.shape[1] != cb.geometry.shape[1]:
        return 0, (f"geometry has {ca.geometry.shape[1]} columns on one side and "
                   f"{cb.geometry.shape[1]} on the other")

    i = _first_row_mismatch(ca.geometry, cb.geometry, atol)
    if i is not None:
        return i, (f"geometry differs at point {i}: "
                   f"{np.asarray(ca.geometry[i]).tolist()} vs "
                   f"{np.asarray(cb.geometry[i]).tolist()}")

    if (ca.attributes is None) != (cb.attributes is None):
        return 0, "one cloud carries attributes and the other does not"
    if ca.attributes is not None:
        if ca.attributes.shape != cb.attributes.shape:
            return 0, (f"attribute shape differs: {ca.attributes.shape} vs "
                       f"{cb.attributes.shape}")
        i = _first_row_mismatch(ca.attributes, cb.attributes, atol)
        if i is not None:
            return i, (f"attributes differ at point {i}: "
                       f"{np.asarray(ca.attributes[i]).tolist()} vs "
                       f"{np.asarray(cb.attributes[i]).tolist()}")
    return None


# ---------------------------------------------------------------------------
# individual checks
# ---------------------------------------------------------------------------

def encoder_determinism(encode: Callable, cloud, repeats: int = 3):
    """Encoding the same cloud repeatedly must give byte-identical output."""
    if repeats < 2:
        raise ValueError("repeats must be at least 2 to test determinism")
    first = _require_bytes(encode(cloud), "encode")
    for i in range(1, repeats):
        again = _require_bytes(encode(cloud), "encode")
        off = first_byte_difference(first, again)
        if off is not None:
            return CheckFailure(
                "encoder_determinism",
                (f"encode call 1 and call {i + 1} differ at byte {off} of "
                 f"{len(first)}/{len(again)}\n"
                 f"      call 1: {_hex_window(first, off)}\n"
                 f"      call {i + 1}: {_hex_window(again, off)}"),
                location=off)
    return CheckPass("encoder_determinism", f"{repeats} encodes agreed, {len(first)} bytes")


def decoder_determinism(decode: Callable, bitstream: bytes, repeats: int = 3):
    """Decoding the same bitstream repeatedly must give an identical cloud."""
    if repeats < 2:
        raise ValueError("repeats must be at least 2 to test determinism")
    first = decode(bitstream)
    for i in range(1, repeats):
        diff = first_point_difference(first, decode(bitstream))
        if diff is not None:
            idx, why = diff
            return CheckFailure(
                "decoder_determinism",
                f"decode call 1 and call {i + 1} disagree -- {why}", location=idx)
    return CheckPass("decoder_determinism", f"{repeats} decodes agreed")


def reencode_bit_exactness(encode: Callable, decode: Callable, bitstream: bytes):
    """``encode(decode(bits))`` must reproduce ``bits`` byte for byte."""
    again = _require_bytes(encode(decode(bitstream)), "encode")
    off = first_byte_difference(bitstream, again)
    if off is None:
        return CheckPass("reencode_bit_exactness",
                         f"{len(bitstream)} bytes reproduced exactly")
    return CheckFailure(
        "reencode_bit_exactness",
        (f"re-encoded stream differs at byte {off}; original {len(bitstream)} "
         f"bytes, re-encoded {len(again)}\n"
         f"      original:   {_hex_window(bitstream, off)}\n"
         f"      re-encoded: {_hex_window(again, off)}"),
        location=off)


def reconstruction_fidelity(original, decoded, atol: float = 0.0):
    """The decoded cloud against the input, at the stated tolerance.

    This is a conformance bound, not a quality metric. Distortion belongs in
    :mod:`pcc_eval.bdrate`.
    """
    diff = first_point_difference(original, decoded, atol=atol)
    if diff is None:
        how = "exactly" if atol == 0 else f"within atol={atol}"
        return CheckPass("reconstruction_fidelity",
                         f"{len(as_cloud(original).geometry)} points reproduced {how}")
    idx, why = diff
    return CheckFailure("reconstruction_fidelity", f"{why} (atol={atol})", location=idx)


def context_agreement(encode_a: Callable, encode_b: Callable, cloud,
                      label_a: str = "A", label_b: str = "B"):
    """Two encoders on the same input: CPU vs GPU, two seeds, two builds.

    This module cannot manufacture a second context for you, so you pass two
    callables and it compares them byte for byte.
    """
    bits_a = _require_bytes(encode_a(cloud), f"encode ({label_a})")
    bits_b = _require_bytes(encode_b(cloud), f"encode ({label_b})")
    off = first_byte_difference(bits_a, bits_b)
    if off is None:
        return CheckPass("context_agreement",
                         f"{label_a} and {label_b} agreed, {len(bits_a)} bytes")
    return CheckFailure(
        "context_agreement",
        (f"{label_a} and {label_b} differ at byte {off} "
         f"({len(bits_a)} vs {len(bits_b)} bytes)\n"
         f"      {label_a}: {_hex_window(bits_a, off)}\n"
         f"      {label_b}: {_hex_window(bits_b, off)}"),
        location=off)


# ---------------------------------------------------------------------------
# the whole battery
# ---------------------------------------------------------------------------

def verify_roundtrip(encode: Callable, decode: Callable, cloud, *,
                     lossless: bool = True,
                     atol: float = 0.0,
                     repeats: int = 3,
                     contexts: Sequence[Callable] | None = None,
                     label: str = "") -> RoundTripReport:
    """Run every check against one point cloud and return a report.

    ``lossless=False`` drops the claim that the reconstruction equals the
    input; the bit-exact re-encode check still runs and is still the one that
    matters. Give ``atol`` to check a lossy codec against the tolerance it
    actually claims.

    The report is falsy if any check failed, so it reads as an assertion, and
    :meth:`RoundTripReport.summary` prints the location of every failure.
    """
    report = RoundTripReport(label=label)
    report.n_points = len(as_cloud(cloud).geometry)

    report.checks.append(encoder_determinism(encode, cloud, repeats))
    bitstream = _require_bytes(encode(cloud), "encode")
    report.bitstream_bytes = len(bitstream)

    report.checks.append(decoder_determinism(decode, bitstream, repeats))
    report.checks.append(reencode_bit_exactness(encode, decode, bitstream))

    if lossless or atol:
        report.checks.append(
            reconstruction_fidelity(cloud, decode(bitstream), atol=atol))
    else:
        report.checks.append(CheckSkipped(
            "reconstruction_fidelity",
            "lossy codec and no tolerance given; nothing claimed, nothing checked"))

    for i, other in enumerate(contexts or ()):
        report.checks.append(
            context_agreement(encode, other, cloud, "reference", f"context {i + 1}"))

    return report
