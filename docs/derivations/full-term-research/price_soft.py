"""Research 21: the argmax of U(r) = -ln(1 + D (r - s)^+) + delta h(r) is not continuous in delta. The price term is CONVEX in r
(second derivative + D^2 / (1 + D r)^2), so on any stretch where h is nearly linear U is convex and the maximum sits at an end of
it; the concave majorant of h makes such stretches exactly linear and does not help (price-hull.out: plain jump = hull jump).
The fix tested here: the Gibbs (entropy-regularised) choice, r_tau = E_pi[r], pi(r) ~ exp(U(r) / tau) on the grid. It is
analytic in delta and in every input for any tau > 0, and dr/d ln delta = Cov_pi(r, h) delta / tau >= 0 (monotone in delta).
Per tau: the largest move of r under a 2 % delta nudge anywhere on [0.01, 100], the visualizer gate's tolerance at the presets
(1.5 x slope x width, slope = (r + 1/D) ln 10 per decade, width 2 log10 1.02), the utility loss max U - U(r_tau) at the
presets, and r, G, d at delta = Bulk 0.005, 0.05, Auto 0.5, 5, Realtime 50.  usage: python price_soft.py"""
import math
import numpy as np
from price_hull import ge_tail_table, F_ge, F_gauss, hole_delay

cells = {"VM KR (Realtime)": ({"d_inf": 34.43, "W": 201, "srtt": 30.2, "x_src": 17322.0}, 0.0247, 1.05, 0.257, 68.6),
         "VM KA (Auto)": ({"d_inf": 36.32, "W": 201, "srtt": 34.0, "x_src": 8009.0}, 0.0259, 1.02, 0.191, 76.3)}
rs = np.arange(0, 0.6 + 1e-12, 0.0005)
deltas = np.exp(np.linspace(math.log(0.003), math.log(100), 4001)); step9 = 9      # 2 % ~ 9 grid steps
PRESETS = (0.005, 0.5, 50)

def soft(U, tau):
    w = np.exp((U - U.max()) / tau); return float((w * rs).sum() / w.sum())

for name, (inp, eps, D, rlaw, Gunc) in cells.items():
    for Fname, F in (("GE B=6", (lambda t: (lambda r: F_ge(r, 201, t)))(ge_tail_table(201, eps, 6, 0.6))),
                     ("gauss s2=2.9", lambda r: F_gauss(r, 201, eps, 2.9))):
        d = np.array([hole_delay(F(r), inp, eps) for r in rs]); h = -np.log(d); cost = -np.log1p(D * rs)
        for tau in (0.0, 0.002, 0.005, 0.01, 0.02):
            Uof = lambda x: cost + x * h
            rr = np.array([float(rs[np.argmax(Uof(x))]) if tau == 0 else soft(Uof(x), tau) for x in deltas])
            jump = max(abs(rr[i + step9] - rr[i]) for i in range(len(rr) - step9))
            mono = bool(np.all(np.diff(rr) >= -1e-9))
            gate = []
            for dp in PRESETS:
                lo, hi = [float(rs[np.argmax(Uof(x))]) if tau == 0 else soft(Uof(x), tau) for x in (dp / 1.02, dp * 1.02)]
                mid = float(rs[np.argmax(Uof(dp))]) if tau == 0 else soft(Uof(dp), tau)
                tol = 1.5 * (mid + 1 / D) * math.log(10) * 2 * math.log10(1.02)
                gate.append(f"{dp}:{abs(hi - lo):.4f}/{tol:.4f}{'' if abs(hi - lo) <= tol else '!'}")
            pts = []
            for x in (0.005, 0.05, 0.5, 5, 50):
                U = Uof(x); r = float(rs[np.argmax(U)]) if tau == 0 else soft(U, tau); re = min(rlaw, r)
                i = int(round(re / 0.0005)); loss = float(U.max() - U[int(round(r / 0.0005))])
                pts.append(f"d={x}: r={re:.3f} G={Gunc * (1 + D * rlaw) / (1 + D * re):.1f} d={d[i]:.1f} dU={loss:.4f}")
            print(f"{name} {Fname} tau={tau}: max|dr| per 2% {jump:.4f} monotone={mono} gate(|hi-lo|/tol) {' '.join(gate)} | " + "; ".join(pts))
