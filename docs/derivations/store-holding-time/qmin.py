"""quinn's lifetime rtt.min() per path on every stored bbr_rs row ([QCC] qmin_us, last line of each row).

Usage: python -I qmin.py <extracted-root> > qmin.out
Floor of the netem loop 2(D - J): c2 4 ms, c8 4 / 30 ms, c1 2 ms (no jitter). A reading below it is impossible
for a true loop sample.
"""
import sys, os, re, glob
sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
FLOOR = {"c2-100": [4.0], "c8-100": [4.0, 30.0], "c1s-400": [2.0], "c1d-400": [2.0, 2.0]}
QM = re.compile(r"p(\d):qm=\w .*?qmin_us=(\d+)")
for cell, fl in FLOOR.items():
    files = glob.glob(os.path.join(ROOT, "g3/diag-ld", f"{cell}@def-CAND-*-c.log")) + \
            glob.glob(os.path.join(ROOT, "k/diag-ld", f"{cell}@def-R4-*-c.log")) + \
            glob.glob(os.path.join(ROOT, "k/diag-ld", f"{cell}@def-G-*-c.log"))
    vals = {p: [] for p in range(len(fl))}
    for f in files:
        last = None
        for line in open(f, errors="replace"):
            if "[QCC]" in line:
                last = line
        if last:
            for p, v in QM.findall(last):
                vals[int(p)].append(int(v) / 1000)
    for p, v in vals.items():
        if not v:
            continue
        below = sum(x < fl[p] for x in v)
        print(f"{cell} p{p}: rows {len(v)} qmin ms min/median/max {min(v):.2f}/{sorted(v)[len(v) // 2]:.2f}/{max(v):.2f} "
              f"below 2(D-J)={fl[p]:.0f} ms: {below} of {len(v)} ({', '.join(f'{x:.2f}' for x in sorted(v) if x < fl[p])})")
