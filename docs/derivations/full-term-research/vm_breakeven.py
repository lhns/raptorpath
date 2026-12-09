"""Research 21 (6): the delta at which a capped Realtime arm ties the uncapped one, per group (paired; vm-knee-1 KR):
delta* = dlog x / dlog d (U(delta*) = 0). A group whose capped arm is faster AND has more goodput has no break-even (inf).
usage: python vm_breakeven.py <run dir> <tools/l1>"""
import math, statistics as st, sys
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2]]
import vm_fit2 as v
by = v.groups("kr")
for a in ("r02", "r04", "r06", "r08", "r10", "r12"):
    ds = []
    for g in sorted(by):
        if a in by[g] and "rN" in by[g]:
            lx = math.log(by[g][a]["goodput"] / by[g]["rN"]["goodput"]); ld = math.log(by[g][a]["inorder_ms"] / by[g]["rN"]["inorder_ms"])
            ds.append(lx / ld if ld > 0 else float("inf"))
    fin = sorted(ds)
    print(f"{a}: delta* per group {[round(x, 2) for x in fin]} median {st.median(fin):.2f}")
