"""Closed-loop fluid model of the c8 split, round-2 redesign (sim-c8-honest-inputs.md §5.5). Supersedes fluid2.py.

Usage: python -I fluid3.py > fluid3.out
Per static store W it solves for the fast leg's queue q (ms) and the slow-leg share S:
  (1) placement's softmax:  S = 1 / (1 + exp((c_1 - c_0)/T)),  c_i = (load_i + (1/2 + eps_i)·what_i)/ref + eps_i/(1 - eps_i),
      ref = min(s_0, s_1)                                   (place.rs / path.rs, as fluid2.py)
  (2) Little at a static W: W - R = lam_0·s_0 + lam_1·s_1, lam_1 = lam_0·S/(1 - S)
with s_0 = 16.5 + q, what_0 = s_0 - 1.5, s_1 = 47, what_1 = 45 ms, eps = 0.003 / 0.012. Below saturation q = 0 and
lam_0 < L0; once the fast leg saturates lam_0 = L0 and q > 0. Both regimes are 1-D roots (bisection), so every
point either closes both equations or is flagged '*' (the slow leg would exceed its link, L1).

Inputs, re-taken from the round-1 rows (review of the round-2 registration, 2026-12-02; chk.py on round 1):
  R   = 38 symbols, the Little residual W - sum lam_i·s_i, measured 35-42 at W 192-320 (fluid2 used 25)
  L0  = 9 700 /s, the fast leg's saturated source rate, measured 9 610-9 830 at W 288-448 (fluid2 used 9 538)
  L1  = 1 908 /s, the slow leg's link source rate (cap)
  the count each arm's load term reads, as measured I/(lam·s) per leg at W 192-384:
     M  : fast 0.50 x, slow 0.22 x  (main's count, multiplicative)
     MW : fast 0.54 x, slow 0.16 x
     F, FW, FWX: fast 1.07 x (measured 1.06-1.11); slow lam_1·s_1 + a with a = 15 symbols (measured I_1 - lam_1·s_1
         = 7-35: an additive offset, likely recovery sends, not a factor; fluid2 used 1.6 x)
  window: Copa (620 / 1 300, round-1 scw medians) for M and F, the oracle 152.6 / 95.4 for MW, FW, FWX.
  load-term form: shipped (I/W)·s, or excess ((I - W)+/W)·s for FWX.
Goodput is read as the source rate: gp/ctl = (lam_0 + lam_1) / C with C = 11 360 /s, the round-1 W 2048 median of
lam_0 + lam_1 over the four arms (11 215-11 567). W95 is the W where gp/ctl reaches 0.95, on a 4-symbol W grid.
Sensitivity: R in {35, 42}, L0 in {9 610, 9 830}, a in {8, 35}, one at a time; the band printed is min-max over
the central value and those six variants.
"""
import math
import sys

sys.stdout.reconfigure(encoding="utf-8")

EPS = (0.003, 0.012)
L1 = 1908.0
C = 11360.0
S1, WH1 = 47.0, 45.0
ORACLE = (152.6, 95.4)
COPA = (620.0, 1300.0)
P0 = dict(R=38.0, L0=9700.0, a=15.0)
ARMS = {  # fast factor, slow (kind, value), window, form, T
    "M": (0.50, ("mul", 0.22), COPA, "shipped", 0.15),
    "MW": (0.54, ("mul", 0.16), ORACLE, "shipped", 0.15),
    "F": (1.07, ("add", None), COPA, "shipped", 0.15),
    "FW": (1.07, ("add", None), ORACLE, "shipped", 0.15),
    "FWX": (1.07, ("add", None), ORACLE, "excess", 0.15),
    "MW-T0.30": (0.54, ("mul", 0.16), ORACLE, "shipped", 0.30),
    "MW-T0.60": (0.54, ("mul", 0.16), ORACLE, "shipped", 0.60),
    "FWX-T0.30": (1.07, ("add", None), ORACLE, "excess", 0.30),
    "FWX-T0.60": (1.07, ("add", None), ORACLE, "excess", 0.60),
    "FWX-T0.075 (model only, not run)": (1.07, ("add", None), ORACLE, "excess", 0.075),
    "MW-T0.075 (model only, not run)": (0.54, ("mul", 0.16), ORACLE, "shipped", 0.075),
}
CELLS = (192, 224, 256, 272, 288, 304, 320, 336, 384, 448)


def share(q, lam0, lam1, arm, p):
    k0, (kind, k1), win, form, T = ARMS[arm]
    s = (16.5 + q, S1)
    wh = (s[0] - 1.5, WH1)
    I = (k0 * lam0 * s[0] * 1e-3, (k1 * lam1 * s[1] * 1e-3) if kind == "mul" else (lam1 * s[1] * 1e-3 + (p["a"] if lam1 > 0 else 0.0)))
    ref = min(s)
    c = []
    for i in (0, 1):
        load = I[i] / win[i] * s[i] if form == "shipped" else max(I[i] - win[i], 0.0) / win[i] * s[i]
        c.append((load + (0.5 + EPS[i]) * wh[i]) / ref + EPS[i] / (1 - EPS[i]))
    return 1.0 / (1.0 + math.exp(min((c[1] - c[0]) / T, 700.0)))


