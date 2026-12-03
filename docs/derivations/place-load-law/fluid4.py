"""Closed-loop fluid model of the c8 split, successor of fluid3.py (place-load-law.md §3).

Usage: python -I fluid4.py > fluid4.out

What changed from fluid3.py, and why (its round-2 check, place-load-law.md §3.1):
  - the plant. fluid3 gave the fast leg a hard knee (s_0 = 16.5 ms up to L_0, then a free queue) and the slow leg a
    fixed s_1 = 47 ms with no cap. Round 2 shows both legs' echo RTT rising before their rate saturates, and the slow
    leg capping near 1 890 /s with s_1 to 68 ms. fluid4 reads each leg's delay off a measured delay-rate curve: the
    LOWER ENVELOPE of (lam_i, s_i) over every round-2 cell at W <= 448 of all nine arms (cells4.out): the least echo
    RTT at which the simulator has carried that rate, piecewise linear between the envelope's corners, infinite past
    the largest carried rate. It is optimistic by construction: a law that kept the leg ON its envelope would do this
    well; an arm that runs above it (round 2's hot-T arms do) does worse.
  - the law is evaluated at the cell's median state, as decomp4.py shows it fits: the median cost gap D equals
    T*ref*ln((1-S)/S) at the measured S within 1.3 ms in every round-2 cell (decomp4.out); the per-tick mean of the
    softmax over-reads by 1.1-1.6x and is not used.
  - wire RTT w_i = s_i - dwell_i with dwell 1.6 / 2.6 ms (median s_i - w_i over the round-2 cells).
Unchanged: Little at a static store, W - R = lam_0*s_0 + lam_1*s_1 (R = 38, sensitivity 35/42); goodput
gp/ctl = (lam_0 + lam_1)/C, C = 11 319 /s (the round-2 fit; residual within +-0.01 on 83 of 90 cells, worst -0.034);
W95 on a 2-symbol grid.

Law forms (per leg; c_i = E_i/ref + eps_i/(1-eps_i), ref = min s, S = 1/(1 + exp((c_1 - c_0)/T))):
  shipped  E = (I/W)*s + (1/2 + eps)*w
  excess   E = ((I - W)+/W)*s + (1/2 + eps)*w                       (round 2's seam)
  none     E = (1/2 + eps)*w                                         (the load term at 0: K05's B/x where B = 0)
  wait     E = q + (1/2 + eps)*w,          q = (w - w0)+              (honest queue wait, no toll)
  toll     E = q*(1 + lam_hat*q) + (1/2 + eps)*w,  lam_hat = I/s      (q plus its M/M/1 externality, Naor 1969)
Counts: fixed (I_0 = 1.08*lam_0*s_0, I_1 = lam_1*s_1 + 15, round 2's k_0 and a_1), main window arms
(0.53x / 0.17x), M (0.50x / 0.20x, Copa windows 620 / 1 300, round 1's scw medians, not re-taken). Oracle window
152.6 / 95.4. Queue-free wire floor w0 = 16.0 / 50.0 ms: each leg's loop top 2(D + J) under the harness's jitter
law (2 + U[0,6) and 15 + U[0,10) ms one way, no reordering within a leg), the R-hat the oracle window already uses.
With no reordering a leg's delay rises with its rate toward that top (each datagram waits for the slowest one sent
just before it), so a lower floor, e.g. the slow leg's unloaded 43.8 ms, reads that hold as queue: the per-leg
sensitivities run the measured unloaded floors 15.4 / 43.8 ms and one-leg shifts.
Round-1 check: the same laws against round 1's post hoc W95 (power2.out: M 319.4, MW 289.0, F 316.9, FW 312.6).
"""
import math
import sys

sys.stdout.reconfigure(encoding="utf-8")

