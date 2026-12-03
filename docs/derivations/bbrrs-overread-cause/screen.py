#!/usr/bin/env python3
"""bbrrs-overread-cause.md §10: score the screen. Usage: screen.py screen.log grid.log"""
import re
import statistics as st
import sys
from collections import defaultdict


def rows(path, pick):
    out = defaultdict(list)
    for line in open(path, encoding="utf-8"):
        if line.startswith("OR arm=") and " o=" in line:
            d = dict(re.findall(r"(\w+)=([^\s|]+)", line))
            if pick(d):
                out[d["arm"]].append(d)
    return out


def med(v, k, i=None):
    xs = []
    for d in v:
        x = d.get(k)
        if x is None:
            continue
        x = x.rstrip("ms")
        xs.append(float(x.split("/")[i]) if i is not None else float(x))
    return st.median(xs) if xs else float("nan")


scr = rows(sys.argv[1], lambda d: d["arm"].startswith("scr_") and d["var"] == "default")
ref = rows(sys.argv[2], lambda d: d["arm"] in ("c1_none", "c1_none_g10", "c2_both") and d["var"] == "default")
print("arm n | o (min..max) p95 bmin b05 | owd p5/p50/p95 ms | mhat W/BDP util | shadow mismatches/checks")
for arm in ["c1_none_g10", "c1_none", "scr_c1_t100", "scr_c1_t250", "scr_c1_t500", "scr_c1_t1000",
            "c2_both", "scr_c2_t1000", "scr_c2l_t50", "scr_c2l_t100", "scr_c2l_t250", "scr_c2l_t500", "scr_c2l_t1000"]:
    v = scr.get(arm) or ref.get(arm)
    if not v:
        continue
    os_ = [float(d["o"]) for d in v]
    sh = "/".join(str(sum(int(d.get("shadow", "0/0").split("/")[i]) for d in v)) for i in (0, 1)) if "shadow" in v[0] else "-"
    print(f"{arm} {len(v)} | {med(v, 'o'):+.4f} ({min(os_):+.4f}..{max(os_):+.4f}) {med(v, 'p95'):.4f} "
          f"{med(v, 'bmin'):.4f} {med(v, 'b05'):.4f} | {med(v, 'owd', 0):.2f}/{med(v, 'owd', 1):.2f}/{med(v, 'owd', 2):.2f} | "
          f"{med(v, 'mhat'):.2f} {med(v, 'wbdp'):.2f} {med(v, 'util'):.4f} | {sh}")
o = lambda a: med(scr.get(a) or ref.get(a, []), "o")
print("\n== rule (§10) ==")
best = max((o(a), a) for a in ("scr_c1_t100", "scr_c1_t250", "scr_c1_t500", "scr_c1_t1000"))
print(f"c1 grid: max o {best[0]:+.4f} at {best[1]} (>= +0.07 at <= 1 ms: propose the VM stamp gauge; else a stamp-to-wire gap arm):",
      "VM GAUGE" if best[0] >= 0.07 else "STAMP-GAP ARM")
print(f"c1 bound: o(t100) {o('scr_c1_t100'):+.4f} <= 0.05: {o('scr_c1_t100') <= 0.05}; o(t250) {o('scr_c1_t250'):+.4f} <= 0.13: {o('scr_c1_t250') <= 0.13}")
print(f"c2 grid: o(scr_c2_t1000) {o('scr_c2_t1000'):+.4f} within 0.01 of C2G1 +0.074: {abs(o('scr_c2_t1000') - 0.074) <= 0.01}")
print(f"c2 loss: o(scr_c2l_t50) {o('scr_c2l_t50'):+.4f} within 0.01 of C2L +0.062: {abs(o('scr_c2l_t50') - 0.062) <= 0.01}")
print(f"additivity: o(scr_c2l_t1000) {o('scr_c2l_t1000'):+.4f} in [0.07, 0.11]: {0.07 <= o('scr_c2l_t1000') <= 0.11}")
