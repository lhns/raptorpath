#!/usr/bin/env python3
"""The statistics of the off-Bulk guard (docs/derivations/guard-offbulk.md section 3): rank-minp over pools keyed by (stage, cell), one- or two-sided per clause,
the exact one-sided rank-sum for the gauge and the readouts, and the realised d80 of a clause. Pure python (the test image has no numpy)."""
import itertools
import math
import random

import place41b_score as pb

N_PERM = pb.N_PERM
RNG_SEED = pb.RNG_SEED
P_FAIL = 0.05
EPS = 1e-12


class Pool:
    """One (stage, cell) pool. `base` and `cand` are lists of rows (a DNF or crash row is the worst rank on every clause); `clauses` is [(name, sign, sided)], sign -1 when lower is worse,
    sided "one" (CAND worse) or "two"; `value(row, clause)` reads a clause. Rows are ranked within seed (place41b_score.rank_scores' rule): the base rows first, then the cand rows."""

    def __init__(self, key, base, cand, clauses, value, bad):
        self.key = key
        self.rows = list(base) + list(cand)
        self.nb, self.nc = len(base), len(cand)
        self.true = list(range(self.nb, self.nb + self.nc))
        self.clauses = list(clauses)
        self.bad = [bool(bad(r)) for r in self.rows]
        self.vals = {n: [value(r, n) for r in self.rows] for n, _, _ in self.clauses}
        self.seeds = sorted({r["seed"] for r in self.rows})
        self.groups = {s: [i for i, r in enumerate(self.rows) if r["seed"] == s] for s in self.seeds}
        self.k = {s: sum(1 for i in self.true if self.rows[i]["seed"] == s) for s in self.seeds}
        self.scores = {}
        inf = math.inf
        for n, sg, sided in self.clauses:
            v = [0.0] * len(self.rows)
            for s, idxs in self.groups.items():
                ranks = pb._midranks([inf if self.bad[i] else (None if self.vals[n][i] is None else (sg if sided == "one" else 1) * self.vals[n][i]) for i in idxs])
                for i, r in zip(idxs, ranks):
                    v[i] = r
            self.scores[n] = v

    def draw(self, rng):
        sel = []
        for s in self.seeds:
            sel += rng.sample(self.groups[s], self.k[s])
        return sel


def rank_minp(pools, n_perm=N_PERM, seed=RNG_SEED, method="mc"):
    """The stratified rank-sum min-p over every clause of every pool (place41b_score.statistic_rank's algorithm, one joint RNG stream in pool order). A one-sided clause's p is the share of the N + 1
    labellings with a rank sum >= the labelling's own (ties extreme); a two-sided clause's is min(1, 2 min(share >=, share <=)). The labelling's score is the min over its clauses; the family p is the share
    of labellings whose min-p <= the true one. method="exact" enumerates every within-seed labelling instead of drawing (place41b_score.exact_minp: the same scores, the exact null, family p =
    1 - prod(1 - F_pool(T_true)); n_perm and seed are ignored, the result's n_perm is the labelling count and a pool over place41b_score.EXACT_MAX labellings raises ValueError).
    -> dict(p, T_true, p_true {(pool key, clause): p}, argmin, n_perm, n_clauses, method)"""
    import bisect
    if method == "exact":
        r = pb.exact_minp([{"key": p.key, "groups": p.groups, "k": p.k, "true": p.true, "clauses": [(n, sd) for n, _, sd in p.clauses], "scores": p.scores} for p in pools])
        return {"p": r["p"], "T_true": r["T_true"], "p_true": r["p_true"], "argmin": r["argmin"], "n_perm": r["n_perm"], "n_clauses": r["n_clauses"], "method": "exact"}
    if method != "mc":
        raise ValueError(f"unknown null method {method!r} (mc | exact)")
    keys = [(p.key, n) for p in pools for n, _, _ in p.clauses]
    sided = {(p.key, n): sd for p in pools for n, _, sd in p.clauses}
    S = {k: [] for k in keys}
    rng = random.Random(seed)
    for _ in range(n_perm):
        for p in pools:
            sel = p.draw(rng)
            for n, _, _ in p.clauses:
                v = p.scores[n]
                S[(p.key, n)].append(sum(v[i] for i in sel))
    S_true = {(p.key, n): sum(p.scores[n][i] for i in p.true) for p in pools for n, _, _ in p.clauses}
    N1 = n_perm + 1
    pk = {}
    for k in keys:
        allv = sorted(S[k] + [S_true[k]])
        ge = {v: (N1 - bisect.bisect_left(allv, v)) / N1 for v in set(allv)}
        if sided[k] == "one":
            pk[k] = ge
        else:
            pk[k] = {v: min(1.0, 2 * min(ge[v], bisect.bisect_right(allv, v) / N1)) for v in set(allv)}
    p_true = {k: pk[k][S_true[k]] for k in keys}
    T_true = min(p_true.values()) if p_true else 1.0
    hits = 1
    for i in range(n_perm):
        if keys and min(pk[k][S[k][i]] for k in keys) <= T_true + EPS:
            hits += 1
    arg = min(keys, key=lambda k: p_true[k]) if keys else None
    return {"p": hits / N1, "T_true": T_true, "p_true": p_true, "argmin": arg, "n_perm": n_perm, "n_clauses": len(keys), "method": "mc"}


def exact_rank_sum_p(ref, test, worse=1, two_sided=False):
    """The exact rank-sum p over ALL C(n1+n2, n2) relabellings (midranks for ties), by a subset-sum count on doubled integer ranks. One-sided: `test` WORSE (worse=1: larger; -1: smaller).
    Two-sided: min(1, 2 min(p_larger, p_smaller)). Equal to s67_score.exact_mw_p for worse=1."""
    vals = list(ref) + list(test)
    n1, n2 = len(ref), len(test)
    rk = [int(round(2 * r)) for r in pb._midranks([worse * v if not two_sided else v for v in vals])]
    obs = sum(rk[n1:])
    dp = [dict() for _ in range(n2 + 1)]
    dp[0][0] = 1
    for r in rk:
        for j in range(min(n2, len(rk)), 0, -1):
            for s, c in list(dp[j - 1].items()):
                dp[j][s + r] = dp[j].get(s + r, 0) + c
    tot = sum(dp[n2].values())
    ge = sum(c for s, c in dp[n2].items() if s >= obs) / tot
    if not two_sided:
        return ge
    le = sum(c for s, c in dp[n2].items() if s <= obs) / tot
    return min(1.0, 2 * min(ge, le))


def median(v):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def d80(base_rows, clause, value, sign=1):
    """The realised d80 of a clause: the q95 of |x| over the half-per-seed splits of the BASE rows (place41b_score.resolution's reading; x = the relative median shift, worse side by `sign`).
    None when fewer than 2 rows per seed or no value."""
    vals = [value(r, clause) for r in base_rows]
    seeds = sorted({r["seed"] for r in base_rows})
    groups = {s: [i for i, r in enumerate(base_rows) if r["seed"] == s] for s in seeds}
    if any(len(g) < 2 for g in groups.values()):
        return None
    splits = [sum(c, ()) for c in itertools.product(*[list(itertools.combinations(groups[s], len(groups[s]) // 2)) for s in seeds])]
    xv = []
    for sel in splits:
        ss = set(sel)
        ref = [i for i in range(len(base_rows)) if i not in ss]
        x = pb.x_of(vals, sel, ref, sign)
        if x is not None:
            xv.append(abs(x))
    return pb.q95(xv)
