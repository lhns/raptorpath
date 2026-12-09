"""Step 2 (a), third pass: the hole wait with F(r) = P(K > rW) exact for a Gilbert-Elliott channel of mean bad run B
(datagrams), instead of the Gaussian with a scaled sigma^2. Fit B on the paired delay of vm-knee-1 (each capped arm
minus its group's uncapped arm), bootstrap over the six groups. usage: python vm_fit_ge.py <run dir> <tools/l1>"""
import math, random, statistics as st, sys
import vm_fit2 as v
from price_hull import ge_tail_table, F_ge, hole_delay

BS = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30]
def errs(by, gs, B, cache):
    inp, eps, gso = v.inputs([by[g]["rN"] for g in gs])
    key = (round(eps, 5), B)
    if key not in cache:
        cache[key] = ge_tail_table(int(inp["W"]), eps, B, 0.6)
    t = cache[key]
    d_unc = hole_delay(F_ge(st.median([by[g]["rN"]["r"] for g in gs]), int(inp["W"]), t), inp, eps)
    out = []
    for a in sorted({a for g in gs for a in by[g] if a != "rN"}):
        dd = st.median([by[g][a]["inorder_ms"] - by[g]["rN"]["inorder_ms"] for g in gs if a in by[g]])
        r = st.median([by[g][a]["r"] for g in gs if a in by[g]])
        out.append(hole_delay(F_ge(r, int(inp["W"]), t), inp, eps) - d_unc - dd)
    return out

for stage in ("kr", "ka"):
    by = v.groups(stage); gs = sorted(by); cache = {}
    print(f"== {stage}: GE exact F, mean bad run B (datagrams); gso median {st.median([by[g]['rN']['gso'] for g in gs]):.2f}")
    for B in BS:
        e = errs(by, gs, B, cache)
        print(f"   B={B:3d} rms={math.sqrt(sum(x*x for x in e)/len(e)):5.2f} errs=" + " ".join(f"{x:+.1f}" for x in e))
    random.seed(1); best = []
    for _ in range(200):
        bs = [random.choice(gs) for _ in gs]
        best.append(min(BS, key=lambda B: sum(x * x for x in errs(by, bs, B, cache))))
    best.sort()
    print(f"   bootstrap best B (200 draws): median {st.median(best)}, 10-90 % [{best[20]}, {best[180]}]")
