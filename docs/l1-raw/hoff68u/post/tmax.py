"""68u post-data (section 15): per row, the three largest delivered in-order delay ticks (t s, ms) and the time span of the ticks over 100 ms.
Run: python -I tmax.py <tools/l1 of launch68w> <diag-ld dir>"""
import sys, glob, os, re
sys.path.insert(0, sys.argv[1]); import threadp1_parse as t1
for f in sorted(glob.glob(os.path.join(sys.argv[2], "*-c.log"))):
    L = open(f, encoding="utf-8", errors="replace").read().splitlines()
    d = t1.inorder_delay(L)
    top = sorted(d, key=lambda e: -e[1])[:3]
    big = [t for t, x in d if x > 0.1]
    print(re.search(r"def-(\w+)-s42-(r\d)", f).group(1,2), "top3", [(round(t,1), round(x*1e3)) for t, x in top], ">100ms ticks t in", (round(min(big),1), round(max(big),1)) if big else None, "of", len(d))
