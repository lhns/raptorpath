#!/usr/bin/env python3
"""gate-realtime-goodput: G/B goodput against transfer size, from a fixed start-up deficit and a steady ratio.

    python -I curve.py > curve.out

Model (labelled [inferred]; it extrapolates 100 MB rows): T_B(L) = L / v_B, T_G(L) = L / (s * v_B) + D, so
    g(L) = T_B / T_G = 1 / (1/s + D / T_B(L)).
Inputs, all from startup.out / decomp-rt.out [rows]:
- v_B: B's goodput 69.17 Mbit/s (decomp-rt.out median);
- s: the steady source-rate ratio 5-11 s, G/B 0.9947 (p 0.07) or G/Z 0.9816 (p 0.0001); the A/A Z/B reads 1.0134
  (p 0.01), so s is bracketed, not resolved;
- D: the start-up deficit in seconds, the source symbols behind at t = 5 s over G's steady source rate:
  6123 / 17291 = 0.354 s against B, 5785 / 17291 = 0.335 s against Z; the value that reproduces the measured
  0.9723 at 100 MB with s = 0.9947 is 0.268 s (the rest of the row is not exactly steady).
"""
import sys

V_B = 69.17e6 / 8          # bytes/s
SIZES = [100e6, 200e6, 600e6, 1e9, 5e9]


def g(L, s, D):
    return 1.0 / (1.0 / s + D / (L / V_B))


def size_for(target, s, D):
    gap = 1.0 / target - 1.0 / s
    return None if gap <= 0 else D / gap * V_B


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    print("G/B goodput g(L) = 1 / (1/s + D / T_B(L)), T_B = L / 69.17 Mbit/s  [inferred extrapolation]")
    print(f"{'s':>7} {'D s':>6} " + " ".join(f"{L / 1e6:>8.0f}MB" for L in SIZES) + "   size where g = 0.98")
    for s in (0.9947, 0.9816, 1.0):
        for D in (0.268, 0.354):
            L98 = size_for(0.98, s, D)
            print(f"{s:>7.4f} {D:>6.3f} " + " ".join(f"{g(L, s, D):>10.4f}" for L in SIZES) +
                  ("   never (s < 0.98)" if L98 is None else f"   {L98 / 1e6:,.0f} MB"))


if __name__ == "__main__":
    main()
