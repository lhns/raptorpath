# Fable's review of aa5-result 251b7081 (2026-12-03): copied unchanged below this line. Needs numpy. Arguments: see sys.argv below (HERE = this directory, T = tools/l1, LD5 / LD7 = docs/l1-raw/aa5/a/ld.log and docs/l1-raw/aa7/a/ld.log).
"""a1: reproduce the registered p values with the repo scorer, then the exact (enumerated) values; cross-seat pairs; sign consistency."""
import sys, os
HERE, T, LD5, LD7 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, HERE)
import numpy as np
import common as cm

# --- registered scorer
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st, offbulk_family as fam
cl = fam._clauses_for("A", False, True)
print("registered clause spec:", cl)
r5 = rw.load_rows(LD5); r7 = rw.load_rows(LD7)
def reg(rows, a, b, cells):
    pools = [st.Pool(("A", c), [r for r in rows if r["cell"] == c and r["arm"] == a], [r for r in rows if r["cell"] == c and r["arm"] == b], cl, rw.clause_value, rw.is_bad) for c in cells]
    return st.rank_minp(pools)
f = reg(r5, "B", "C", ["c2-100", "c8-100"]); print("REPRO aa5 family C vs B: p=%.4f argmin=%s T=%.4f" % (f["p"], f["argmin"], f["T_true"]))
f = reg(r7, "B", "C", ["c8-100"]); print("REPRO aa7 pool C vs B: p=%.4f argmin=%s T=%.4f" % (f["p"], f["argmin"], f["T_true"]))
f = reg(r5, "B", "C", ["c8-100"]); print("aa5 c8 pool alone C vs B (MC): p=%.4f" % f["p"])

# --- exact
R5 = cm.load(LD5); R7 = cm.load(LD7)
def pair(rows, cell, a, b):
    base = [r for r in rows if r["cell"] == cell and r["arm"] == a]
    cand = [r for r in rows if r["cell"] == cell and r["arm"] == b]
    ep = cm.ExactPool(base + cand, cm.CL5)
    p, T, pc = ep.score(range(len(base), len(base) + len(cand)))
    rat = {c: cm.med([cm.val(r, c) for r in cand]) / cm.med([cm.val(r, c) for r in base]) for c in cm.CL5}
    return ep, p, T, pc, rat
print("\n== exact enumeration (853 776 labellings per pool); two-sided per clause; pool p; family p over c2+c8")
for name, rows, pairs, cells in (("aa5", R5, [("B", "C"), ("B", "P"), ("P", "C")], ["c2-100", "c8-100"]), ("aa7", R7, [("B", "C")], ["c8-100"])):
    for a, b in pairs:
        pt = []
        for cell in cells:
            ep, p, T, pc, rat = pair(rows, cell, a, b)
            pt.append((ep, T))
            print(f"{name} {b}/{a} {cell}: pool p={p:.4f} T={T:.4f}  " + "  ".join(f"{c.split('/')[0][:10]}:{rat[c]:.4f}(p{pc[c]:.4f})" for c in cm.CL5))
        if len(cells) > 1:
            fp, T = cm.family_p(pt)
            print(f"   {name} {b}/{a} FAMILY exact p={fp:.4f} (T={T:.4f})")

# critical min-p of one 5-clause pool and of the 10-clause family
ep, p, T, pc, rat = pair(R5, "c8-100", "B", "C")
ep2, *_ = pair(R5, "c2-100", "B", "C")
sm = ep.sorted_minp
print("\ncritical min-p (5 % point) of the aa5 c8 pool null: largest t with F(t)<=0.05:", max(t for t in np.unique(sm) if ep.cdf(t) <= 0.05), " attained size:", ep.cdf(max(t for t in np.unique(sm) if ep.cdf(t) <= 0.05)))
cands = sorted(set(np.unique(ep.sorted_minp)) | set(np.unique(ep2.sorted_minp)))
ok = [t for t in cands if 1 - (1 - ep.cdf(t)) * (1 - ep2.cdf(t)) <= 0.05]
print("critical min-p of the 10-clause family:", max(ok), "attained size", 1 - (1 - ep.cdf(max(ok))) * (1 - ep2.cdf(max(ok))))

# sign consistency C vs B across the two sessions, c8, all five clauses
print("\n== c8 C/B median ratio, aa5 then aa7 (seats re-installed between sessions: /dev/shm/ldaa5 vs /dev/shm/ldaa7)")
for c in cm.CL5 + ["ldm2", "wall_s"]:
    out = []
    for rows in (R5, R7):
        b = [cm.val(r, c) for r in rows if r["cell"] == "c8-100" and r["arm"] == "B"]; k = [cm.val(r, c) for r in rows if r["cell"] == "c8-100" and r["arm"] == "C"]
        out.append((cm.med(k) / cm.med(b), np.mean(k) / np.mean(b)))
    print(f"  {c:20s} aa5 med {out[0][0]:.4f} mean {out[0][1]:.4f} | aa7 med {out[1][0]:.4f} mean {out[1][1]:.4f}")
