"""Candidate store caps against the stored static maps (host, post hoc).

Usage: python -I holdtime.py maps.out <extracted-root> > holdtime.out

Law under test (store-holding-time.md §2):  cap = clamp((1+q)·Σ λ_i·T_i, floor, N·pool)
  F1 "link form":   λ_i = an honest link rate in source units (oracle L/1.032; bbr_rs b̂ reads 1.00-1.08 L on the VM)
  F2 "Little form": λ_i = the path's own delivered source rate (no estimator; fixed point read off the map)
Time inputs T_i (ms), each labelled by source:
  TOP     netem 2(D+J)                                        ORACLE (no stored row logs a drained-round max)
  TOPx    TOP × 0.96 / 1.04                                   the sim band of bbr_rs R̂ (bbrrs-std5 §8)
  P90F    app-echo p90 on the s60 floor arm (floorstats.out)  stored proxy, lower bound on a drained-round max
  QMIN    quinn lifetime rtt.min() from [QCC] qmin_us         measured (median over 69c g3 CAND and 69b k rows, qmin.out)
The s54b arms (c8 W 1 280-4 096) sit above the knee and are left out of the map.
Goodput is normalised by each session's largest static arm (c2 W 2048, c8 W 1280, c1s W 2048).
q = 0.10 (Bulk). Knees: c2 W95 168 (§60), flat from 192; c8 W95 340 total (§56), flat from 512; c1s no plateau.
"""
import sys, re, os, glob, math
sys.stdout.reconfigure(encoding="utf-8")

Q = 0.10
LSRC = {"c2-100": [9843 / 1.032], "c8-100": [9843 / 1.032, 1969 / 1.032], "c1s-400": [98425 / 1.032]}
T = {
    "TOP":     {"c2-100": [16.0], "c8-100": [16.0, 50.0], "c1s-400": [2.0]},
    "TOP0.96": {"c2-100": [15.36], "c8-100": [15.36, 48.0], "c1s-400": [1.92]},
    "TOP1.04": {"c2-100": [16.64], "c8-100": [16.64, 52.0], "c1s-400": [2.08]},
    "P90F":    {"c2-100": [16.21], "c8-100": [17.16, 49.02], "c1s-400": [3.28]},
    "QMIN":    {"c2-100": [6.83], "c8-100": [6.08, 33.65], "c1s-400": [2.13]},   # medians, qmin.out
}
KNEE = {"c2-100": (168, 192), "c8-100": (340, 512), "c1s-400": (None, None)}
POOL, FLOOR = 2048, 10

# ---- the maps: per arm W, goodput / own-session control, λ per path
arms = {}
ctrl = {}
for line in open(sys.argv[1]):
    f = line.split()
    tag, cell, arm = f[0], f[1], f[2]
    if tag == "s54b" or arm.endswith("D"):
        continue
    w = int(re.sub(r"\D", "", arm))
    npath = 2 if cell == "c8-100" else 1
    W = w * npath if arm.startswith("P") else w      # s56 P<n> is per path; s60 G<n> / C<n> are totals
    gp = float(f[4].split("=")[1])
    lam = [float(re.search(r"lam=([\d.]+)", x).group(1)) for x in f[5:]]
    if arm.startswith("C"):          # s60b's shipped-law control at 2048: a control, not a map point
        ctrl[(tag, cell)] = max(ctrl.get((tag, cell), 0.0), gp)
        continue
    if W >= ctrl.get(("W", tag, cell), (0, 0))[0]:
        ctrl[("W", tag, cell)] = (W, gp)    # the largest static arm of the session is its control
    arms.setdefault(cell, []).append((W, tag, gp, lam))
pts = {}
for cell, v in arms.items():
    rows = []
    for W, tag, gp, lam in v:
        c = ctrl.get(("W", tag, cell))[1]
        rows.append((W, gp / c, lam, tag))
    pts[cell] = sorted(rows)


def interp(cell, W):
    p = pts[cell]
    if W <= p[0][0]:
        return p[0][1] * W / p[0][0], "extrap-below"
    for (w0, g0, _, _), (w1, g1, _, _) in zip(p, p[1:]):
        if w0 <= W <= w1:
            return g0 + (g1 - g0) * (W - w0) / (w1 - w0), ""
    return p[-1][1], "above-map"


