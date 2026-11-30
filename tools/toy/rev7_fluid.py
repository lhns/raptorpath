"""Three-knobs 15.13: R7' (toy2.wait_limit_w7) against R5 and R7 in every cell 15.12 checked.  Fluid predictors only (rev6_fluid's t* calibration, rev5_hedge's
OV-end(E) model); reads nothing, runs nothing.

    python rev7_fluid.py            # every table of 15.13.4 (about a minute)
    python rev7_fluid.py --quick    # without the OV-end(E) spans

R7  (15.11.2):  y = delta t_ov ln(1 + c / (xb o)) / c                (the onset t1, the ramp kept by choice in 15.12.2)
R7' (15.13):    y = delta (t_ov - R)+ S,  S = toy2.secant_odds        (the same odds; the age the estimator has evidenced; both corners arithmetic)
"""
import math
import sys

import numpy as np

import rev5_hedge as H
import toy2
from rev6_fluid import F_OVER_L, L, MEASURED, O, R, STORED_P50, T_END, T_START, XB, t_star

BAR_P50, BAR_SHARE = 0.0086, 0.0096          # 15.12.1's bars at T = 0.4 against the no-queue arm
EQ_SHARE_B5, EQ_BAR = -0.0067, 0.05 * (1 - 0.8247)   # the engine-queue arm (results-rev6 C05, delta 0.05): B'' share against it, and its share bar
NQ_SHARE_B5 = -0.0055                                   # B'' share against the no-queue arm at delta 0.05 (15.10.1, measured)
TS = {T: sum(t_star(T, d, p) for d, p in m.items()) / len(m) for T, m in MEASURED.items()}


def law5(T, d, t, xb=XB, o=O, r=R):
    c = max(T - r, 0.0)
    return (c / xb) / max(1.0, d * t / (c + xb * o))


def law7(T, d, t, xb=XB, o=O, r=R):
    c = max(T - r, 0.0)
    return (c / xb) / max(1.0, d * t * math.log1p(c / (xb * o)) / c)


def law7p(T, d, t, xb=XB, o=O, r=R):
    return toy2.wait_limit_w7(T, r, o, d, xb, t)


def onset(law, T, d, xb=XB, o=O, r=R):
    """First overload age with w < c / xb (bisection on the law itself, so it reads each form's own onset)."""
    c = max(T - r, 0.0)
    lo, hi = 0.0, 1e6
    for _ in range(200):
        m = 0.5 * (lo + hi)
        lo, hi = (m, hi) if law(T, d, m, xb, o, r) >= c / xb else (lo, m)
    return hi


def descent(f, T, d):
    return F_OVER_L * (f(T, d, T_START) - f(T, d, T_END)) / L


def np_law(form):
    """Vectorised laws for rev5_hedge.b_arm (signature w(T, d, x, t_ov), x and t_ov arrays or floats)."""
    def w(T, d, x, t_ov):
        c = max(T - R, 0.0)
        xb = np.maximum(x, 1.0)
        t = np.maximum(t_ov, 0.0)
        if form == "r5":
            y = d * t / (c + xb * O)
        elif form == "r7":
            y = d * t * np.log1p(c / (xb * O)) / c
        else:
            b = xb * O / (c + xb * O)
            y = d * np.maximum(t - R, 0.0) * (np.log(b ** -b) / np.maximum(1.0 - b, toy2.SECANT_FLOOR) / (xb * O))
        return (c / xb) / np.maximum(1.0, y)
    return w


def hedge(form, T, d, E, base="rt"):
    H.w5 = np_law(form)                      # b_arm reads the module's w5; the cache is keyed without the law, so it is cleared per law
    H._B.clear()
    return H.compare(T, d, E, base=base)


