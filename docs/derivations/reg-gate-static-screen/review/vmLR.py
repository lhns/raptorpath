import os, re, sys, statistics as st
D, sub = sys.argv[1], sys.argv[2]
P = re.compile(r"^\[HOFF\] t=([\d.]+)s gate=on .*? p0\[B=\d+/\d+/\d+ n=(\d+) .*? win=(\d+) R=(\d+) .*? L=([\d.]+)ms beta=([\d.]+)")
for f in sorted(os.listdir(D)):
    if sub not in f or not f.endswith("-c.log"): continue
    w = []
    for l in open(os.path.join(D, f), encoding="utf-8", errors="replace"):
        m = P.match(re.sub(r"\x1b\[[0-9;]*m", "", l))
        if m: w.append(tuple(float(x) for x in m.groups()))
    last = w[-1][0]; late = [x for x in w if 5 <= x[0] <= last - 2]
    print(f"{f.split('def-')[1][:12]:12s} win med {st.median(x[2] for x in late)/1265:5.0f} dgr  R med {st.median(x[3] for x in late)/1e6:5.1f} MB/s  L med {st.median(x[4] for x in late):.2f} ms  beta med {st.median(x[5] for x in late):6.1f}")