C = 11319.0
EPS = (0.0033, 0.0115)
DWELL = (1.6, 2.6)
W0FLOOR = (16.0, 50.0)
ORACLE = (152.6, 95.4)
COPA = (620.0, 1300.0)
ENV = (  # (rate /s, echo RTT ms): lower envelope corners, cells4.out (W <= 448, all nine arms)
    [(0.0, 16.0), (6772, 16.0), (7825, 16.2), (9111, 17.0), (9206, 18.0), (9412, 18.5), (9537, 19.0), (9634, 20.0),
     (9797, 20.8), (9825, 22.0), (9861, 25.0), (9889, 32.0)],
    [(0.0, 46.0), (528, 46.0), (768, 47.0), (1287, 48.0), (1453, 50.0), (1598, 51.0), (1669, 52.0), (1764, 53.0),
     (1801, 54.0), (1827, 55.5), (1848, 57.5), (1872, 60.0), (1890, 68.0)],
)
COUNTS = {"fixed": ((1.08, 0.0), (1.0, 15.0)), "mainW": ((0.53, 0.0), (0.17, 0.0)), "M": ((0.50, 0.0), (0.20, 0.0))}
ARMS = {  # name: (form, counts, window, T)
    "M": ("shipped", "M", COPA, 0.15),
    "MW": ("shipped", "mainW", ORACLE, 0.15),
    "F": ("shipped", "fixed", COPA, 0.15),
    "FW": ("shipped", "fixed", ORACLE, 0.15),
    "FWX": ("excess", "fixed", ORACLE, 0.15),
    "MWT30": ("shipped", "mainW", ORACLE, 0.30),
    "MWT60": ("shipped", "mainW", ORACLE, 0.60),
    "FWXT30": ("excess", "fixed", ORACLE, 0.30),
    "FWXT60": ("excess", "fixed", ORACLE, 0.60),
}
MEAS_R1 = {"M": 319.4, "MW": 289.0, "F": 316.9, "FW": 312.6}   # round 1 post hoc (power2.out)
MEAS = {"M": 324.8, "MW": 298.8, "F": 322.2, "FW": 318.7, "FWX": 299.2, "MWT30": 305.4, "MWT60": 319.0,
        "FWXT30": 299.9, "FWXT60": 304.3}   # reg7.out
CAND = {
    "K05 B/x on a link-queued leg (load term 0)": ("none", "fixed", ORACLE, 0.15),
    "honest wait, no toll": ("wait", "fixed", ORACLE, 0.15),
    "TOLL (proposed)": ("toll", "fixed", ORACLE, 0.15),
    "TOLL, T 0.30": ("toll", "fixed", ORACLE, 0.30),
    "TOLL, T 0.075": ("toll", "fixed", ORACLE, 0.075),
    "TOLL, floors 15.4 / 43.8 (measured unloaded)": ("toll", "fixed", ORACLE, 0.15, (15.4, 43.8)),
    "TOLL, floors 16.0 / 43.8": ("toll", "fixed", ORACLE, 0.15, (16.0, 43.8)),
    "TOLL, floors 15.0 / 50.0": ("toll", "fixed", ORACLE, 0.15, (15.0, 50.0)),
    "TOLL, floors 16.0 / 52.0": ("toll", "fixed", ORACLE, 0.15, (16.0, 52.0)),
}
CELLS = (192, 224, 256, 272, 288, 304, 320, 336, 384, 448)


def s_of(leg, lam):
    pts = ENV[leg]
    if lam > pts[-1][0]:
        return math.inf
    for (l0, s0), (l1, s1) in zip(pts, pts[1:]):
        if lam <= l1:
            return s0 + (s1 - s0) * (lam - l0) / (l1 - l0)
    return pts[-1][1]


def plant(W, S, R):
    """Total rate Lam that the store W carries at slow share S, legs on their envelopes."""
    def used(L):
        a, b = s_of(0, (1 - S) * L), s_of(1, S * L)
        return ((1 - S) * L * a + S * L * b) * 1e-3 if math.isfinite(a) and math.isfinite(b) else math.inf
    lo, hi = 0.0, 20000.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if used(mid) <= W - R:
            lo = mid
        else:
            hi = mid
    return lo


def law_share(lam, s, arm):
    form, cnt, win, T = arm[:4]
    floor = arm[4] if len(arm) > 4 else W0FLOOR
    (k0, a0), (k1, a1) = COUNTS[cnt]
    I = (k0 * lam[0] * s[0] * 1e-3 + a0, k1 * lam[1] * s[1] * 1e-3 + (a1 if lam[1] > 0 else 0.0))
    w = (s[0] - DWELL[0], s[1] - DWELL[1])
    ref = min(s)
    c = []
    for i in (0, 1):
        base = (0.5 + EPS[i]) * w[i]
        q = max(w[i] - floor[i], 0.0)
        if form == "shipped":
            load = I[i] / win[i] * s[i]
        elif form == "excess":
            load = max(I[i] - win[i], 0.0) / win[i] * s[i]
        elif form == "none":
            load = 0.0
        elif form == "wait":
            load = q
        elif form == "toll":
            load = q * (1.0 + (I[i] / (s[i] * 1e-3)) * q * 1e-3)
        c.append((load + base) / ref + EPS[i] / (1 - EPS[i]))
    return 1.0 / (1.0 + math.exp(max(min((c[1] - c[0]) / T, 700.0), -700.0)))


