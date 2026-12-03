"""Leg-0 fill, deficit and median W summed over the [DIAG] ticks t in [a, b] (the reviewed RK2 r3 window read).
usage: python -I ticksum.py <row base path (without -c.log)> a b"""
import re, sys, statistics as st
f, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
t = open(f + '-drv.out', errors='replace').read()
rate, by, pk = map(int, re.search(r'QDISC cli0: .*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt', t).groups())
loss = float(re.search(r'\[TRUTH\] leg=0 .*?loss=([0-9.]+)', t).group(1)); LINK = rate * 1e6 / (by / pk * 8) / (1 - loss)
v = []; prev = None
for l in open(f + '-c.log', errors='replace'):
    m = re.match(r'\[DIAG\] t=([0-9.]+)s', l)
    if not m: continue
    tx = int(re.search(r'dgq0\[hand=\d+ tx=(\d+)', l).group(1)); us = int(re.search(r' us=(\d+) busy', l).group(1)); W = int(re.search(r'qcwnd=(\d+)', l).group(1))
    if prev is not None and a - 1e-9 <= float(m.group(1)) <= b + 1e-9: v.append((tx - prev, LINK * us / 1e6, W))
    prev = tx
tx = sum(x[0] for x in v); cap = sum(x[1] for x in v)
print(f"ticks {a}..{b} n={len(v)} fill={tx / cap:.3f} deficit={(cap - tx) / LINK:.2f}s W={st.median(x[2] for x in v) / 1e3:.0f}k")
