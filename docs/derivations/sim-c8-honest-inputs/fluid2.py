"""Closed-loop fluid model of the c8 split under three load-term forms (sim-c8-honest-inputs.md §4.5).

Usage: python -I fluid2.py > fluid2.out
A deliberately small model, fitted to nothing: per static W it solves for the fast leg's queue q (ms) and the
slow-leg share S such that
  (1) placement's softmax gives S:      S = 1 / (1 + exp((c_1 − c_0)/T)),  T = 0.15, ref = min(s_0, s_1)
  (2) Little's law fills the store:     W − R = λ_0·s_0 + λ_1·s_1,  λ_1 = λ_0·S/(1 − S)
with s_0 = 16.5 + q ms (the fast leg's floor in the round-1 rows), ŵ_0 = s_0 − 1.5, s_1 = 47, ŵ_1 = 45 ms
(round-1 medians below the slow leg's own knee), ε = 0.003 / 0.012, R = 25 (the Little residual,
store-coupling.md §2.1), λ_0 ≤ 9 538 and λ_1 ≤ 1 908 /s (the link source rates). The fast leg is
saturated when q > 0; below that q = 0 and λ_0 < 9 538.
In-flight per leg is I_i = λ_i·s_i·k_i, with k = (1, 1) for honest counts and k_1 = 1.6 on the fixed count's slow
leg (round-1 FW: I_1/sout_1 ≈ 1.6 at W 320). Load-term forms, with window W_i:
  shipped  (I_i/W_i)·s_i            W = Copa (scw, round-1 medians ≈ 620 / 1 300) or the oracle 152.6 / 95.4
  excess   ((I_i − W_i)⁺/W_i)·s_i   W = the oracle
Arms: M (shipped, dishonest count I_0 ≈ 0.4·honest, I_1 ≈ 0.3·honest, Copa window), MW (as M, oracle window),
F (shipped, honest count, Copa), FW (shipped, honest, oracle), FWX (excess, honest, oracle).
The model is checked against round 1 (M, MW, F, FW) before its FWX column is read.
"""
import math

T = 0.15
L0, L1 = 9538.0, 1908.0
EPS = (0.003, 0.012)
R = 25.0
ORACLE = (152.6, 95.4)
COPA = (620.0, 1300.0)
ARMS = {  # count factors (leg 0, leg 1) on the honest λ·s, window, form
    "M": ((0.40, 0.30), COPA, "shipped"),
    "MW": ((0.43, 0.20), ORACLE, "shipped"),
    "F": ((0.88, 1.6), COPA, "shipped"),
    "FW": ((0.90, 1.6), ORACLE, "shipped"),
    "FWX": ((0.90, 1.6), ORACLE, "excess"),
}


def costs(q, S, lam0, k, win, form):
    s = (16.5 + q, 47.0)
    w = (s[0] - 1.5, 45.0)
    lam = (lam0, lam0 * S / (1 - S))
    ref = min(s)
    c = []
    for i in (0, 1):
        I = lam[i] * s[i] * 1e-3 * k[i]
        if form == "shipped":
            load = I / win[i] * s[i]
        else:
            load = max(I - win[i], 0.0) / win[i] * s[i]
        c.append((load + (0.5 + EPS[i]) * w[i]) / ref + EPS[i] / (1 - EPS[i]))
    return c


def solve(W, arm):
    k, win, form = ARMS[arm]
    best = None
    # scan q (fast queue) and S on a grid; keep the point where both equations close best
    for qi in range(0, 301):
        q = qi * 0.1
        for si in range(1, 200):
            S = si * 0.001
            lam_ratio = S / (1 - S)
            if q > 0:
                lam0 = L0
            else:
                lam0 = min(L0, (W - R) / ((16.5 + lam_ratio * 47.0) * 1e-3))
            if lam0 * lam_ratio > L1:
                continue
            little = lam0 * (16.5 + q) * 1e-3 + lam0 * lam_ratio * 47.0 * 1e-3 + R
            c = costs(q, S, lam0, k, win, form)
            Sm = 1 / (1 + math.exp(min((c[1] - c[0]) / T, 700)))
            err = abs(math.log(Sm / S)) + abs(little - W) / W * 10
            if best is None or err < best[0]:
                best = (err, q, S)
    return best


if __name__ == "__main__":
    Ws = (192, 224, 256, 288, 320, 384, 448)
    print("fluid model: slow-leg share S (fast-leg queue q ms) per W; err = the residual of the two equations")
    print("arm | " + " | ".join(str(w) for w in Ws))
    for arm in ARMS:
        cells = []
        for W in Ws:
            err, q, S = solve(W, arm)
            cells.append(f"{S:.3f} ({q:.1f}){'*' if err > 0.2 else ''}")
        print(f"{arm} | " + " | ".join(cells))
    print("(* = no grid point closes both equations within 0.2: the reported point is the nearest)")