def solve(W, arm, R=38.0):
    def state(S):
        L = plant(W, S, R)
        lam = ((1 - S) * L, S * L)
        return L, lam, (s_of(0, lam[0]), s_of(1, lam[1]))

    def g(S):
        L, lam, s = state(S)
        return law_share(lam, s, arm) - S
    lo, hi = 1e-5, 0.5
    if g(lo) < 0:
        S = lo
    elif g(hi) > 0:
        S = hi
    else:
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if g(mid) > 0:
                lo = mid
            else:
                hi = mid
        S = 0.5 * (lo + hi)
    L, lam, s = state(S)
    return S, L / C, s


def best(W, R=38.0):
    """The plant's best split at W: max over S of gp (the split-only bound)."""
    bS, bg = 0.0, 0.0
    for i in range(1, 400):
        S = i / 1000
        g = plant(W, S, R) / C
        if g > bg:
            bS, bg = S, g
    return bS, bg


def w95(fn):
    prev = None
    for W in range(160, 700, 2):
        g = fn(W)
        if g >= 0.95:
            return W if prev is None else prev[0] + (0.95 - prev[1]) * (W - prev[0]) / (g - prev[1])
        prev = (W, g)
    return math.inf


def main():
    print("fluid4: S (gp/ctl) per W; W95 at R 38 [R 35, R 42]")
    print("arm | " + " | ".join(str(w) for w in CELLS) + " | W95 model [R35, R42] | measured | resid")
    res = {}
    for name, arm in list(ARMS.items()) + list(CAND.items()):
        cells = []
        for W in CELLS:
            S, g, s = solve(W, arm)
            cells.append(f"{S:.3f} ({g:.3f})")
        wm = w95(lambda W: solve(W, arm)[1])
        w35 = w95(lambda W: solve(W, arm, 35.0)[1])
        w42 = w95(lambda W: solve(W, arm, 42.0)[1])
        meas = MEAS.get(name)
        tail = f" | {meas} | {meas - wm:+.1f}" if meas else " | - | -"
        if meas:
            res[name] = meas - wm
        print(f"{name} | " + " | ".join(cells) + f" | {wm:.1f} [{w35:.1f}, {w42:.1f}]" + tail)
    print()
    print("split-only bound: the plant's best S and gp/ctl per W (legs on their envelopes)")
    print(" | ".join(f"{W}: S {best(W)[0]:.3f} gp {best(W)[1]:.3f}" for W in CELLS))
    wb = w95(lambda W: best(W)[1])
    print(f"bound W95 = {wb:.1f} [R35 {w95(lambda W: best(W, 35.0)[1]):.1f}, R42 {w95(lambda W: best(W, 42.0)[1]):.1f}]")
    print()
    print("residual measured - model over the nine round-2 arms: " + ", ".join(f"{k} {v:+.1f}" for k, v in res.items()))
    r1 = {k: v - w95(lambda W: solve(W, ARMS[k])[1]) for k, v in MEAS_R1.items()}
    print("round 1 (post hoc W95, power2.out): " + ", ".join(f"{k} {v:+.1f}" for k, v in r1.items()))
    orc = [res["MW"], res["FW"], res["FWX"], r1["MW"], r1["FW"]]
    print(f"  oracle-input T 0.15 arms (MW, FW, FWX r2; MW, FW r1): min {min(orc):+.1f} max {max(orc):+.1f}")
    print(f"  bound + that range: {wb + min(orc):.1f} - {wb + max(orc):.1f}")
    t15 = [res[k] for k in ("M", "MW", "F", "FW", "FWX")]
    print(f"  T 0.15 arms: min {min(t15):+.1f} max {max(t15):+.1f}; all nine: min {min(res.values()):+.1f} max {max(res.values()):+.1f}")


if __name__ == "__main__":
    main()
