import sys, os, json, statistics as S
T, RUN = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st, offbulk_family as fam
ld = os.path.join(RUN, "a", "ld.log")
rows = rw.load_rows(ld)
raw = [json.loads(l[7:]) for l in open(ld, encoding="utf-8", errors="replace") if l.startswith("P69ROW ")]
print("rows", len(rows), "cells", {r["cell"] for r in rows}, "arms", sorted({r["arm"] for r in rows}))
print("shas", {r["bin_sha"] for r in raw}, "seeds", sorted({str(r["seed"]) for r in rows}), "bytes", {r["bytes"] for r in raw}, "status", {r["status"] for r in raw})
print("seats", sorted({(r["arm"], r["seat"]) for r in raw}))
order = [f"{r['arm']} {r['seed']} {r['rep']}" for r in rows]
want = [" ".join(l.split()[2:5]) for l in open(os.path.join(RUN, "confirm-order.txt")) if l.strip()]
print("ledger order equals confirm-order.txt:", order == want)
print("seconds", min(r["seconds"] for r in raw), max(r["seconds"] for r in raw))
cl = fam._clauses_for("A", False, True)
B = [r for r in rows if r["arm"] == "B"]; C = [r for r in rows if r["arm"] == "C"]
pool = st.Pool(("A", "c8-100"), B, C, cl, rw.clause_value, rw.is_bad)
f = st.rank_minp([pool])
print("CONFIRM pool p (rank-minp, 5 clauses, N_PERM 10000, seed 4141) = %.4f argmin %s" % (f["p"], f["argmin"]))
for (k, n), p in sorted(f["p_true"].items()):
    mb = S.median(rw.clause_value(r, n) for r in B); mc = S.median(rw.clause_value(r, n) for r in C)
    print(f"  {n:20s} p={p:.4f} C/B={mc/mb:.4f} d80={st.d80(B, n, rw.clause_value, 1):.4f}")
wc = fam.window_cell([r.get("twin_share") for r in C])
print("T-window window_cell on fresh CAND rows:", {k: v for k, v in wc.items() if k != "have"}, "CAND rows below 0.90:", sum(1 for r in C if r["twin_share"] < 0.9), "BASE below:", sum(1 for r in B if r["twin_share"] < 0.9))
# carry-over: per row, predecessor arm
gp = lambda r: rw.clause_value(r, "goodput")
for cln in ("goodput", "cpu_srv/GB"):
    for arm in "BC":
        d = {}
        for i, r in enumerate(rows):
            if r["arm"] != arm: continue
            pred = rows[i-1]["arm"] if i else "-"
            d.setdefault(pred, []).append(rw.clause_value(r, cln))
        print(cln, arm, {k: (len(v), round(S.median(v), 3)) for k, v in sorted(d.items())})
    for sd in ("43", "8"):
        b = [rw.clause_value(r, cln) for r in B if str(r["seed"]) == sd]; c = [rw.clause_value(r, cln) for r in C if str(r["seed"]) == sd]
        print(f"  {cln} seed {sd} ({'C after B' if sd=='43' else 'B after C'}): C/B {S.median(c)/S.median(b):.4f} exact2 p {st.exact_rank_sum_p(b, c, two_sided=True):.4f}")
