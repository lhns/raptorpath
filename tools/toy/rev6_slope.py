"""Three-knobs 15.9: the constant delta-elasticity k a ramp past R5's onset would need to tie / clear today's no-queue Realtime.  Fluid model only (rev6_fluid's
calibration); reads nothing, runs nothing.

    python rev6_slope.py

The family: w = (c / xb) / max(1, y)^k (R5: k = 1; elasticity k past the onset, so a fixed SLOPE in the 2 % gate).  At the reader's median overload age t*,
p50 = o + w(t*); tie: p50 <= 0.172 s; clear: p50 <= 0.172 - 0.0086 s.  k = ln((c / xb) / w_target) / ln(y*), infinite where y* <= 1 (the onset is after t*).
"""
import math

from rev6_fluid import MEASURED, O, R, STORED_P50, XB, t_star

BAR = 0.0086
TS = {T: sum(t_star(T, d, p) for d, p in m.items()) / len(m) for T, m in MEASURED.items()}


def k_needed(T, d, target):
    c = T - R
    y = d * TS[T] / (c + XB * O)
    w = target - O
    if y <= 1.0:
        return math.inf, y
    return math.log((c / XB) / w) / math.log(y), y


def main():
    print("| T | delta | c/(xb o) | y* | k to tie | k to clear the bar | p50 at k = 1.5 |")
    print("|---|---|---|---|---|---|---|")
    for T in (0.4, 1.0, 2.0):
        for d in (0.03, 0.04, 0.05, 0.07, 0.1, 0.118):
            kt, y = k_needed(T, d, STORED_P50)
            kc, _ = k_needed(T, d, STORED_P50 - BAR)
            c = T - R
            p15 = O + (c / XB) / max(1.0, y) ** 1.5
            print("| %g | %g | %.1f | %.3f | %s | %s | %.3f |" % (T, d, c / (XB * O), y, "%.2f" % kt if kt < 1e3 else "inf" if kt == math.inf else ">1000",
                                                              "%.2f" % kc if kc < 1e3 else "inf" if kc == math.inf else ">1000", p15))


if __name__ == "__main__":
    main()
