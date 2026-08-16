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
from .roundtrip import (
    PointCloud,
    as_cloud,
    first_byte_difference,
    reconstruction_fidelity,
    verify_roundtrip,
)


def _curve(n=6):
    rate = np.geomspace(0.1, 2.0, n)
    quality = 30 + 8 * np.log10(rate / rate[0])  # smooth, monotone
    return rate, quality


# --- toy codecs, each built to fail exactly one round-trip check -------------
# A verification harness is only worth having if it catches what it claims to.
# These are a few lines of quantise-and-deflate; there is no real codec here.

_HEADER = b"TOY1"
_WIDTH_TAG = {np.dtype(np.int16): 0, np.dtype(np.int32): 1}


def _toy_cloud(n=200, seed=0):
    rng = np.random.default_rng(seed)
    return PointCloud(rng.integers(0, 1024, size=(n, 3)).astype(np.int32),
                      rng.integers(0, 256, size=(n, 3)).astype(np.int32))


def _encode_ok(cloud) -> bytes:
    import zlib
    c = as_cloud(cloud)
    attrs = c.attributes if c.attributes is not None else np.zeros((len(c.geometry), 0),
                                                                   dtype=np.int32)
    head = np.array([len(c.geometry), attrs.shape[1]], dtype=np.int32).tobytes()
    body = (np.asarray(c.geometry, dtype=np.int32).tobytes()
            + np.asarray(attrs, dtype=np.int32).tobytes())
    return _HEADER + head + zlib.compress(body, 6)


def _decode_ok(bits: bytes) -> PointCloud:
    import zlib
    n, k = np.frombuffer(bits[4:12], dtype=np.int32)
    body = np.frombuffer(zlib.decompress(bits[12:]), dtype=np.int32)
    return PointCloud(body[:n * 3].reshape(n, 3),
                      body[n * 3:].reshape(n, k) if k else None)


def _encode_nondeterministic(cloud) -> bytes:
    """Unseeded nonce: stands in for an unseeded RNG or a hash-ordered dict."""
    nonce = int(np.random.default_rng().integers(0, 2 ** 31))
    return _encode_ok(cloud) + nonce.to_bytes(8, "little")


def _decode_nondeterministic(bits: bytes) -> PointCloud:
    return _decode_ok(bits[:-8])


def _encode_tagged(cloud) -> bytes:
    """Header field the decoder discards: perfect reconstruction, drifting stream."""
    tag = _WIDTH_TAG.get(np.asarray(as_cloud(cloud).geometry).dtype, 1)
    return bytes([tag]) + _encode_ok(cloud)


def _decode_tagged(bits: bytes) -> PointCloud:
    return _decode_ok(bits[1:])  # always int32; the tag is lost


def _decode_offbyone(bits: bytes) -> PointCloud:
    c = _decode_ok(bits)
    geom = np.array(c.geometry, copy=True)
    geom[137, 1] += 1
    return PointCloud(geom, c.attributes)


def _encode_quantised(step=8):
    def encode(cloud):
        c = as_cloud(cloud)
        q = (np.asarray(c.geometry, dtype=np.int32) // step) * step
        return _encode_ok(PointCloud(q, c.attributes))
    return encode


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

    def expect(name, cond, detail=""):
        nonlocal failures
        failures += 0 if cond else 1
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}{': ' + detail if detail else ''}")

    cloud = _toy_cloud()

    print("roundtrip (locating the first difference):")
    expect("identical streams", first_byte_difference(b"abcd", b"abcd") is None)
    expect("differing byte located", first_byte_difference(b"abcd", b"abXd") == 2)
    expect("prefix located", first_byte_difference(b"abc", b"abcd") == 3)

    print("roundtrip (a correct codec passes everything):")
    good = verify_roundtrip(_encode_ok, _decode_ok, cloud, label="toy lossless")
    expect("all checks pass", good.ok, str(len(good.checks)) + " checks")

    print("roundtrip (each check catches a codec built to fail it):")
    # A nonce breaks determinism *and* re-encode, which is correct: both checks
    # should fire, so this asserts membership rather than an exact failure list.
    bad = verify_roundtrip(_encode_nondeterministic, _decode_nondeterministic, cloud)
    names = [c.check for c in bad.failures]
    expect("catches a nondeterministic encoder", "encoder_determinism" in names)
    caught = next(c for c in bad.failures if c.check == "encoder_determinism")
    expect("divergence located in the trailing nonce",
           caught.location is not None and caught.location >= bad.bitstream_bytes - 8,
           f"byte {caught.location} of {bad.bitstream_bytes}")

    # Perfect reconstruction, drifting bitstream: the case a reconstruction-only
    # test calls correct. This is why reencode_bit_exactness exists.
    narrow = PointCloud(_toy_cloud(120, seed=1).geometry.astype(np.int16))
    expect("metadata-drift codec reconstructs perfectly",
           reconstruction_fidelity(narrow, _decode_tagged(_encode_tagged(narrow))).ok)
    drift = verify_roundtrip(_encode_tagged, _decode_tagged, narrow)
    expect("catches metadata drift anyway",
           [c.check for c in drift.failures] == ["reencode_bit_exactness"])
    expect("drift located at the tag byte", drift.failures[0].location == 0)

    off = verify_roundtrip(_encode_ok, _decode_offbyone, cloud)
    wrong = [c for c in off.failures if c.check == "reconstruction_fidelity"]
    expect("locates a single wrong point exactly",
           bool(wrong) and wrong[0].location == 137)

    print("roundtrip (lossy is fine; unstable is not):")
    q8 = _encode_quantised(8)
    expect("lossy codec fails a lossless claim",
           not verify_roundtrip(q8, _decode_ok, cloud, lossless=True).ok)
    expect("lossy codec passes with no claim made",
           verify_roundtrip(q8, _decode_ok, cloud, lossless=False).ok)
    expect("lossy codec passes within its stated tolerance",
           verify_roundtrip(q8, _decode_ok, cloud, lossless=False, atol=8).ok)

    print("roundtrip (context agreement):")
    expect("two agreeing contexts pass",
           verify_roundtrip(_encode_ok, _decode_ok, cloud, contexts=[_encode_ok]).ok)
    expect("two disagreeing contexts are caught",
           not verify_roundtrip(_encode_ok, _decode_ok, cloud, contexts=[q8]).ok)

    print("SELFTEST", "PASS" if failures == 0 else f"FAIL ({failures})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
