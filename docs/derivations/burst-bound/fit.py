"""Arithmetic behind docs/derivations/burst-bound.md (no I/O beyond stdout; output: fit.out).

Inputs are copied from committed ledgers:
  * per-datagram client CPU (us/dgram) and the realised mean burst depth b, status section 8 re-run,
    docs/l1-raw/emitscope/rerun-927bb00/score.txt (Bulk hint; arm NEW = per-symbol control, b = 1;
    arm EB0 = batching on, b = eb_depth);
  * the loop time per symbol c_hat (sender busy / source rate) and the RTprop floor (Copa rtp_us minimum), per cell,
    from loop_cost.py (loop_cost.out: store-law-n1 same-session, thread-sk and anchor-diag MAIN rows).
Model (the sentence of section 2.1): cpu(b) = c_s + c_w / b  (per-symbol work plus one wake's overhead per burst).
"""
import math

S8 = {  # cell: (cpu_us_per_dgram at b = 1, at b = depth, depth, N)
    "c1s-400": (22.19, 16.54, 58.61, 1),
    "c1d-400": (48.55, 31.92, 57.79, 2),
    "c2-100":  (39.16, 34.81, 20.46, 1),
    "c8-100":  (65.28, 52.89, 33.29, 2),
}
# loop_cost.out ranges over the MAIN rows of three ledgers: RTprop (s), c_hat (s per emitted symbol)
LOOP = {
    "c1s-400": ((2.23e-3, 2.68e-3), (6.23e-6, 6.71e-6)),
    "c1d-400": ((2.27e-3, 2.45e-3), (8.38e-6, 9.40e-6)),
    "c2-100":  ((10.3e-3, 12.3e-3), (9.38e-6, 16.23e-6)),
    "c8-100":  ((9.0e-3, 10.7e-3), (10.42e-6, 45.15e-6)),
}
R57 = 78.9 / 48.9  # section 57a: realised burst at RWM_EMIT_BURST=256 over that at 64 (W 512, c1s)


def fit(c1, cb, b):
    c_w = (c1 - cb) / (1 - 1 / b)
    return c1 - c_w, c_w


def q_of_delta(d):
    b = min(2.0, max(0.5, 2 ** (-math.log10(d / 0.5) / 2)))
    return (b + 1) / 30, b


print("1. two-arm fit of cpu(b) = c_s + c_w/b (status 8, Bulk)")
fits = {}
for cell, (c1, cb, b, n) in S8.items():
    c_s, c_w = fit(c1, cb, b)
    x = c_w / c_s
    fits[cell] = (c_s, c_w, x)
    e = lambda bb: (c_w / bb) / (c_s + c_w / bb)
    print(f"  {cell:8s} N={n} c_s={c_s:6.2f} us c_w={c_w:6.2f} us x={x:5.3f}  overhead share "
          f"b=16 {e(16):.4f}, 32 {e(32):.4f}, 64 {e(64):.4f}, 512 {e(512):.4f}")

print("\n2. sweep predictions relative to b = 64 (cap-bound cells, Bulk)")
for cell in ("c1s-400", "c1d-400"):
    c_s, c_w, x = fits[cell]
    d64 = S8[cell][2]
    base = c_s + c_w / d64
    row = [f"b={bb}: {100 * ((c_s + c_w / min(bb, d64)) / base - 1):+.2f} %" for bb in (4, 8, 16, 32)]
    lo = (c_s + c_w / (d64 * R57)) / base - 1  # realised depth at 128 between today's and 57a's ratio
    row.append(f"b=128: {100 * lo:+.2f} .. +0.00 %")
    print(f"  CPU/dgram {cell}: " + ", ".join(row))
c_s, c_w, x = fits["c1d-400"]
base = c_s + c_w / S8["c1d-400"][2]
print("  goodput c1d-400 if proportional to 1/CPU (status 8: +41 % for -34 % CPU): "
      + ", ".join(f"b={bb}: {100 * (base / (c_s + c_w / bb) - 1):+.2f} %" for bb in (4, 8, 16, 32)))
for cell in ("c1s-400", "c1d-400"):
    cm = sum(LOOP[cell][1]) / 2
    print(f"  mean ack-delay change from the hold, {cell} (c_hat {cm * 1e6:.1f} us): "
          + ", ".join(f"b={bb}: {-(S8[cell][2] - bb) * cm / 2 * 1e3:+.3f} ms" for bb in (4, 16, 32)))

print("\n3. section 57a check (c1s, b-bar 48.9 -> 78.9): predicted CPU change")
c_s, c_w, x = fits["c1s-400"]
print(f"  predicted {100 * ((c_s + c_w / 78.9) / (c_s + c_w / 48.9) - 1):+.2f} %, measured -1.40 % (17.20 -> 16.96 s/GB)")

print("\n4. q(delta) at the presets and +-2 % nudges (m_q = 1 + q; tau_h = q * RTprop)")
for name, d in (("Realtime", 50.0), ("Auto", 0.5), ("Bulk", 0.005)):
    for f in (0.98, 1.0, 1.02):
        q, b = q_of_delta(d * f)
        print(f"  {name:8s} delta={d * f:9.5f} b={b:.5f} q={q:.6f} m_q={1 + q:.6f}")

print("\n5. tau_h = q * RTprop and its count equivalent tau_h / c_hat (measured ranges)")
for cell, ((r0, r1), (c0, c1)) in LOOP.items():
    out = []
    for name, d in (("RT", 50.0), ("Auto", 0.5), ("Bulk", 0.005)):
        q, _ = q_of_delta(d)
        out.append(f"{name} {q * r0 * 1e6:4.0f}-{q * r1 * 1e6:4.0f} us, b {q * r0 / c1:5.1f}-{q * r1 / c0:5.1f}")
    print(f"  {cell:8s} " + "; ".join(out))
    print(f"  {'':8s} hold of a 64-burst {64 * c0 * 1e3:.2f}-{64 * c1 * 1e3:.2f} ms against Bulk tau "
          f"{0.1 * r0 * 1e3:.2f}-{0.1 * r1 * 1e3:.2f} ms; the 512 backstop binds at Bulk once RTprop >= "
          f"{512 * c0 / 0.1 * 1e3:.0f}-{512 * c1 / 0.1 * 1e3:.0f} ms")
