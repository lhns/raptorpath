#!/usr/bin/env python3
"""bbrrs-overread-cause.md §5.1: the R' witness, per arm (sums over seeds; medians of per-seed medians)."""
import re, statistics as st, sys
from collections import defaultdict
var = sys.argv[2] if len(sys.argv) > 2 else "default"
A = defaultdict(list)
for l in open(sys.argv[1]):
    if l.startswith("ORW ") and f"var={var} " in l and "posthoc" in l:
        d = dict(re.findall(r"(\w+)=([^\s|]+)", l))
        A[d["arm"]].append(d)
print(f"var={var}\narm | over | tf' share | sf' share | med sf' | med tf' | rise' ms | fall' ms  (over-reading samples)")
for arm, v in sorted(A.items()):
    over = sum(int(d["over"]) for d in v)
    if not over:
        print(f"{arm} | 0"); continue
    f = lambda k: st.median(float(d[k]) for d in v if d[k] != "NaN")
    print(f"{arm} | {over} | {sum(int(d['over_tf2']) for d in v)/over:.3f} | {sum(int(d['over_sf2']) for d in v)/over:.3f} | "
          f"{f('sf2'):.4f} | {f('tf2'):.4f} | {f('rise2_ms'):.3f} | {f('fall2_ms'):.3f}")
