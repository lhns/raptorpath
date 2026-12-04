"""[HOFF] B (staged - tx) per 250 ms window: p50/p95/max over turns. Per row, late windows (t >= 5, <= last-2), client sender lines.
Share of windows whose max / p95 reaches thresholds. usage: python -I btail.py <dir> <substr> <thr0> <thr1>"""
import os, re, sys, statistics as st
D, sub, th0, th1 = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
H = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+)")
P = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=(\d+) dgq=(\d+) .*? beta=([\w.-]+) hand_bind=([\w.-]+)")
res = []
for f in sorted(os.listdir(D)):
    if sub not in f or not f.endswith("-all.log"): continue
    w = []
    for l in open(os.path.join(D, f), encoding="utf-8", errors="replace"):
        l = re.sub(r"\x1b\[[0-9;]*m", "", l); m = H.match(l)
        if not m: continue
        g = {int(x[1]): (int(x[2]), int(x[3]), int(x[4]), int(x[5]), x[7]) for x in P.finditer(l)}
        if len(g) == 2 and g[0][3] > 50: w.append((float(m[1]), g))   # client sender: many turns per window
    if not w: continue
    last = w[-1][0]; late = [x for x in w if 5 <= x[0] <= last - 2]
    o = []
    for i, th in ((0, th0), (1, th1)):
        o += [st.median(x[1][i][1] for x in late), st.median(x[1][i][2] for x in late), max(x[1][i][2] for x in late),
              sum(x[1][i][2] >= th for x in late) / len(late), sum(x[1][i][1] >= th for x in late) / len(late)]
        bs = [float(x[1][i][4]) for x in late if x[1][i][4] not in ("-", "nan", "inf")]
        o.append(st.median(bs) if bs else float("nan"))
    res.append(o)
print(f"{sub}: n={len(res)} rows; thresholds leg0 {th0:.0f} leg1 {th1:.1f}")
names = ["p95 med", "max med", "max of max", "share windows max>=thr", "share windows p95>=thr", "beta med"]
for i in (0, 1):
    print("  leg%d: " % i + "; ".join(f"{n} {st.median(r[i * 6 + j] for r in res):.2f} [{min(r[i * 6 + j] for r in res):.2f}, {max(r[i * 6 + j] for r in res):.2f}]" for j, n in enumerate(names)))
