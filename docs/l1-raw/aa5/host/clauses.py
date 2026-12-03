import sys, os
T, LD = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st, offbulk_family as fam
rows = rw.load_rows(LD)
for r in rows: r.setdefault("stage", "A")
print("rows", len(rows))
CELLS = ["c2-100", "c8-100"]
cl = fam._clauses_for("A", False, True)
print("clauses", cl)
def pools(a, b, drop=None):
    out = []
    for c in CELLS:
        base = [r for r in rows if r["cell"] == c and r["arm"] == a]
        cand = [r for r in rows if r["cell"] == c and r["arm"] == b]
        cls = [x for x in cl if (c, x[0]) != drop]
        out.append(st.Pool(("A", c), base, cand, cls, rw.clause_value, rw.is_bad))
    return out
for a, b in (("B", "C"), ("B", "P"), ("P", "C")):
    f = st.rank_minp(pools(a, b))
    print(f"== {b} vs {a}: family p={f['p']:.4f} argmin={f['argmin']}")
    for (key, n), p in sorted(f["p_true"].items()):
        base = [r for r in rows if r["cell"] == key[1] and r["arm"] == a]
        cand = [r for r in rows if r["cell"] == key[1] and r["arm"] == b]
        sign = next(sg for nn, sg, _ in cl if nn == n)
        d = st.d80(base, n, rw.clause_value, sign)
        mb = st.median([rw.clause_value(r, n) for r in base]); mc = st.median([rw.clause_value(r, n) for r in cand])
        ratio = mc / mb if mb else None
        loo = st.rank_minp(pools(a, b, drop=(key[1], n)))["p"] if a == "B" and b == "C" else None
        print(f"  {key[1]}/{n:20s} p={p:.4f} d80={d:.4f} ratio={ratio:.4f} |r-1|/d80={abs(ratio-1)/d:.2f} family_without={loo}")
