"""Three-knobs 15.14 (Q24): R8, R7' with the onset at t1 / 2, against R7' and the no-queue arm.  Fluid predictors only (rev6_fluid's t* calibration,
rev5_hedge's OV-end(E) model, the same machinery as rev7_fluid); reads nothing, runs nothing, never calls toy2.run.

    python q24_fluid.py            # every table of 15.14
    python q24_fluid.py --quick    # without the OV-end(E) spans
    python q24_fluid.py --dp       # 15.14.1's dynamic program over every monotone ramp with delta-elasticity <= 1

R8 (15.14.2):  y = (1 + 1/kappa) delta (t_ov - R)+ S,  w = (c / xb) / max(1, y)^kappa,  kappa = 1 (the gate's SLOPE, a designer choice); S = toy2.secant_odds
"""
import math
import sys

import numpy as np

import rev5_hedge as H
import rev7_fluid as F
import toy2
from rev6_fluid import O, R, STORED_P50, XB


def law8(T, d, t, xb=XB, o=O, r=R, kappa=1.0):
    c = max(T - r, 0.0)
    y = (1.0 + 1.0 / kappa) * d * max(t - r, 0.0) * toy2.secant_odds(c, max(1.0, xb), o)
    return (c / max(1.0, xb)) / max(1.0, y) ** kappa


def np_law8(kappa=1.0):
    def w(T, d, x, t_ov):
        c = max(T - R, 0.0)
        xb = np.maximum(x, 1.0)
        b = xb * O / (c + xb * O)
        S = np.log(b ** -b) / np.maximum(1.0 - b, toy2.SECANT_FLOOR) / (xb * O)
        y = (1.0 + 1.0 / kappa) * d * np.maximum(np.maximum(t_ov, 0.0) - R, 0.0) * S
        return (c / xb) / np.maximum(1.0, y) ** kappa
    return w


def hedge(law, T, d, E):
    H.w5 = law
    H._B.clear()
    return H.compare(T, d, E)


def sustained(name, f):
    """15.13.4's sustained table for one law: p50 at t* against the no-queue arm, share anchored on B''s measured row (13.10.2)."""
    print("\n%s, T = 0.4 sustained OV-long (t* = %.2f s)" % (name, F.TS[0.4]))
    print("| delta | onset (s) | p50 vs no-queue (s) | share vs no-queue | word | share vs engine-queue |")
    print("|---|---|---|---|---|---|")
    for d in (0.005, 0.01, 0.0155, 0.02, 0.022, 0.025, 0.03, 0.04, 0.05, 0.06, 0.078, 0.1, 0.118, 0.5, 50.0):
        p = STORED_P50 - (O + f(0.4, d, F.TS[0.4]))
        mv = F.descent(F.law5, 0.4, 0.05) - F.descent(f, 0.4, d)
        sn = F.NQ_SHARE_B5 + mv
        worse, better = p < -F.BAR_P50 or sn < -F.BAR_SHARE, p > F.BAR_P50 or sn > F.BAR_SHARE
        word = "trade" if worse and better else "worse" if worse else "dominates" if better else "equivalent"
        print("| %g | %.3f | %+.3f | %+.4f | %s | %+.4f |" % (d, F.onset(f, 0.4, d), p, sn, word, F.EQ_SHARE_B5 + mv))


def dp_check(us=(2.517, 110.0), h=0.005):
    """Maximise sum V(f(k), k) dln k over ramps with g = ln(1 - f) non-increasing and dg/dln k >= -1 (elasticity <= 1), from f = 0 at k = 0.05; print the onset."""
    for u in us:
        a, Lu = u / (1 + u), math.log1p(u)
        K = np.exp(np.arange(math.log(0.05), math.log(500.0), h))
        gs = -np.arange(0, 7.0, h)
        val, stay = np.zeros(gs.size), []
        for k in K[::-1]:
            f = 1 - np.exp(gs)
            down = np.append(val[1:], -1e18)
            s = val >= down
            stay.append(s)
            val = (-np.log(1 - a * f) - f * Lu / k) * h + np.where(s, val, down)
        stay, i, path = stay[::-1], 0, []
        for t in range(K.size):
            path.append(i)
            i += 0 if stay[t][i] else 1
        path = np.array(path)
        j = int(np.argmax(path > 0))
        print("u = %g: onset k = %.3f; past it the ramp takes the steepest step at %.0f %% of grid points" % (u, K[j], 100 * np.mean(np.diff(path[j:]) > 0)))


def main(quick=False):
    laws = (("R7'", F.law7p, F.np_law("r7p")), ("R8 (kappa 1)", law8, np_law8(1.0)),
            ("R8 kappa 2 (reported only)", lambda T, d, t, xb=XB, o=O, r=R: law8(T, d, t, xb, o, r, kappa=2.0), np_law8(2.0)))
    for n, f, _ in laws:
        sustained(n, f)
    print("\nCL drain, delta 50 (xb 1.0007, o 0.018, R 0.0176): onset against the observed 14 ms false episode")
    for T in (0.4, 2.0):
        for n, f, _ in laws[:2]:
            print("T = %g %s: onset %.1f ms" % (T, n, 1e3 * F.onset(f, T, 50.0, xb=1.0007, o=0.018, r=0.0176)))
    print("\nFALSE-c (CL-long drain, delta 0.05, T 0.4, xb 1.04, o 0.018): onset (s)")
    for n, f, _ in laws[:2]:
        print("%s: %.2f" % (n, F.onset(f, 0.4, 0.05, xb=1.04, o=0.018, r=0.0176)))
    print("\nOV-long-v (delta 0.005, xb 1.226, o 0.095, R 0.105): onsets (s) against t_ov <= 38.75 s")
    for T in (0.4, 0.6, 1.0, 1.5, 2.0, 3.0):
        print("T = %g: R7' %.1f, R8 %.1f" % (T, F.onset(F.law7p, T, 0.005, xb=1.226, o=0.095, r=0.105), F.onset(law8, T, 0.005, xb=1.226, o=0.095, r=0.105)))
    print("\nOV-end(E), T = 0.4, against the no-queue arm (rt); E = 10 at delta 0.05, and E = 6 (OVEND6-c)")
    for E in (6.0, 10.0):
        for n, _, w in laws[:2]:
            r = hedge(w, 0.4, 0.05, E)
            print("E = %g %s: %s, share %+.4f (bar %.4f), p50 %+.3f s (bar %.4f), on time %+.4f, dU vs rt %+.5f" % (E, n, r["w"], r["ds"], r["bs"], r["dp"], r["bp"], r["dot"], r["dU"]))
    if quick:
        return
    Et = [E for E in (3.0 + 0.5 * k for k in range(75)) if E > H.h1_of(0.4) + 0.25]
    for d in (0.02, 0.05, 0.078):
        for n, _, w in laws[:2]:
            H.w5 = w
            H._B.clear()
            vals = [(E, H.compare(0.4, d, E)) for E in Et]
            print("delta %g %s: %s" % (d, n, H.spans([(E, v["w"]) for E, v in vals])))
            if n.startswith("R8"):
                H.w5 = F.np_law("r7p")
                H._B.clear()
                du = [(E, v["dU"] - H.compare(0.4, d, E)["dU"]) for E, v in vals]
                print("   dU R8 - R7': " + ", ".join("E %g %+.4f" % e for e in du if e[0] in (4.0, 5.0, 6.0, 8.0, 10.0, 14.0, 20.0, 30.0, 40.0)))


if __name__ == "__main__":
    if "--dp" in sys.argv:
        dp_check()
    else:
        main(quick="--quick" in sys.argv)
