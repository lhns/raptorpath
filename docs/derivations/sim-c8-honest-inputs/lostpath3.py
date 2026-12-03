"""Diagnosis readout (§6.6): for each static row whose store window leaves W, the leg whose quinn congestion window
(`qcwnd`, client [DIAG]) last falls to its floor before the onset, when, and when that leg's in-flight stops changing.
The floor state is qcwnd < 9 000 B: quinn's stock BBR at its ProbeRtt window, which reads 5 400-7 602 B by row and by
episode (normal values are >= 1e5 B). The entry printed is the last one into that state before the onset; the row's
floor (its minimum on that leg, t >= 5 s) is printed for reference.
Usage: python -I lostpath3.py <halving3.out> <full rows dir> [...] (full -all.log, not the slim extract: qcwnd is not kept)."""
import glob
import os
import re
import sys

DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?cum=(\d+)/")
LEG = re.compile(r" p(\d):infl=(\d+)/.*?qcwnd=(\d+)")
ONSET = re.compile(r"^(\S+) W(\d+) s(\d+): onset t=([\d.]+)s")
files = {}
for d in sys.argv[2:]:
    for f in glob.glob(os.path.join(d, "*-all.log")):
        files[os.path.basename(f)] = f
for l in open(sys.argv[1], encoding="utf-8"):
    m = ONSET.match(l)
    if not m:
        continue
    a, w, s, on = m.group(1), m.group(2), m.group(3), float(m.group(4))
    f = files.get(f"c8-100@def-{a}W{w}-s{s}-r1-a1-all.log")
    if not f:
        print(f"{a} W{w} s{s}: no full log")
        continue
    tk = []
    for x in open(f, encoding="utf-8", errors="replace"):
        d = DIAG.match(x)
        if d and int(d.group(4)) > 100:
            tk.append((float(d.group(1)), {int(i): (int(fl), int(q)) for i, fl, q in LEG.findall(x)}))
    best = None
    floor = {}
    for leg in (0, 1):
        qs = [L[leg][1] for t, L in tk if t >= 5 and leg in L]
        floor[leg] = min(qs) if qs and min(qs) < 9000 else None
    for leg in (0, 1):
        if floor[leg] is None:
            continue
        # last tick before the onset at which this leg's qcwnd drops to <= 6000 from above
        prev, hit = None, None
        for t, L in tk:
            if t > on or leg not in L:
                continue
            q = L[leg][1]
            if q < 9000 and (prev is None or prev >= 9000):
                hit = t
            prev = q
        frozen = None
        if hit is not None:
            for t, L in tk:
                if t >= hit and leg in L and all(L2.get(leg, (None,))[0] == L[leg][0] for t2, L2 in tk if t <= t2 <= min(t + 3, on)):
                    frozen = t
                    break
        if hit is not None and (best is None or hit > best[1]):
            best = (leg, hit, frozen)
    if best:
        print(f"{a} W{w} s{s}: onset {on:.1f}s; leg {best[0]} qcwnd to its floor {floor[best[0]]} B at {best[1]:.1f}s (onset - {on - best[1]:.1f}s); in-flight frozen from {best[2]}")
    else:
        print(f"{a} W{w} s{s}: onset {on:.1f}s; no leg's qcwnd at a floor below 9000 B before the onset")
