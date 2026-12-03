import sys, statistics as S
T, LD = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st, offbulk_family as fam
rows = rw.load_rows(LD)
c8 = [r for r in rows if r["cell"] == "c8-100"]
gp = lambda r: rw.clause_value(r, "goodput")
print("c8 rows, sorted by goodput:")
for r in sorted(c8, key=gp, reverse=True):
    print(f"  {r['arm']} s{r['seed']} r{r['rep']} gp={gp(r):.3f} share={r['twin_share']:.4f} wrtt={r['twin_share_wrtt']:.4f} delay={rw.clause_value(r,'inorder_delay_mean'):.1f}")
low = lambda r: r["twin_share"] < 0.90
B = [r for r in c8 if r["arm"] == "B"]; C = [r for r in c8 if r["arm"] == "C"]; P = [r for r in c8 if r["arm"] == "P"]
def p2(b, c, cl="goodput"): return st.exact_rank_sum_p([rw.clause_value(r, cl) for r in b], [rw.clause_value(r, cl) for r in c], two_sided=True)
def pool_p(b, c):
    pool = st.Pool(("A", "c8-100"), b, c, [("goodput", -1, "two")], rw.clause_value, rw.is_bad)
    return st.rank_minp([pool])["p_true"][(("A", "c8-100"), "goodput")]
for nm, cc in (("all 12", C), ("without 3 low-T-window", [r for r in C if not low(r)])):
    print(f"C vs B goodput {nm}: n={len(cc)} C med {S.median(gp(r) for r in cc):.3f} B med {S.median(gp(r) for r in B):.3f} ratio {S.median(gp(r) for r in cc)/S.median(gp(r) for r in B):.4f} exact2 p={p2(B, cc):.4f} stratified p={pool_p(B, cc):.4f}")
lowC = [r for r in C if low(r)]
allc8 = sorted(c8, key=gp, reverse=True)
for r in lowC:
    print(f"low row C s{r['seed']} r{r['rep']}: goodput rank {allc8.index(r)+1} of 36, rank within C {sorted(C, key=gp, reverse=True).index(r)+1} of 12")
# outliers per arm, delay
for cl in ("inorder_delay_mean", "goodput", "cpu_cli/GB"):
    for arm, rs in (("B", B), ("P", P), ("C", C)):
        v = sorted(rw.clause_value(r, cl) for r in rs)
        med = S.median(v); mad = S.median(abs(x - med) for x in v)
        print(f"{cl} {arm}: min {v[0]:.2f} med {med:.2f} max {v[-1]:.2f} MAD {mad:.2f} max/med {v[-1]/med:.3f} min/med {v[0]/med:.3f} d80(self) {st.d80(rs, cl, rw.clause_value, 1):.4f}")
for r in sorted(B, key=lambda r: -rw.clause_value(r, "inorder_delay_mean"))[:3]:
    print("B top delay", r["seed"], r["rep"], rw.clause_value(r, "inorder_delay_mean"), gp(r))
