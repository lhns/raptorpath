import sys
T, LD = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st
rows = rw.load_rows(LD)
c8 = [r for r in rows if r["cell"] == "c8-100"]
B = [r for r in c8 if r["arm"] == "B"]; C = [r for r in c8 if r["arm"] == "C"]; P = [r for r in c8 if r["arm"] == "P"]
def pp(b, c, cl):
    pool = st.Pool(("A", "c8-100"), b, c, [(cl, -1, "two")], rw.clause_value, rw.is_bad)
    return st.rank_minp([pool])["p_true"][(("A", "c8-100"), cl)]
Bx = [r for r in B if not (str(r["seed"]) == "7" and str(r["rep"]) == "2")]
print("goodput C vs B without B s7 r2 (86.73):", round(pp(Bx, C, "goodput"), 4))
print("goodput C vs P:", round(pp(P, C, "goodput"), 4), " P vs B:", round(pp(B, P, "goodput"), 4))
hi = lambda r: (str(r["seed"]), str(r["rep"])) in {("7", "5"), ("42", "5"), ("7", "4")}
print("d80 delay of B without its 3 high rows:", round(st.d80([r for r in B if not hi(r)], "inorder_delay_mean", rw.clause_value, 1), 4))
print("delay C vs B p:", round(pp(B, C, "inorder_delay_mean"), 4), " without B high rows:", round(pp([r for r in B if not hi(r)], C, "inorder_delay_mean"), 4))
# order: which arm ran just before each c8 row (rows in ledger order)
for arm in "BPC":
    prev = {}
    for i, r in enumerate(rows):
        if r["cell"] == "c8-100" and r["arm"] == arm:
            k = rows[i-1]["arm"] + "@" + rows[i-1]["cell"][:2]
            prev[k] = prev.get(k, 0) + 1
    print("c8", arm, "preceded by", dict(sorted(prev.items())))
