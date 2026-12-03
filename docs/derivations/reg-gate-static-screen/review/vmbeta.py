"""VM [HOFF] beta / B / hand_bind medians per row, late lines (t >= 5 .. last-2). usage: python -I vmbeta.py <dir> <substr>"""
import os, re, sys, statistics as st
D, sub = sys.argv[1], sys.argv[2]
H = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=(\S+)")
P = re.compile(r" p(\d+)\[B=(\d+)/(\d+)/(\d+) n=(\d+) .*? beta=([\d.]+) hand_bind=([\d.]+)")
for f in sorted(os.listdir(D)):
    if sub not in f or not f.endswith("-c.log"): continue
    w = []
    for l in open(os.path.join(D, f), encoding="utf-8", errors="replace"):
        l = re.sub(r"\x1b\[[0-9;]*m", "", l); m = H.match(l)
        if m:
            g = [(int(x[2]), int(x[3]), float(x[6]), float(x[7]), int(x[5])) for x in P.finditer(l)]
            if g: w.append((float(m[1]), g[0]))
    if not w: print(f, "no HOFF"); continue
    last = w[-1][0]; late = [x[1] for x in w if 5 <= x[0] <= last - 2]
    print(f"{f.split('def-')[1][:16]:16s} beta0 med {st.median(x[2] for x in late):6.1f}  B p50 med {st.median(x[0] for x in late):4.0f} B p95 med {st.median(x[1] for x in late):4.0f}  hand_bind med {st.median(x[3] for x in late):.3f}  turns/window {st.median(x[4] for x in late):.0f}")