def main(quick=False):
    print("T = 0.4, sustained OV-long (rev6_fluid, t* = %.2f s).  p50 against the no-queue arm (+: faster; bar %.4f s); share = R5's model + (law - R5) descent" % (TS[0.4], BAR_P50))
    print("shares are anchored on B''s measured rows at delta 0.05 and moved by each law's descent (13.10.2): share(law, d) = share(R5, 0.05) + D(R5, 0.05) - D(law, d)")
    print("| delta | onset R5 / R7 / R7' (s) | R5 | R7 | R7' | R7' - R5 share | R7' share vs no-queue (bar %.4f) | R7' word vs no-queue | R7' share vs engine-queue (bar %.4f) |" % (BAR_SHARE, EQ_BAR))
    print("|---|---|---|---|---|---|---|---|---|")
    for d in (0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.043, 0.045, 0.05, 0.06, 0.07, 0.078, 0.1, 0.118, 0.5, 50.0):
        p = {n: STORED_P50 - (O + f(0.4, d, TS[0.4])) for n, f in (("5", law5), ("7", law7), ("7p", law7p))}
        ds = descent(law5, 0.4, d) - descent(law7p, 0.4, d)
        mv = descent(law5, 0.4, 0.05) - descent(law7p, 0.4, d)
        sn = NQ_SHARE_B5 + mv
        worse, better = p["7p"] < -BAR_P50 or sn < -BAR_SHARE, p["7p"] > BAR_P50 or sn > BAR_SHARE
        word = "trade" if worse and better else "worse" if worse else "dominates" if better else "equivalent"
        print("| %g | %.3f / %.3f / %.3f | %+.3f | %+.3f | %+.3f | %+.4f | %+.4f | %s | %+.4f |" % (
            d, onset(law5, 0.4, d), onset(law7, 0.4, d), onset(law7p, 0.4, d), p["5"], p["7"], p["7p"], ds, sn, word, EQ_SHARE_B5 + mv))
    print("\nT = 1 and 2 (reported only): p50 (s) and steady share (law - R5)")
    for T in (1.0, 2.0):
        for d in (0.05, 0.1, 0.118):
            print("T = %g delta %g: p50 R5 %.3f, R7 %.3f, R7' %.3f; share R7 - R5 %+.4f, R7' - R5 %+.4f" % (
                T, d, O + law5(T, d, TS[T]), O + law7(T, d, TS[T]), O + law7p(T, d, TS[T]),
                descent(law5, T, d) - descent(law7, T, d), descent(law5, T, d) - descent(law7p, T, d)))
    print("\nOV-long-v (delta 0.005; c = T - 0.105, xb 1.226, o 0.095): onsets (s) against the cell's t_ov <= 38.75 s")
    for T in (0.4, 0.6, 1.0, 2.0, 3.0):
        k = dict(xb=1.226, o=0.095, r=0.105)
        print("T = %g: R5 %.1f, R7 %.1f, R7' %.1f" % (T, onset(law5, T, 0.005, **k), onset(law7, T, 0.005, **k), onset(law7p, T, 0.005, **k)))
    print("\nCL drain at delta 50 (c/xb = 1.981 at T = 2, xb 1.0007, o 0.018, R = T - c): onsets and y at the observed 14 ms false episode")
    for T in (0.4, 2.0):
        k = dict(xb=1.0007, o=0.018, r=0.0176)
        c = T - 0.0176
        for n, f in (("R5", law5), ("R7", law7), ("R7'", law7p)):
            w = f(T, 50.0, 0.014, **k)
            print("T = %g %s: onset %.1f ms, w(14 ms) / (c / xb) = %.3f, effective y = %.2f" % (T, n, 1e3 * onset(f, T, 50.0, **k), w / (c / 1.0007), (c / 1.0007) / w))
    if quick:
        return
    print("\nrev5_hedge, T = 0.4 against the no-queue arm (rt): sustained (E = 40) and OVEND6-c (E = 6); words on the registered reader")
    print("| delta | E = 40: R5 / R7 / R7' | p50 R7' - rt (s) | share R7' - rt | E = 6 (OVEND6-c): R5 / R7' | R7' word over E (OV-end family) |")
    print("|---|---|---|---|---|---|")
    Et = [E for E in (3.0 + 0.5 * k for k in range(75)) if E > H.h1_of(0.4) + 0.25]
    for d in (0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.078, 0.1, 0.118):
        s = {f: hedge(f, 0.4, d, H.RUN) for f in ("r5", "r7", "r7p")}
        e6 = {f: hedge(f, 0.4, d, 6.0) for f in ("r5", "r7p")}
        H.w5 = np_law("r7p")
        H._B.clear()
        sp = H.spans([(E, H.compare(0.4, d, E)["w"]) for E in Et]) if d in (0.02, 0.05, 0.078, 0.1) else "-"
        print("| %g | %s / %s / %s | %+.3f | %+.4f | %s / %s | %s |" % (d, s["r5"]["w"], s["r7"]["w"], s["r7p"]["w"], s["r7p"]["dp"], s["r7p"]["ds"],
                                                                 e6["r5"]["w"], e6["r7p"]["w"], sp))


if __name__ == "__main__":
    main(quick="--quick" in sys.argv)
