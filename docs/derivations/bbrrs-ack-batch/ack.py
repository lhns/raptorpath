#!/usr/bin/env python3
"""bbrrs-ack-batch.md §2-3: score the ACK-batching arms. Usage: ack.py ack.log"""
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


# arm -> (baseline, bound F/(R-F), predicted band)
REG = {
    "ackb_c1_k02": ("c1_none", 0.013, (-1, 0.013)), "ackb_c1_k04": ("c1_none", 0.039, (0.012, 0.039)),
    "ackb_c1_k08": ("c1_none", 0.096, (0.029, 0.096)), "ackb_c1_k16": ("c1_none", 0.23, (0.07, 0.23)),
    "ackh_c1_P025": ("c1_none", 0.067, (0.02, 0.067)), "ackh_c1_P100": ("c1_none", 0.33, (0.10, 0.33)),
    "ackh_c1_P200": ("c1_none", 1.0, (0.10, 9)), "ackb_c1al_k04": ("c1_al_none", None, (-1, 0.02)),
    "ackb_c1al_k16": ("c1_al_none", None, (-1, 0.02)), "ackh_c1al_P100": ("c1_al_none", None, (-1, 0.02)),
    "ackb_c2_k08": ("c2_none", 0.07, (0.01, 0.07)), "ackh_c2_P100": ("c2_none", 0.048, (0.014, 0.048)),
}
print("arm n | o (min..max) o-base p95 | bmin b05 | owd p5/p50/p95 ms | mhat W/BDP util | ackb batches/holds | shadow | band held")
for arm in ["c1_none", "c1_al_none", "c2_none"] + list(REG):
    v = R.get(arm)
    if not v:
        continue
    os_ = [float(d["o"]) for d in v]
    b, bound, (lo, hi) = REG.get(arm, (arm, None, (None, None)))
    do = med(v, "o") - med(R.get(b, v), "o")
    ab = "/".join(str(int(med(v, "ackb", i))) for i in (0, 1))
    sh = "/".join(str(sum(int(d["shadow"].split("/")[i]) for d in v)) for i in (0, 1))
    band = "-" if lo is None else str(lo <= med(v, "o") <= hi)
    print(f"{arm} {len(v)} | {med(v, 'o'):+.4f} ({min(os_):+.4f}..{max(os_):+.4f}) {do:+.4f} {med(v, 'p95'):.4f} | "
          f"{med(v, 'bmin'):.4f} {med(v, 'b05'):.4f} | {med(v, 'owd', 0):.2f}/{med(v, 'owd', 1):.2f}/{med(v, 'owd', 2):.2f} | "
          f"{med(v, 'mhat'):.2f} {med(v, 'wbdp'):.2f} {med(v, 'util'):.4f} | {ab} | {sh} | {band}")
sat = [a for a in REG if a.startswith(("ackb_c1_", "ackh_c1_"))]
top = max((med(R[a], "o"), a) for a in sat if a in R)
print(f"\n== rule (§3) ==\nlargest saturated c1 o: {top[0]:+.4f} ({top[1]})")
print("VERDICT:", "REPRODUCED: propose the VM gauge (ACKs per client endpoint poll, GRO segment counts)" if top[0] >= 0.07
      else "NOT REPRODUCED")
