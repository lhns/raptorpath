#!/usr/bin/env python3
"""bbrrs-stamp-gap.md §3: score the stamp-gap arms. Usage: gap.py gap.log"""
import re
import statistics as st
import sys
from collections import defaultdict

R = defaultdict(list)
for line in open(sys.argv[1], encoding="utf-8"):
    if line.startswith("OR arm=") and " o=" in line:
        d = dict(re.findall(r"(\w+)=([^\s|]+)", line))
        R[d["arm"]].append(d)


def med(v, k, i=None):
    xs = [float(d[k].rstrip("ms").split("/")[i] if i is not None else d[k].rstrip("ms")) for d in v if k in d]
    return st.median(xs) if xs else float("nan")


def base(arm):
    return "c1_snd025" if arm.startswith("gap_c1s_") else "c1_al_none" if arm.startswith("gap_c1al_") else "c1_none"


order = ["c1_none", "gap_c1_L0250", "gap_c1_L0620", "gap_c1_L1000", "gap_c1_L2000",
         "c1_snd025", "gap_c1s_L0250", "gap_c1s_L0620", "gap_c1s_L1000", "gap_c1s_L2000",
         "c1_al_none", "gap_c1al_L0620", "gap_c1al_L2000"]
print("arm n | o (min..max) o-base p95 | bmin b05 | owd p5/p50/p95 ms (p50-base) | mhat W/BDP util | shadow")
worst, top = 0.0, (-9.0, "")
for arm in order:
    v = R.get(arm)
    if not v:
        continue
    os_ = [float(d["o"]) for d in v]
    b = R.get(base(arm), v)
    do = med(v, "o") - med(b, "o")
    dw = med(v, "owd", 1) - med(b, "owd", 1)
    sh = "/".join(str(sum(int(d["shadow"].split("/")[i]) for d in v)) for i in (0, 1))
    if arm.startswith("gap_"):
        worst = max(worst, do)
        top = max(top, (med(v, "o"), arm))
    print(f"{arm} {len(v)} | {med(v, 'o'):+.4f} ({min(os_):+.4f}..{max(os_):+.4f}) {do:+.4f} {med(v, 'p95'):.4f} | "
          f"{med(v, 'bmin'):.4f} {med(v, 'b05'):.4f} | {med(v, 'owd', 0):.2f}/{med(v, 'owd', 1):.2f}/{med(v, 'owd', 2):.2f} ({dw:+.2f}) | "
          f"{med(v, 'mhat'):.2f} {med(v, 'wbdp'):.2f} {med(v, 'util'):.4f} | {sh}")
print("\n== rule (§3) ==")
print(f"largest o over the gap arms: {top[0]:+.4f} ({top[1]}); largest o - baseline: {worst:+.4f} (prediction <= +0.010)")
print("VERDICT:", "REPRODUCED: propose the VM stamp gauge" if top[0] >= 0.07 else
      "NOT REPRODUCED: the stamp gap is ruled out; what remains is a post-receiver fall (GSO/GRO receive batching on the ACK path)")
