import glob, re, sys, os
from collections import Counter
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s .*?src=(\d+)sym/s")
PR = re.compile(r" p0:infl=\d+/.*?qcwnd=(\d+) qce=\d+ qlp=(\d+)/(\d+)")
WN = re.compile(r"W(\d+)-s\d+-r1")
ent = Counter(); long_ = Counter(); n = 0
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "*-all.log"))):
        wm = WN.search(os.path.basename(f))
        if not wm or int(wm.group(1)) > 448: continue
        prev = False; cur = None
        for x in open(f, encoding="utf-8", errors="replace"):
            m = DIAG.match(x); p = PR.search(x) if m else None
            if not (m and p): continue
            t = float(m.group(1)); q = int(p.group(1))
            low = q < 9000 and t >= 6
            if low and not prev and abs(((t - 0.2) % 10)) < 0.35:
                cur = [q, t]; ent[q] += 1; n += 1
            if not low and prev and cur:
                if t - cur[1] >= 6: long_[cur[0]] += 1
                cur = None
            prev = low
        if prev and cur and t - cur[1] >= 6: long_[cur[0]] += 1
print("near-mark floor entries", n)
for q, c in sorted(ent.items(), key=lambda kv: -kv[1])[:10]:
    print(f"  floor {q} B = {q/1253:.2f} dgrams: entries {c} ({c/n:.0%}), of which at floor >= 6 s: {long_[q]}")