print("MAP (W total, goodput / own control, λ_src per path, source)")
for cell, p in pts.items():
    for W, g, lam, tag in p:
        print(f"  {cell} W={W:5d} gp/ctl={g:.3f} lam={[round(x) for x in lam]} T_hold=W/Σλ={1e3 * W / sum(lam):.2f} ms ({tag})")
print()
print("HOLDING TIME BY LITTLE at the knee and the flat edge (what (1+q)·T must equal for the fixed point to land there)")
for cell, (k, e) in KNEE.items():
    if k is None:
        print(f"  {cell}: no knee (no plateau)")
        continue
    for name, W in (("knee", k), ("flat", e)):
        p = pts[cell]
        # λ at W by linear interpolation of Σλ
        for (w0, _, l0, _), (w1, _, l1, _) in zip(p, p[1:]):
            if w0 <= W <= w1:
                s = sum(l0) + (sum(l1) - sum(l0)) * (W - w0) / (w1 - w0)
                print(f"  {cell} {name} W={W}: T_hold={1e3 * W / s:.2f} ms -> needed T = T_hold/(1+q) = {1e3 * W / s / (1 + Q):.2f} ms (rate-weighted)")
                break
print()
print("0.95 / 0.98 GOODPUT POINTS read off the map (interpolated), with the holding time there")
for cell, p in pts.items():
    for lvl in (0.95, 0.98):
        for (w0, g0, l0, _), (w1, g1, l1, _) in zip(p, p[1:]):
            if g0 < lvl <= g1:
                W = w0 + (lvl - g0) * (w1 - w0) / (g1 - g0)
                s_ = sum(l0) + (sum(l1) - sum(l0)) * (W - w0) / (w1 - w0)
                print(f"  {cell} {lvl:.2f} point W={W:.0f}: T_hold={1e3 * W / s_:.2f} ms -> needed T = {1e3 * W / s_ / (1 + Q):.2f} ms")
                break
        else:
            print(f"  {cell} {lvl:.2f} point: not reached below the control")
print()
print("F1 LINK FORM: ask = (1+q)·Σ L_src·T  (static; with an honest link rate the ask is this number at every tick)")
for name, tt in T.items():
    for cell in LSRC:
        ask = (1 + Q) * sum(l * t * 1e-3 for l, t in zip(LSRC[cell], tt[cell]))
        g, note = interp(cell, ask)
        k = KNEE[cell][0]
        print(f"  {name:8s} {cell:8s} ask={ask:7.1f} ask/knee={'%.2f' % (ask / k) if k else '-':>5s} gp/ctl at ask={g:.3f} {note}"
              f"  ceiling-bind={'1' if ask >= POOL * len(LSRC[cell]) else '0'} floor-bind={'1' if ask <= FLOOR else '0'}")
print()
print("F2 LITTLE FORM: ratio r(W) = (1+q)·Σλ_i(W)·T_i / W on the map; a stable fixed point is a downward crossing of 1")
for name, tt in T.items():
    for cell, p in pts.items():
        rs = [(W, (1 + Q) * sum(l * t * 1e-3 for l, t in zip(lam, tt[cell])) / W) for W, _, lam, _ in p]
        cross = []
        for (w0, r0), (w1, r1) in zip(rs, rs[1:]):
            if (r0 - 1) * (r1 - 1) <= 0 and r0 != r1:
                wc = w0 + (1 - r0) * (w1 - w0) / (r1 - r0)
                cross.append((wc, "down" if r1 < r0 else "up"))
        land = ", ".join(f"{wc:.0f}({d}, gp/ctl {interp(cell, wc)[0]:.3f})" for wc, d in cross) or \
               ("none: r>1 on the whole map (runs above it)" if rs[-1][1] > 1 else "none: r<1 on the whole map (runs below it)")
        rtxt = " ".join(f"{W}:{r:.2f}" for W, r in rs)
        print(f"  {name:8s} {cell:8s} crossings: {land}\n      r(W): {rtxt}")
