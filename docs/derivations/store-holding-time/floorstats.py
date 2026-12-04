"""App-echo loop statistics on the s60 floor arms (queue-free pools), per leg.

Usage: python -I floorstats.py <extracted-root> > floorstats.out
Reads [WSTAT] (per path, per 250 ms window: tmin, p10, p50, p90 of the app-echo loop)
on windows with nk >= 10 at t >= 2 s. Arm value: median over the arm's windows.
The p90 on a pool too small to queue is the highest app-loop statistic logged on
stored rows; the window maximum is not logged, so p90 is a LOWER bound on a
drained-round maximum.
"""
import sys, os, re, glob, statistics as st

ROOT = sys.argv[1]
W = re.compile(r"\[WSTAT\] t=([\d.]+) k=\d+ p=(\d+) nk=(\d+) nkq=\d+ tmin=([\d.]+) p10=([\d.]+) p50=([\d.]+) p90=([\d.]+)")
ARMS = {"c2-100": ["G16", "G32", "G48", "G160", "G192", "G256"],
        "c8-100": ["G32", "G64", "G96", "G256", "G320", "G512"],
        "c1s-400": ["G64", "G128", "G192"]}
for cell, arms in ARMS.items():
    for arm in arms:
        files = glob.glob(os.path.join(ROOT, "s60a/diag-ld", f"{cell}@def-{arm}-s*-c.log")) + \
                glob.glob(os.path.join(ROOT, "s60b/diag-ld", f"{cell}@def-{arm}-s*-c.log"))
        per = {}
        for f in files:
            for line in open(f, errors="replace"):
                m = W.search(line)
                if not m:
                    continue
                t, p, nk = float(m.group(1)), int(m.group(2)), int(m.group(3))
                if t < 2.0 or nk < 10:
                    continue
                per.setdefault(p, []).append(tuple(float(m.group(i)) for i in (4, 5, 6, 7)))
        out = [f"{cell} {arm} rows={len(files)}"]
        for p in sorted(per):
            v = per[p]
            med = [st.median(x[i] for x in v) for i in range(4)]
            out.append(f"p{p}: nwin={len(v)} tmin={med[0]:.2f} p10={med[1]:.2f} p50={med[2]:.2f} p90={med[3]:.2f}")
        print(" | ".join(out))
