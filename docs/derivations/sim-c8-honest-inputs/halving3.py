"""Readout (post hoc, not scored): static rows whose store window C leaves W (sim-c8-honest-inputs.md §6).
Usage: python -I halving3.py <rows dir> [...]. Per row with C != W on > 5 % of LATE ticks (t >= 15 s): onset (first LATE tick
with C != W), the C values, whether C returns to W, and src (sym/s) on the 5 ticks up to the onset and the 3 after it."""
import glob
import os
import re
import sys

DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s win=(\d+)/(\d+) .*?src=(\d+)sym/s .*?cum=(\d+)/")
NAME = re.compile(r"def-(.+)W(\d+)-s(\d+)-")
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, "**", "*-all.log"), recursive=True)):
        m = NAME.search(os.path.basename(f))
        if not m or int(m.group(2)) > 448:
            continue
        a, w, s = m.group(1), int(m.group(2)), m.group(3)
        tk = [(float(x[1]), int(x[3]), int(x[4])) for x in map(DIAG.match, open(f, encoding="utf-8", errors="replace")) if x and int(x[5]) > 100]
        late = [x for x in tk if x[0] >= 15]
        off = [i for i, x in enumerate(tk) if x[0] >= 15 and x[1] != w]
        if not late or len(off) <= 0.05 * len(late):
            continue
        i = off[0]
        back = any(x[1] == w for x in tk[i:])
        print(f"{a} W{w} s{s}: onset t={tk[i][0]:.1f}s C {sorted({x[1] for x in tk[i:]})} returns={back} off={len(off) / len(late):.2f} "
              f"src before {[x[2] for x in tk[max(0, i - 5):i]]} after {[x[2] for x in tk[i:i + 3]]}")
