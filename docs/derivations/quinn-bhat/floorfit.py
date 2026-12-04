# quinn-bhat: do the sim's ProbeRtt windows obey  W_R = floor(0.75 * m * s)  (m = min RTT in whole ms,
# s = one packet's bytes), i.e. b_hat = s / 1 ms?   usage: python -I floorfit.py <dir with *-all.log> [...]
# A "mark dip" is the first DIAG tick at t >= 6 s within 0.35 s after a 10 s mark ((t - 0.2) % 10 < 0.35)
# whose qcwnd is below half the row's median qcwnd. Each dip is solved for integer m in [3, 60] ms and
# s in [1200, 1460] B; the solution with s closest to the row's other dips is kept. Reported: how many dips
# have an exact solution, the (m, s) found, and whether one row's dips share s (b_hat is a ratchet).
import glob, os, re, sys
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*?src=\d+sym/s")
def LEG(i): return re.compile(r" p%d:infl=\d+/.*?qcwnd=(\d+) " % i)
def sols(q):
    out = []
    for m in range(3, 61):
        # floor(0.75*m*s) == q  <=>  q <= 0.75*m*s < q+1
        lo = -(-4 * q // (3 * m)); hi = (4 * (q + 1) - 1) // (3 * m)
        for s in range(max(lo, 1200), min(hi, 1460) + 1):
            if (3 * m * s) // 4 == q: out.append((m, s))
    return out
# Narrow band (the client's packet sizes with an ACK frame, and each leg's RTT floor), with its null rate: the share
# of uniform random integers over the leg's dip range that solve inside the band.
BAND = {0: (range(1261, 1268), range(6, 10), 5000, 9000), 1: (range(1265, 1268), range(32, 39), 28000, 36000)}
def in_band(q, leg):
    sr, mr, _, _ = BAND[leg]
    return any((3 * m * s) // 4 == q for m in mr for s in sr)
files = []
for d in sys.argv[1:]:
    files += sorted(glob.glob(os.path.join(d, "**", "*-all.log"), recursive=True))
for leg in (0, 1):
    pr = LEG(leg); nb = 0; n = ok = 0; ms = Counter(); ss = Counter(); rows = 0; rows_one_s = 0; amb = 0; vals = Counter()
    for f in files:
        ts = []
        for x in open(f, encoding="utf-8", errors="replace"):
            m = DIAG.match(x); p = pr.search(x) if m else None
            if m and p: ts.append((float(m.group(1)), int(p.group(1))))
        if not ts: continue
        med = sorted(q for _, q in ts)[len(ts) // 2]
        dips = []; seen = set()
        for t, q in ts:
            k = int((t - 0.2) // 10)
            if t >= 6 and (t - 0.2) % 10 < 0.35 and q < med / 2 and k not in seen:
                seen.add(k); dips.append(q)
        if not dips: continue
        rows += 1; row_s = set()
        for q in dips:
            n += 1; vals[q] += 1; nb += in_band(q, leg)
            S = sols(q)
            if not S: continue
            ok += 1; amb += len({s for _, s in S}) > 1
            # prefer s near the client's data packet (1254 B wire) + an ACK frame
            m_, s_ = min(S, key=lambda ms_: abs(ms_[1] - 1265))
            ms[m_] += 1; ss[s_] += 1; row_s.add(s_)
        rows_one_s += len(row_s) == 1
    print(f"leg {leg}: rows with mark dips {rows}, dips {n}, exactly solved {ok} ({ok/max(n,1):.1%}), with >1 s in range {amb}")
    print(f"  m (ms) of the kept solution: {sorted(ms.items())}")
    print(f"  s (B) of the kept solution, top: {ss.most_common(10)}")
    print(f"  rows whose dips share one s: {rows_one_s}/{rows}")
    print(f"  dip values, top: {vals.most_common(8)}")
    import random; random.seed(1); sr, mr, lo, hi = BAND[leg]
    null = sum(in_band(random.randint(lo, hi), leg) for _ in range(20000)) / 20000
    print(f"  in the band s {sr.start}-{sr.stop-1} B, m {mr.start}-{mr.stop-1} ms: {nb}/{n} ({nb/max(n,1):.1%}); "
          f"null rate for uniform integers in [{lo}, {hi}]: {null:.2%}")
