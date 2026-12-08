#!/usr/bin/env python3
"""Tests for the exact permutation null (rank_minp / statistic_rank method="exact"): brute force on small pools, agreement with Monte Carlo, the feasibility limit,
and the frozen default (Monte Carlo) value. Run: python3 test_exact_null.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import itertools
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_stats as st  # noqa: E402
import place41b_score as pb  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:1500]) if not ok else ""))
    if not ok:
        fails += 1


def mkrows(rng, per, k, names, ties=False, dnf=(), shift1=0.8):
    """per = rows per seed per arm; k arms: base rows first then cand rows. -> (base, cand)"""
    base, cand = [], []
    for sd in ("a", "b"):
        for arm, lst, shift in ((0, base, 0.0), (1, cand, shift1)):
            for i in range(per):
                r = {"seed": sd, "arm": arm, "i": i}
                for n in names:
                    v = rng.gauss(shift, 1.0)
                    r[n] = round(v) if ties else v
                lst.append(r)
    for j in dnf:
        cand[j]["dnf"] = True
    return base, cand


VAL = lambda r, n: r.get(n)  # noqa: E731
BAD = lambda r: bool(r.get("dnf"))  # noqa: E731


def mkpool(key, base, cand, clauses):
    return st.Pool(key, base, cand, clauses, VAL, BAD)


def brute(pools):
    """Independent enumeration over every within-seed labelling of every pool (no shared code with the exact core beyond the pools' own score vectors)."""
    out = {"p_true": {}, "F": {}}
    tot_by = {}
    for p in pools:
        per_seed = [[c for c in itertools.combinations(p.groups[s], p.k[s])] for s in p.seeds]
        labs = [sum(t, ()) for t in itertools.product(*per_seed)]
        tot = len(labs)
        tot_by[p.key] = tot
        sums = {n: [sum(p.scores[n][i] for i in lab) for lab in labs] for n, _, _ in p.clauses}
        pk = []
        pl = {}
        for n, _, sd in p.clauses:
            allv = sums[n]
            st_true = sum(p.scores[n][i] for i in p.true)
            def pf(v, allv=allv, sd=sd):
                ge = sum(1 for x in allv if x >= v) / tot
                if sd == "one":
                    return ge
                le = sum(1 for x in allv if x <= v) / tot
                return min(1.0, 2 * min(ge, le))
            out["p_true"][(p.key, n)] = pf(st_true)
            pl[n] = [pf(v) for v in sums[n]]
        out["F"][p.key] = [min(pl[n][j] for n in pl) for j in range(tot)]
    T = min(out["p_true"].values())
    q = 1.0
    for p in pools:
        m = out["F"][p.key]
        q *= 1.0 - sum(1 for x in m if x <= T + 1e-12) / len(m)
    out["T"], out["p"] = T, 1.0 - q
    out["n"] = sum(tot_by.values())
    return out


# (a) brute force, 2 seeds x (3 + 3) rows, several clauses, ties, one- and two-sided, a DNF
rng = random.Random(21)
cases = []
b1, c1 = mkrows(rng, 3, 2, ("x", "y", "z"))
b2, c2 = mkrows(rng, 3, 2, ("x", "y", "z"), ties=True)
b3, c3 = mkrows(rng, 3, 2, ("x", "y", "z"), dnf=(1,))
cases.append(("one-sided", [mkpool("P1", b1, c1, [("x", 1, "one"), ("y", -1, "one"), ("z", 1, "one")])]))
cases.append(("two-sided with ties", [mkpool("P2", b2, c2, [("x", 1, "two"), ("y", 1, "two"), ("z", 1, "two")])]))
cases.append(("mixed sidedness, a DNF cand row, two pools", [mkpool("P3", b3, c3, [("x", 1, "one"), ("y", 1, "two"), ("z", -1, "one")]), mkpool("P1", b1, c1, [("x", 1, "two"), ("y", -1, "one")])]))
for label, pools in cases:
    bf = brute(pools)
    ex = st.rank_minp(pools, method="exact")
    check(f"exact == brute force ({label}): every clause p, T, family p",
          all(abs(ex["p_true"][k] - v) < 1e-12 for k, v in bf["p_true"].items()) and abs(ex["T_true"] - bf["T"]) < 1e-12 and abs(ex["p"] - bf["p"]) < 1e-12 and ex["method"] == "exact" and ex["n_perm"] == bf["n"],
          (ex["p"], bf["p"], ex["T_true"], bf["T"], ex["n_perm"], bf["n"]))
# the same through place41b_score.statistic_rank: build ledger rows for one cell
rows = []
rng = random.Random(33)
for arm in ("B", "S"):
    for sd in ("42", "7"):
        for rep in range(1, 4):
            rows.append({"cell": "c1s-400", "store": "def", "arm": arm, "seed": sd, "rep": rep, "status": "LIVE", "dnf": False, "mbps": rng.gauss(800 if arm == "B" else 790, 8),
                         "cpu_cli": rng.gauss(4.0 if arm == "B" else 4.1, 0.1), "cpu_srv": rng.gauss(5.0, 0.1), "cli_lag_E": rng.gauss(900, 20), "srv_lag_E": rng.gauss(900, 20), "bytes": 400000000, "src": 400000})
cs = [("c1s-400", "def")]
ex = pb.statistic_rank(rows, "B", "S", cells=cs, clause_set="v3", method="exact")
pool = pb.Pool(rows, "c1s-400", "B", "S", with_crash=True, clause_set="v3")
sc = pb.rank_scores(pool)
spec = [st.Pool("c1s-400", pool.ref_rows, pool.test_rows, [(n, sg, "one") for n, _, sg in pool.defs], lambda r, n: dict((nn, kk) for nn, kk, _ in pool.defs).get(n) and pb.value(r, "c1s-400", dict((nn, kk) for nn, kk, _ in pool.defs)[n]), BAD)]
bf = brute(spec)
check("statistic_rank(method=exact) == brute force on a 3 + 3 per seed cell (clause p, T, p)", all(abs(ex["p_true"][("c1s-400", n)] - bf["p_true"][("c1s-400", n)]) < 1e-12 for n, _, _ in pool.defs)
      and abs(ex["p"] - bf["p"]) < 1e-12 and abs(ex["T_true"] - bf["T"]) < 1e-12 and ex["n_perm"] == bf["n"], (ex["p"], bf["p"]))

# (b) exact against Monte Carlo at 200 000 on a 12 + 12 pool (6 + 6 per seed)
# The MC family p is NOT an unbiased estimate of the exact one when clauses share lattice values: a labelling whose clause p equals T_true exactly counts for sure in the exact null, for ~half in
# the MC (its own noisy table). So: every clause p and a single-clause family p are compared to MC within 4 binomial SEs; the multi-clause family p is compared to a draw-based estimate that uses
# the EXACT clause tables (an independent tabulation here), also within 4 SEs; the plain MC family p is printed, not asserted.
def tables(p):
    per = [list(itertools.combinations(p.groups[s], p.k[s])) for s in p.seeds]
    out = {}
    for n, _, sd in p.clauses:
        sums = [[sum(p.scores[n][i] for i in c) for c in lst] for lst in per]
        cnt = {}
        for a_ in sums[0]:
            for b_ in sums[1]:
                cnt[a_ + b_] = cnt.get(a_ + b_, 0) + 1
        tot = sum(cnt.values())
        d = {}
        for v in cnt:
            ge = sum(c for x, c in cnt.items() if x >= v) / tot
            le = sum(c for x, c in cnt.items() if x <= v) / tot
            d[v] = ge if sd == "one" else min(1.0, 2 * min(ge, le))
        out[n] = d
    return out


rng = random.Random(5)
bb, cc = mkrows(rng, 6, 2, ("x", "y", "z"), shift1=0.3)
pl = [mkpool("P", bb, cc, [("x", 1, "one"), ("y", 1, "two"), ("z", -1, "one")])]
ex = st.rank_minp(pl, method="exact")
mc = st.rank_minp(pl, n_perm=200000)
tb = tables(pl[0])
drng = random.Random(9)
hits = 0
for _ in range(200000):
    sel = pl[0].draw(drng)
    if min(tb[n][sum(pl[0].scores[n][i] for i in sel)] for n, _, _ in pl[0].clauses) <= ex["T_true"] + 1e-12:
        hits += 1
se = math.sqrt(ex["p"] * (1 - ex["p"]) / 200000)
print("     (12 + 12 pool: exact family p %.4f, MC family p %.4f, draws on the exact tables %.4f)" % (ex["p"], mc["p"], hits / 200000))
check("12 + 12 pool: every clause p, exact vs Monte Carlo at n_perm 200 000, within 4 binomial SEs; 924 x 924 labellings",
      ex["n_perm"] == 924 * 924 and all(abs(ex["p_true"][k] - mc["p_true"][k]) <= 4 * math.sqrt(max(ex["p_true"][k] * (1 - ex["p_true"][k]), 1e-4) / 200000) + 1e-5 for k in ex["p_true"]), (ex["p_true"], mc["p_true"]))
check("12 + 12 pool: the exact family p is within 4 binomial SEs of 200 000 draws scored on the exact clause tables", abs(ex["p"] - hits / 200000) <= 4 * se, (ex["p"], hits / 200000, se))
one = [mkpool("P", bb, cc, [("x", 1, "one")])]
e1, m1 = st.rank_minp(one, method="exact"), st.rank_minp(one, n_perm=200000)
check("12 + 12 single-clause pool: the exact family p (= the clause p) is within 4 binomial SEs of Monte Carlo", abs(e1["p"] - m1["p"]) <= 4 * math.sqrt(e1["p"] * (1 - e1["p"]) / 200000), (e1["p"], m1["p"]))

# (c) infeasible
big = mkrows(random.Random(1), 8, 2, ("x",))      # 8 + 8 per seed: C(16, 8)^2 = 165 million
try:
    st.rank_minp([mkpool(("A", "c8-100"), big[0], big[1], [("x", 1, "one")])], method="exact")
    raised = None
except ValueError as e:
    raised = str(e)
check("an infeasible pool (C(16,8)^2 labellings) raises ValueError naming the pool", raised is not None and "c8-100" in raised, raised)
try:
    st.rank_minp(pl, method="bogus")
    bad = False
except ValueError:
    bad = True
check("an unknown method raises", bad)

# (d) the default call is unchanged (frozen from before the change: Monte Carlo, n_perm 2000, seed 4141)
rng = random.Random(77)
fb, fc = mkrows(rng, 6, 2, ("x", "y", "z"))
fz = [mkpool(("A", "c2"), fb, fc, [("x", 1, "one"), ("y", 1, "two")]), mkpool(("R", "c8"), fb, fc, [("z", -1, "one"), ("x", 1, "two")])]
d = st.rank_minp(fz, n_perm=2000)
FROZEN = {"p": 0.0034982508745627187, "T_true": 0.0009995002498750624, "argmin": (("A", "c2"), "y")}
check("the default (method mc) is unchanged: frozen p, T_true, argmin, n_perm, method key absent from nothing else", FROZEN["p"] is not None and d["p"] == FROZEN["p"] and d["T_true"] == FROZEN["T_true"] and d["argmin"] == FROZEN["argmin"]
      and d["n_perm"] == 2000, (d["p"], d["T_true"], d["argmin"], d["p_true"]))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