def bisect(f, lo, hi, n=60):
    flo = f(lo)
    for _ in range(n):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def solve(W, arm, p=P0):
    """(S, q, lam0, lam1, flag)."""
    R, L0 = p["R"], p["L0"]

    def lam0_free(S):
        return (W - R) / ((16.5 + S / (1 - S) * S1) * 1e-3)

    # regime 1: fast leg unsaturated (q = 0): S = softmax(S), decreasing in S
    g = lambda S: share(0.0, lam0_free(S), lam0_free(S) * S / (1 - S), arm, p) - S
    S = bisect(g, 1e-6, 0.999)
    lam0 = lam0_free(S)
    if lam0 <= L0:
        lam1 = lam0 * S / (1 - S)
        return S, 0.0, lam0, lam1, "*" if lam1 > L1 else ""

    # regime 2: fast leg saturated (lam0 = L0, q > 0); Little gives lam1(q), softmax rises in q
    def lam1_of(q):
        return max((W - R - L0 * (16.5 + q) * 1e-3) / (S1 * 1e-3), 0.0)

    def f(q):
        l1 = lam1_of(q)
        return share(q, L0, l1, arm, p) - l1 / (L0 + l1)

    qmax = (W - R) / (L0 * 1e-3) - 16.5
    q = bisect(f, 0.0, max(qmax, 0.0))
    lam1 = lam1_of(q)
    return lam1 / (L0 + lam1), q, L0, lam1, "*" if lam1 > L1 else ""


def w95(arm, p=P0):
    prev = None
    for W in range(160, 1024, 4):
        S, q, l0, l1, _ = solve(W, arm, p)
        g = (l0 + l1) / C
        if g >= 0.95:
            if prev is None:
                return float(W)
            return prev[0] + (0.95 - prev[1]) * (W - prev[0]) / (g - prev[1])
        prev = (W, g)
    return float("inf")


def variants():
    yield "central", P0
    for k, vals in (("R", (35.0, 42.0)), ("L0", (9610.0, 9830.0)), ("a", (8.0, 35.0))):
        for v in vals:
            p = dict(P0)
            p[k] = v
            yield f"{k}={v:g}", p


def main():
    print("fluid3: slow-leg share S (fast-leg queue q ms) per W, central inputs; '*' = slow leg above its link")
    print("arm | " + " | ".join(str(w) for w in CELLS) + " | W95")
    for arm in ARMS:
        cells = []
        for W in CELLS:
            S, q, l0, l1, fl = solve(W, arm)
            cells.append(f"{S:.3f} ({q:.1f}){fl}")
        print(f"{arm} | " + " | ".join(cells) + f" | {w95(arm):.1f}")
    print()
    print("bands over the sensitivity variants (min-max of central, R 35/42, L0 9610/9830, a 8/35)")
    rows = {}
    for name, p in variants():
        wm = w95("M", p)
        for arm in ARMS:
            Ss = [solve(W, arm, p) for W in CELLS]
            wx = w95(arm, p)
            r = (wm - wx) / (wm - 272.8) if wm > 290 else float("nan")
            rows.setdefault(arm, []).append((Ss, wx, r, wm))
    for arm, vs in rows.items():
        sb = " | ".join(f"{min(v[0][i][0] for v in vs):.3f}-{max(v[0][i][0] for v in vs):.3f}" for i in range(len(CELLS)))
        qb = " | ".join(f"{min(v[0][i][1] for v in vs):.1f}-{max(v[0][i][1] for v in vs):.1f}" for i in range(len(CELLS)))
        wb = (min(v[1] for v in vs), max(v[1] for v in vs))
        rb = (min(v[2] for v in vs), max(v[2] for v in vs))
        print(f"{arm} S  | {sb}")
        print(f"{arm} q  | {qb}")
        print(f"{arm} W95 {wb[0]:.1f}-{wb[1]:.1f} (central {vs[0][1]:.1f}); r vs the model's own M {rb[0]:.2f}-{rb[1]:.2f} (central {vs[0][2]:.2f})")
    print()
    print("excess-form standing charge with no queue (q = 0): I_0 = 1.07·L0·16.5 ms vs the oracle W_0 = 152.6")
    I0 = 1.07 * P0["L0"] * 16.5e-3
    print(f"  I_0 = {I0:.1f}, I_0/W_0 = {I0 / ORACLE[0]:.3f}, charge ((I_0 - W_0)/W_0)·s_0 = {(I0 - ORACLE[0]) / ORACLE[0] * 16.5:.2f} ms")


if __name__ == "__main__":
    main()
