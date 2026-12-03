# quinn-bhat: leg-0 windows (qcwnd) of stored VM c8 rows run on quinn's stock BBR.
# usage: python -I vmfloor.py <diag-ld dir> [...]   (extracted diag-ld.tgz, or run70a/rep70a/diag-ld)
# 1. ProbeRtt dips: a tick whose qcwnd is below 0.6 x the row's median. quinn's ProbeRtt window is
#    0.75 * b_hat * min_rtt with b_hat a ratchet and min_rtt quinn's lifetime minimum, so one row's
#    ProbeRtt dips should repeat ONE value every 10 s. Reported: per row the most common dip value
#    and its count, the spacing of those ticks, and b_hat * min_rtt = value / 0.75 in datagrams.
# 2. Every leg-0 tick below 9 000 B (the sim's ProbeRtt band), with its time and the qce
#    (congestion-event) step since the previous tick: a step > 0 marks a loss response.
import glob, os, re, sys
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
P0 = re.compile(r" p0:infl=\d+/.*?qcwnd=(\d+) qce=(\d+) ")
QB = "congestion controller: BBR (shipped default"
files = []
for d in sys.argv[1:]:
    files += sorted(glob.glob(os.path.join(d, "c8-*-c.log")))
rows = 0; gaps = []; rep = Counter(); lows = []; allbdp = []
for f in files:
    txt = open(f, encoding="utf-8", errors="replace").read()
    if QB not in txt:
        continue
    ts = []
    for x in txt.splitlines():
        m = DIAG.match(x); p = P0.search(x) if m else None
        if m and p: ts.append((float(m.group(1)), int(p.group(1)), int(p.group(2))))
    if len(ts) < 10: continue
    rows += 1
    gaps += [b[0] - a[0] for a, b in zip(ts, ts[1:])]
    med = sorted(q for _, q, _ in ts)[len(ts) // 2]
    dips = [(t, q) for t, q, _ in ts if t >= 6 and q < 0.6 * med]
    c = Counter(q for _, q in dips)
    name = os.path.basename(f).replace("-a1-c.log", "")
    if c:
        v, n = c.most_common(1)[0]
        tv = [t for t, q in dips if q == v]
        sp = [round(b - a, 1) for a, b in zip(tv, tv[1:])]
        rep[n] += 1; allbdp.append(v / 0.75 / 1254)
        print(f"{name}: median {med}, dips {len(dips)}, modal dip {v} B x{n} at t={tv} (spacing {sp}); b_hat*m = {v/0.75:.0f} B = {v/0.75/1254:.0f} dgrams")
    else:
        print(f"{name}: median {med}, no dip below 0.6 x median at t >= 6 s")
    for i in range(1, len(ts)):
        t, q, ce = ts[i]
        if t >= 6 and q < 9000:
            lows.append((name, t, q, ce - ts[i - 1][2], ts[i - 1][1], ts[i + 1][1] if i + 1 < len(ts) else None, ts[-1][0]))
gaps.sort()
print(f"\nrows {rows}; DIAG tick spacing median {gaps[len(gaps)//2]:.2f} s, p90 {gaps[int(.9*(len(gaps)-1))]:.2f} s")
print("rows by count of their modal dip value:", sorted(rep.items()))
allbdp.sort()
if allbdp: print(f"b_hat*m from the modal dip, dgrams: min {allbdp[0]:.0f} median {allbdp[len(allbdp)//2]:.0f} max {allbdp[-1]:.0f}")
print("leg-0 ticks below 9000 B (row, t, qcwnd, qce step, prev qcwnd, next qcwnd, the row's last DIAG t):")
for l in lows: print("  ", l)
