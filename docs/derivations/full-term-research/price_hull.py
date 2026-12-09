"""Step 2 (b): is the priced repair rate continuous in delta? (full-term research 19; paper 4.4 research block)

d(r)  = d_inf + T_h + expm1(-lam T_h) / lam,   lam = F(r) x_src / W,   T_h = (SRTT + 1 ms) / (1 - eps)
F(r)  = P(K > rW): the share of windows FEC does not clear (paper 4.3's failure statistic; the engine measures it
        as the window loss mass, `r_star_mass`). Two model forms here, for the shape only:
          gauss  F = 1 - Phi(sqrt(W)(r - eps(1+r)) / sqrt(eps(1-eps)(r + s2)))   (no cut below eps/(1-eps))
          ge     F exact for a Gilbert-Elliott channel (loss eps, mean burst B) over N = W + rW slots (DP)
U(r)  = -log(1 + D (r - s)^+) + delta h(r),  h = -log d
r_arg = argmax U (the plain optimum);  r_hull = argmax with h replaced by its least concave majorant (time sharing
        between two rates reaches the majorant, so it is the attainable frontier; U is then concave, the argmax unique).
Prints r(delta) on a fine delta grid, the largest step between neighbouring delta, and the values at the named points."""
import math
import numpy as np

def phi(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))

def F_gauss(r, W, eps, s2):
    return 1 - phi(math.sqrt(W) * (r - eps * (1 + r)) / math.sqrt(eps * (1 - eps) * (r + s2)))

def ge_tail_table(W, eps, B, rmax):
    """P(K > k) after n slots for n up to N_max, GE with stationary loss eps, mean bad run B (loss in Bad only)."""
    q = 1.0 / B                      # Bad -> Good
    p = q * eps / (1 - eps)          # Good -> Bad, so pi_B = p / (p + q) = eps
    nmax = int(W * (1 + rmax)) + 2
    # dist[s][k]: P(state s, k losses) after n slots; state 0 Good, 1 Bad (a Bad slot is lost)
    g = np.zeros(nmax + 1); b = np.zeros(nmax + 1)
    g[0], b[0] = 1 - eps, eps        # state before the first slot
    tails = {}
    for n in range(1, nmax + 1):
        ng = g * (1 - p) + b * q     # next state Good: no loss
        nb = g * p + b * (1 - q)     # next state Bad: one loss
        nb = np.concatenate(([0.0], nb[:-1]))
        g, b = ng, nb
        tot = g + b
        tails[n] = np.concatenate((np.cumsum(tot[::-1])[::-1][1:], [0.0]))   # P(K > k)
    return tails

def F_ge(r, W, tails):
    R = r * W; n = int(round(W + R)); k = int(math.floor(R))
    return float(tails[n][k])

def hole_delay(F, inp, eps):
    th = (inp["srtt"] + 1.0) / (1 - eps)
    lam = F * inp["x_src"] / inp["W"] / 1e3
    if lam <= 0:
        return inp["d_inf"]
    return inp["d_inf"] + th + math.expm1(-lam * th) / lam

def concave_majorant(xs, ys):
    hull = []
    for x, y in zip(xs, ys):
        while len(hull) >= 2 and (hull[-1][1] - hull[-2][1]) * (x - hull[-2][0]) <= (y - hull[-2][1]) * (hull[-1][0] - hull[-2][0]):
            hull.pop()
        hull.append((x, y))
    return np.interp(xs, [h[0] for h in hull], [h[1] for h in hull])

def run(name, inp, eps, D, Ffun, s=0.0, rmax=0.6, step=0.0005):
    rs = np.arange(0, rmax + 1e-12, step)
    h = np.array([-math.log(hole_delay(Ffun(r), inp, eps)) for r in rs])
    hh = concave_majorant(rs, h)
    cost = -np.log1p(D * np.maximum(rs - s, 0))
    deltas = np.exp(np.linspace(math.log(0.01), math.log(100), 801))
    ra = [rs[np.argmax(cost + d * h)] for d in deltas]
    rh = [rs[np.argmax(cost + d * hh)] for d in deltas]
    ja = max(abs(a - b) for a, b in zip(ra, ra[1:])); jh = max(abs(a - b) for a, b in zip(rh, rh[1:]))
    mono = all(b >= a - 1e-12 for a, b in zip(rh, rh[1:]))
    gap = max(h_ - hv for h_, hv in zip(hh, h))
    at = lambda arr, d: arr[int(np.argmin(abs(deltas - d)))]
    named = " ".join(f"d={d}:{at(ra, d):.3f}/{at(rh, d):.3f}" for d in (0.05, 0.5, 5, 50))
    print(f"{name:34s} jump plain {ja:.4f} hull {jh:.4f} hull-monotone={mono} max(hull - h)={gap:.4f} | r plain/hull at {named}")

if __name__ == "__main__":
    # VM inputs (vm-knee-1, uncapped arms; full-term research 18) and the sim's c2 cell (research 14)
    cells = {
        "VM KR (Realtime, 512 B)": ({"d_inf": 34.43, "W": 201, "srtt": 30.2, "x_src": 17322.0}, 0.0247, 1.05),
        "VM KA (Auto, 1200 B)": ({"d_inf": 36.32, "W": 201, "srtt": 34.0, "x_src": 8009.0}, 0.0259, 1.02),
    }
    for cname, (inp, eps, D) in cells.items():
        print(f"== {cname}: eps={eps} D={D} W={inp['W']}")
        for s2 in (2.9, 10.0, 36.0):
            run(f"gauss s2={s2}", inp, eps, D, lambda r, s2=s2: F_gauss(r, inp["W"], eps, s2))
        for B in (2.0, 5.0, 10.0, 20.0):
            tails = ge_tail_table(inp["W"], eps, B, 0.6)
            run(f"ge mean run {B}", inp, eps, D, lambda r, t=tails: F_ge(r, inp["W"], t))
        tails = ge_tail_table(inp["W"], eps, 10.0, 0.6)
        for s in (0.02, 0.05):
            run(f"ge mean run 10, spare s={s}", inp, eps, D, lambda r, t=tails: F_ge(r, inp["W"], t), s=s)
