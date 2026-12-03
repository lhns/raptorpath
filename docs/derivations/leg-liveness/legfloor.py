import glob, re, sys, os
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*?src=(\d+)sym/s")
def LEGRE(i): return re.compile(r" p%d:infl=\d+/.*?qcwnd=(\d+) qce=\d+ qlp=(\d+)/(\d+)" % i)
WN = re.compile(r"W(\d+)-s\d+-r1")
for leg in (0, 1):
    PR = LEGRE(leg); ph = Counter(); rows = 0; fl = 0; tot = 0; entries = 0; rowsfl = 0; vals = Counter(); sent = []
    for d in sys.argv[1:]:
        for f in sorted(glob.glob(os.path.join(d, "*-all.log"))):
            wm = WN.search(os.path.basename(f))
            if not wm or int(wm.group(1)) > 448: continue
            rows += 1; prev = False; any_ = False; pn = None
            for x in open(f, encoding="utf-8", errors="replace"):
                m = DIAG.match(x); p = PR.search(x) if m else None
                if not (m and p): continue
                t = float(m.group(1)); q = int(p.group(1)); n = int(p.group(3))
                if t < 6: pn = n; prev = q < 9000; continue
                tot += 1
                low = q < 9000
                if low:
                    fl += 1; vals[q] += 1
                    if not prev:
                        entries += 1; ph[round((t - 0.2) % 10, 1)] += 1; any_ = True
                if pn is not None and not low: sent.append(n - pn)
                prev = low; pn = n
            rowsfl += any_
    sent.sort()
    print(f"leg {leg}: rows {rows}, ticks t>=6 {tot}, floor ticks {fl}, floor entries {entries} in {rowsfl} rows; median sent/tick off-floor {sent[len(sent)//2] if sent else None}")
    print("  entry phase (t-0.2)%10:", sorted(ph.items()))
    print("  floor values:", vals.most_common(8))
