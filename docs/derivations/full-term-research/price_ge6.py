"""Research 19: r_eff = min(r_law, r_U) on the VM inputs with F exact for GE of mean bad run B = 5 / 6 / 8 datagrams
(the fit of vm_fit_ge.py): the largest move of r_U under a 2 % nudge of delta, the majorant's gap, and r, G, d at
delta 0.05 / 0.5 / 5 / 50. G scales the uncapped arm's goodput by (1 + D r_law) / (1 + D r). Output: price-ge6.out."""
import math
import numpy as np
from price_hull import ge_tail_table, F_ge, hole_delay, concave_majorant

cells = {"VM KR (Realtime)": ({"d_inf": 34.43, "W": 201, "srtt": 30.2, "x_src": 17322.0}, 0.0247, 1.05, 0.257, 68.6),
         "VM KA (Auto)": ({"d_inf": 36.32, "W": 201, "srtt": 34.0, "x_src": 8009.0}, 0.0259, 1.02, 0.191, 76.3)}
rs = np.arange(0, 0.6 + 1e-12, 0.0005)
for name, (inp, eps, D, rlaw, Gunc) in cells.items():
    for B in (5, 6, 8):
        t = ge_tail_table(201, eps, B, 0.6)
        d = np.array([hole_delay(F_ge(r, 201, t), inp, eps) for r in rs]); h = -np.log(d); hh = concave_majorant(rs, h)
        cost = -np.log1p(D * rs)
        deltas = np.exp(np.linspace(math.log(0.01), math.log(100), 4001))      # 0.23 % per step: a 2 % nudge is 9 steps
        rp = np.array([rs[np.argmax(cost + x * h)] for x in deltas]); rh = np.array([rs[np.argmax(cost + x * hh)] for x in deltas])
        nud = lambda arr: max(abs(arr[i + 9] - arr[i]) for i in range(len(arr) - 9))
        i_worst = max(range(len(rp) - 9), key=lambda i: abs(rp[i + 9] - rp[i]))
        at = lambda arr, x: float(arr[int(np.argmin(abs(deltas - x)))])
        G = lambda r: Gunc * (1 + D * rlaw) / (1 + D * r)
        dd = lambda r: float(d[int(round(r / 0.0005))])
        named = []
        for x in (0.05, 0.5, 5, 50):
            r = min(rlaw, at(rh, x)); named.append(f"d={x}: r={r:.3f} G={G(r):.1f} d={dd(r):.1f}ms")
        print(f"{name} B={B}: max |dr| per 2% delta nudge plain {nud(rp):.4f} (at delta {deltas[i_worst]:.3f}) hull {nud(rh):.4f}; max(hull-h) {float(max(hh-h)):.4f} | " + "; ".join(named))
