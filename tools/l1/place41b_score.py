#!/usr/bin/env python3
"""The §41b guard: an A/A-calibrated, one-sided, pooled-relabelling statistic (docs/status.md "## 41b").

    place41b_score.py score <ledger>...     the real scoring: arms BASE (12 per cell), MAIN (6), WIRE (6, reported only)
    place41b_score.py dry <ledger>...       the same code on a ledger with fewer BASE rows (§41's: BASE 6, MAIN 6 per cell)
    options: --method relabel-max (the registered 41b statistic, default) | rank-minp (stratified rank sums, min-p; status 47 candidate)
             --guard   four cells (c1s c1d c2 c8), CAND against BASE, no WIRE arm

Fixed by the spec, implemented exactly:
  * per cell the rows of BASE and the tested arm are pooled; one relabelling picks, per seed, as many rows as the tested arm
    has for that seed (3 + 3 for the real design) as "tested"; the rest are the reference;
  * clause value x_c = worse-signed (med(sel) - med(ref)) / med(ref): lower goodput, higher client / server CPU per GB, higher
    lag_E_cli / lag_E_srv, higher rtp floor per leg are worse;
  * z_c = x_c / sd_c, sd_c the (sample) sd of x_c over N_PERM = 10 000 relabellings, RNG seed 4141 (random.Random, one stream:
    relabelling i draws for cell c1s then c1d, seeds in sorted order, random.sample of the index range);
  * T = the max of z_c over every clause of both cells; p = share of relabellings with T >= T(true); PASS iff p > 0.05;
  * the resolution table (BASE alone, printed first): per clause the q95 of |x_c| over the "half of each seed" splits of the BASE
    rows (3 + 3 vs 6 for 12 BASE rows; the rank is ceil(0.95 n) of the sorted values), beside the §21 tolerance.
Rows: LIVE and not DNF; a row lacking a clause value is skipped for that clause only.
"""
import itertools
import math
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import l1common as lc  # noqa: E402
import stage3_parse as sp  # noqa: E402
from l1ab import spread_rel  # noqa: E402

N_PERM = 10000
RNG_SEED = 4141
P_PASS = 0.05
SLOW_FRAC = 0.5                 # a completed row below this fraction of the pooled cell median goodput is listed (reported only)
CELLS = [("c1s-400", "def"), ("c1d-400", "def")]
# Status 47: the guard on the merge candidate runs at four cells (BASE n = 12, CAND n = 6 each), the same statistic over all their clauses.
CELLS_GUARD = [("c1s-400", "def"), ("c1d-400", "def"), ("c2-100", "def"), ("c8-100", "def")]

# Status 41d: the guard's clause-set version. v1 (the default, every existing plan) is status 47's set; v2 drops the start-up RTT floor from scoring
# everywhere (it stays on the rows, reported) and scores the in-order delay mean at the cells that carry 600 MB rows. A set is data: "floor" = the
# cells that score rtp_floor_p<i> (None = every cell), "inorder" = the cells that score inorder_delay_mean. A dict in this shape may be passed instead
# of a name (the dry run's splice is one). The version rides as a parameter (and in the resolution tasks), never as ambient state.
LONG_CELLS = ("c2-100", "c8-100")
MIN_TICK_S = 30.0                # v2: a long-cell row whose last [DIAG] tick is earlier than this is VOID (re-run), never neutral-rank filled
GUARD_SETS = {"v1": {"floor": None, "inorder": ()}, "v2": {"floor": (), "inorder": LONG_CELLS}}
# Status 41e: clause set v3 (docs/derivations/reg-bbr-stack-promotion.md section 3.1; bbr-scoring-audit.md sections 1.4 and 2.2). v2's clauses with three changes:
#   "wire"      the cells where wire overhead (egress datagrams per source datagram, a free axis) replaces goodput: c2, where main keeps the link 99.7-99.9 % busy
#               (measurement-discipline rule 16: under 5 % headroom no throughput clause, the same for no-regression clauses);
#   "reported"  clauses printed beside the label and never scored: c2 goodput (rule 16) and the four clauses the stored B rows cannot resolve (audit 1.4);
#   "trade"     the CPU clauses are trade clauses (form section 3.4) with an upper band on the CAND/BASE median ("trade_band", coordinator-declared from S06's
#               registered server CPU flag). TRADE iff the family fails, the family minus the trade clauses reads p > 0.05 and every trade ratio is inside the band.
# Stage G has no confirmation run (the form keeps 41d's own rule, section 3.3). Read through score_v3, never through the 41d report path.
GUARD_SETS["v3"] = {"floor": (), "inorder": LONG_CELLS, "wire": ("c2-100",),
                    "reported": {"c1s-400": ("cpu_srv/GB",), "c1d-400": ("goodput",), "c2-100": ("goodput", "lag_E_srv"), "c8-100": ("lag_E_cli",)},
                    "trade": ("cpu_cli/GB", "cpu_srv/GB"), "trade_band": 1.12,
                    # the measurement's resolution at the band: the largest shift of an identical-seat pair's CPU medians at c8 (the aa5 / aa7 A/A sessions: client ~2.3 %, server ~6 %). A trade ratio within `res` of the
                    # band is an EDGE reading (the owner reads it; the label never changes), outside it RESOLVED.
                    "trade_res": {"cpu_cli/GB": 0.023, "cpu_srv/GB": 0.06}}


def trade_reading(ratio, clause, band, res):
    """RESOLVED when the CAND/BASE median ratio is farther than the clause's resolution from the band, EDGE when within it, UNREAD when the ratio is missing (res: GUARD_SETS[..]["trade_res"])."""
    if ratio is None:
        return "UNREAD"
    r = (res or {}).get(clause)
    return "RESOLVED" if r is not None and abs(ratio - band) > r else "EDGE"


def clause_set_of(clause_set):
    return GUARD_SETS[clause_set] if isinstance(clause_set, str) else clause_set


def _all_defs(cell, cs):
    d = [("goodput", "mbps", -1), ("cpu_cli/GB", "cpu_cli", 1), ("cpu_srv/GB", "cpu_srv", 1),
         ("lag_E_cli", "cli_lag_E", 1), ("lag_E_srv", "srv_lag_E", 1)]
    if cell in cs.get("wire", ()):
        d.insert(1, ("wire_overhead", "wire_overhead", 1))
    if cs["floor"] is None or cell in cs["floor"]:
        d += [(f"rtp_floor_p{i}", f"rtp_floor_p{i}", 1) for i in range(sp.N_LEGS[cell])]
    if cell in cs["inorder"]:
        d.append(("inorder_delay_mean", "inorder_mean", 1))
    return d


def clause_defs(cell, clause_set="v1"):
    """[(name, row key, worse sign)]: sign +1 = higher is worse. The scored clauses of the set at the cell."""
    cs = clause_set_of(clause_set)
    rep = (cs.get("reported") or {}).get(cell, ())
    return [x for x in _all_defs(cell, cs) if x[0] not in rep]


def reported_defs(cell, clause_set="v1"):
    """The set's reported-only clauses at the cell (v3: rule 16 and the blind clauses), [] for v1 / v2."""
    cs = clause_set_of(clause_set)
    rep = (cs.get("reported") or {}).get(cell, ())
    return [x for x in _all_defs(cell, cs) if x[0] in rep]


def trade_defs(clause_set="v1"):
    """{cell: [trade clause names]} over the guard cells: the set's trade clauses that it scores there ({} without a trade rule)."""
    cs = clause_set_of(clause_set)
    if not cs.get("trade"):
        return {}
    return {c: [n for n, _, _ in clause_defs(c, cs) if n in cs["trade"]] for c, _ in CELLS_GUARD}


def wire_overhead(r, cell):
    """The harness's [TRUTH] egress datagrams summed over the cell's legs, per source datagram the sender counted (`src`): a free axis at the link ceiling."""
    eg = [r.get(f"truth_egress_p{i}") for i in range(sp.N_LEGS[cell])]
    src = r.get("src")
    if any(e is None for e in eg) or not src:
        return None
    return sum(eg) / src


def value(r, cell, key):
    if key == "wire_overhead":
        return None if r.get("dnf") else wire_overhead(r, cell)
    if r.get("dnf") or r.get(key) is None:
        return None
    if key in ("cpu_cli", "cpu_srv"):
        b = r.get("bytes") or sp.CELL_SPEC[cell][3]       # plan 48 sizes its cells itself and records the row's bytes
        return r[key] / (b / 1e9)
    return r[key]


def med(v):
    v = [x for x in v if x is not None]
    return lc.med(v) if v else None


def x_of(vals, sel, ref, sign):
    ms, mr = med([vals[i] for i in sel]), med([vals[i] for i in ref])
    if ms is None or not mr:
        return None
    return sign * (ms - mr) / mr


def q95(v):
    v = sorted(v)
    return v[max(0, math.ceil(0.95 * len(v)) - 1)] if v else None


def live(rows, cell, arm):
    return [r for r in rows if r["status"] == "LIVE" and r["cell"] == cell and r["store"] == "def" and r["arm"] == arm]


# A CRASH (rc != 0 -> VOID-RC; no summary -> NO_DATA) is never replaced and, like a DNF, is the worst rank on every clause of its cell in the rank
# statistic (status 47). Rows voided by a witness (WITNESS-FAIL, CONTAMINATED, VOID-COTENANT, VOID-ONDISK) are replaceable and are not scored.
CRASH_STATUSES = ("VOID-RC", "NO_DATA")


def crash(rows, cell, arm):
    return [r for r in rows if r["status"] in CRASH_STATUSES and r["cell"] == cell and r["store"] == "def" and r["arm"] == arm]


class Pool:
    """One cell's pooled rows (reference arm first, tested arm after) and the true selection."""

    def __init__(self, rows, cell, ref_arm, test_arm, exclude=(), with_crash=False, clause_set="v1", extra_defs=()):
        self.cell = cell
        self.ref_rows, self.test_rows = live(rows, cell, ref_arm), live(rows, cell, test_arm)
        if with_crash:                          # crash rows fill their slots (and are the worst rank); only the rank statistic asks for them
            self.ref_rows, self.test_rows = self.ref_rows + crash(rows, cell, ref_arm), self.test_rows + crash(rows, cell, test_arm)
        self.rows = self.ref_rows + self.test_rows
        self.true = list(range(len(self.ref_rows), len(self.rows)))
        # exclude: clause names (every cell) or (cell, clause) pairs (one cell: status 48b's p_rest drops only c2's and c8's goodput)
        self.defs = [d for d in clause_defs(cell, clause_set) if d[0] not in exclude and (cell, d[0]) not in exclude] + list(extra_defs)   # extra_defs: (name, row key, sign), status 53's duplicates
        # COLLAPSE (status 47) is harness 43's definition (place43_parse.py: "COLLAPSE is the DNF row only", amendment 2): a DNF row is the WORST
        # rank on every clause of its cell in the rank statistic. A completed row far below the cell's goodput is NOT forced: it ranks by
        # its own values and is listed as a slow row (goodput < SLOW_FRAC x the median of the cell's POOLED rows, BASE and CAND together,
        # DNF excluded: label-free, never BASE-only).
        mb = med([r["mbps"] for r in self.rows if not r.get("dnf") and r.get("mbps") is not None])
        self.bad_why = ["DNF" if r.get("dnf") else (f"CRASH({r['status']})" if r["status"] in CRASH_STATUSES else None) for r in self.rows]
        self.bad = [w is not None for w in self.bad_why]
        self.slow = [bool(mb and not r.get("dnf") and r.get("mbps") is not None and r["mbps"] < SLOW_FRAC * mb) for r in self.rows]
        self.vals = {n: [value(r, cell, k) for r in self.rows] for n, k, _ in self.defs}
        self.seeds = sorted({r["seed"] for r in self.rows})
        self.groups = {s: [i for i, r in enumerate(self.rows) if r["seed"] == s] for s in self.seeds}
        self.k = {s: sum(1 for i in self.true if self.rows[i]["seed"] == s) for s in self.seeds}

    def x_all(self, sel):
        ss = set(sel)
        ref = [i for i in range(len(self.rows)) if i not in ss]
        return {n: x_of(self.vals[n], sel, ref, sg) for n, _, sg in self.defs}

    def draw(self, rng):
        sel = []
        for s in self.seeds:
            sel += rng.sample(self.groups[s], self.k[s])
        return sel


def relabel(pools, n_perm=N_PERM, seed=RNG_SEED):
    """-> (x_true {(cell, clause): x}, xs {(cell, clause): [x per relabelling]})"""
    rng = random.Random(seed)
    xs = {(p.cell, n): [] for p in pools for n, _, _ in p.defs}
    for _ in range(n_perm):
        for p in pools:
            for n, x in p.x_all(p.draw(rng)).items():
                xs[(p.cell, n)].append(x)
    xt = {(p.cell, n): x for p in pools for n, x in p.x_all(p.true).items()}
    return xt, xs


def statistic(rows, ref_arm, test_arm, n_perm=N_PERM, seed=RNG_SEED, cells=None):
    pools = [Pool(rows, cell, ref_arm, test_arm) for cell, _ in (cells or CELLS)]
    xt, xs = relabel(pools, n_perm, seed)
    sd = {}
    for k, v in xs.items():
        v2 = [x for x in v if x is not None]
        sd[k] = statistics.stdev(v2) if len(v2) > 1 else None
    keys = [k for k in xs if sd[k]]
    z_true = {k: (xt[k] / sd[k]) if xt[k] is not None else None for k in keys}
    T_true = max(z for z in z_true.values() if z is not None)
    Ts, arg = [], {}
    for i in range(n_perm):
        best, bk = None, None
        for k in keys:
            x = xs[k][i]
            if x is None:
                continue
            z = x / sd[k]
            if best is None or z > best:
                best, bk = z, k
        Ts.append(best)
        arg[bk] = arg.get(bk, 0) + 1
    p = sum(1 for t in Ts if t is not None and t >= T_true) / n_perm
    arg_true = max((k for k in keys if z_true[k] is not None), key=lambda k: z_true[k])
    return {"pools": pools, "x_true": xt, "sd": sd, "z_true": z_true, "T_true": T_true, "arg_true": arg_true, "p": p,
            "argmax_share": {k: v / n_perm for k, v in sorted(arg.items(), key=lambda kv: -kv[1])}, "n_perm": n_perm}


def _midranks(vals):
    """Midranks (1-based, ties averaged) of a list; None -> the neutral mean rank."""
    idx = sorted((i for i, v in enumerate(vals) if v is not None), key=lambda i: vals[i])
    out = [None] * len(vals)
    j = 0
    while j < len(idx):
        k = j
        while k + 1 < len(idx) and vals[idx[k + 1]] == vals[idx[j]]:
            k += 1
        for t in range(j, k + 1):
            out[idx[t]] = (j + k) / 2 + 1
        j = k + 1
    neutral = (len(vals) + 1) / 2
    return [neutral if v is None else v for v in out]


def rank_scores(pool):
    """Per clause, per pooled row: the WITHIN-SEED worse-side midrank (higher = worse: a higher CPU / lag / rtp floor, a lower goodput).
    A DNF or collapsed row (pool.bad) is worse than every other row on EVERY clause (value +inf; several such rows tie at the top);
    only an absent instrument value on an otherwise completed row is neutral (the stratum's mean rank), and those fills are counted
    (pool.neutral[clause])."""
    sc = {}
    pool.neutral = {}
    inf = float("inf")
    for n, _, sg in pool.defs:
        v = [None] * len(pool.rows)
        pool.neutral[n] = sum(1 for i, b in enumerate(pool.bad) if not b and pool.vals[n][i] is None)
        for s_, idxs in pool.groups.items():
            ranks = _midranks([inf if pool.bad[i] else (None if pool.vals[n][i] is None else sg * pool.vals[n][i]) for i in idxs])
            for i, r in zip(idxs, ranks):
                v[i] = r
        sc[n] = v
    return sc


EXACT_MAX = 2000000             # the most within-seed labellings of one pool the exact null enumerates (12 + 12 at 6 + 6 per seed is 853 776)


class EmptyPool(ValueError):
    """A pool with no rows in a seed (or no seed at all): the exact null has no labelling to enumerate; the caller reads NO VERDICT."""


def exact_minp(specs, tol=1e-12):
    """The exact permutation null of the stratified rank-sum min-p: every within-seed labelling of every pool, no draws. Both rank_minp (offbulk_stats) and statistic_rank call it with the SAME
    score vectors as their Monte Carlo paths (midranks, signs, DNF worst rank, neutral fills); only the null changes. specs: [dict(key, groups {seed: [row idx]}, k {seed: cand rows of the seed},
    true [cand idx], clauses [(name, "one"|"two")], scores {name: [score per row]})]. A clause's p over a pool's labellings is the share with S >= S_true (one-sided: the cand WORSE) or
    min(1, 2 min(share >=, share <=)) (two-sided); a labelling's pool statistic is the min over its clauses; F_pool(t) is the share of its labellings with min-p <= t; the pools are relabelled
    independently, so the family p = 1 - prod(1 - F_pool(T_true)). Pure python (the VM's python may lack numpy): per-seed sum lists, no outer-product array.
    -> dict(p, T_true, p_true {(key, clause): p}, argmin, n_perm (the labellings, summed over pools), n_clauses, S_true, S_null_mean)"""
    import bisect
    import itertools
    from math import comb
    p_true, S_true, null_mean, pools_out, n_total = {}, {}, {}, [], 0
    for sp in specs:
        seeds = sorted(sp["groups"])
        if sp["clauses"] and (not seeds or any(not sp["groups"][s] for s in seeds)):
            raise EmptyPool(f"empty pool {sp['key']!r}: no rows in seed(s) {[s for s in seeds if not sp['groups'][s]] or 'any'}")
        n_lab = 1
        for s in seeds:
            n_lab *= comb(len(sp["groups"][s]), sp["k"][s])
        if n_lab > EXACT_MAX:
            raise ValueError(f"exact null infeasible for pool {sp['key']!r}: {n_lab} labellings exceed {EXACT_MAX}")
        cl = sp["clauses"]
        if not cl:
            continue
        n_total += n_lab
        nc = len(cl)
        sc2 = {n: [int(round(2 * x)) for x in sp["scores"][n]] for n, _ in cl}      # midranks and neutral fills are half-integers: doubled, the sums are exact integers
        per_seed = []                                  # per seed: the vector of the nc clause sums (doubled) of every combination
        for s in seeds:
            idx = sp["groups"][s]
            per_seed.append([tuple(sum(sc2[n][idx[i]] for i in c) for n, _ in cl) for c in itertools.combinations(range(len(idx)), sp["k"][s])])
        pk = []                                        # the marginal null of each clause: the convolution of the seeds' sum counts
        for j, (n, sd) in enumerate(cl):
            dist = {0: 1}
            for vecs in per_seed:
                cnt = {}
                for v in vecs:
                    cnt[v[j]] = cnt.get(v[j], 0) + 1
                nd = {}
                for a, ca in dist.items():
                    for b, cb in cnt.items():
                        nd[a + b] = nd.get(a + b, 0) + ca * cb
                dist = nd
            vals = sorted(dist)
            cum, run = {}, 0
            for v in vals:
                run += dist[v]
                cum[v] = run
            ge = {v: (n_lab - cum[v] + dist[v]) / n_lab for v in vals}
            pk.append(ge if sd == "one" else {v: min(1.0, 2 * min(ge[v], cum[v] / n_lab)) for v in vals})
            st_ = sum(sc2[n][i] for i in sp["true"])
            p_true[(sp["key"], n)] = pk[j][st_]
            S_true[(sp["key"], n)] = st_ / 2
            null_mean[(sp["key"], n)] = sum(v * c for v, c in dist.items()) / n_lab / 2
        order = sorted(range(len(per_seed)), key=lambda i: -len(per_seed[i]))      # the joint null: the min over clauses of each labelling's p (the largest seed outermost)
        first = per_seed[order[0]]
        rest = [tuple([0] * nc)]
        for i in order[1:]:
            rest = [tuple(a + b for a, b in zip(r, v)) for r in rest for v in per_seed[i]]
        counts = {}
        rng_nc = range(nc)
        for v1 in first:
            for vr in rest:
                m = 2.0
                for j in rng_nc:
                    p = pk[j][v1[j] + vr[j]]
                    if p < m:
                        m = p
                counts[m] = counts.get(m, 0) + 1
        ms = sorted(counts)
        cum, run = [], 0
        for m in ms:
            run += counts[m]
            cum.append(run)
        pools_out.append((ms, cum, n_lab))
    if not p_true:
        return {"p": 1.0, "T_true": 1.0, "p_true": {}, "argmin": None, "n_perm": 0, "n_clauses": 0, "S_true": {}, "S_null_mean": {}}
    T_true = min(p_true.values())
    q = 1.0
    for ms, cum, n_lab in pools_out:
        i = bisect.bisect_right(ms, T_true + tol)
        q *= 1.0 - (cum[i - 1] / n_lab if i else 0.0)
    return {"p": 1.0 - q, "T_true": T_true, "p_true": p_true, "argmin": min(p_true, key=lambda k: p_true[k]), "n_perm": n_total, "n_clauses": len(p_true), "S_true": S_true, "S_null_mean": null_mean}


def statistic_rank(rows, ref_arm, test_arm, n_perm=N_PERM, seed=RNG_SEED, cells=None, exclude=(), design=None, clause_set="v1", extra_defs=(), method="mc"):
    """The stratified rank-sum min-p guard (status 47 candidate). Per clause: the worse-side rank sum of the tested rows, ranks taken
    within seed. The clause statistics share the SAME joint relabellings as `statistic` (same RNG stream, same draws); each clause's
    permutation p is the share of labellings (the draws plus the true one) with a rank sum >= the labelling's own (ties extreme); the
    labelling's score is the MIN of its clause p-values over every clause of every cell; the gate p is the share of labellings whose
    min-p <= the true min-p. method="exact" replaces the draws by every within-seed labelling (exact_minp: the same scores, the exact null; n_perm and seed are ignored and the result's n_perm
    is the labelling count). -> dict(p, T_true (the true min-p), p_true {(cell, clause): p}, S_true, argmin, n_perm)"""
    import bisect
    if method not in ("mc", "exact"):
        raise ValueError(f"unknown null method {method!r} (mc | exact)")
    pools = [Pool(rows, cell, ref_arm, test_arm, exclude, with_crash=True, clause_set=clause_set, extra_defs=extra_defs) for cell, _ in (cells or CELLS)]
    sc = {p.cell: rank_scores(p) for p in pools}
    keys = [(p.cell, n) for p in pools for n, _, _ in p.defs]
    if method == "exact":
        ex = exact_minp([{"key": p.cell, "groups": p.groups, "k": p.k, "true": p.true, "clauses": [(n, "one") for n, _, _ in p.defs], "scores": sc[p.cell]} for p in pools])
        p_fam, T_true, p_true, S_true, arg, S_null_mean, n_perm = ex["p"], ex["T_true"], ex["p_true"], ex["S_true"], ex["argmin"], ex["S_null_mean"], ex["n_perm"]
    else:
        S = {k: [] for k in keys}
        rng = random.Random(seed)
        for _ in range(n_perm):
            for p in pools:
                sel = p.draw(rng)
                for n, _, _ in p.defs:
                    v = sc[p.cell][n]
                    S[(p.cell, n)].append(sum(v[i] for i in sel))
        S_true = {}
        for p in pools:
            for n, _, _ in p.defs:
                v = sc[p.cell][n]
                S_true[(p.cell, n)] = sum(v[i] for i in p.true)
        N1 = n_perm + 1
        pk = {}                                            # per clause: value -> p (share of the N+1 labellings with S >= value)
        for k in keys:
            allv = sorted(S[k] + [S_true[k]])
            pk[k] = {v: (N1 - bisect.bisect_left(allv, v)) / N1 for v in set(allv)}
        p_true = {k: pk[k][S_true[k]] for k in keys}
        T_true = min(p_true.values())
        hits = 1                                           # the true labelling itself
        for i in range(n_perm):
            if min(pk[k][S[k][i]] for k in keys) <= T_true + 1e-12:
                hits += 1
        arg = min(keys, key=lambda k: p_true[k])
        p_fam, S_null_mean = hits / N1, {k: sum(S[k]) / n_perm for k in keys}
    incomplete = []
    for cell, (nb, nc) in (design or {}).items():
        pl = next((p for p in pools if p.cell == cell), None)
        for arm, want, got in ((ref_arm, nb, len(pl.ref_rows) if pl else 0), (test_arm, nc, len(pl.test_rows) if pl else 0)):
            if got < want:
                incomplete.append((cell, arm, want, got))
    return {"pools": pools, "p": p_fam, "T_true": T_true, "p_true": p_true, "S_true": S_true, "argmin": arg, "n_perm": n_perm,
            "S_null_mean": S_null_mean,
            "neutral": {(p.cell, n): p.neutral[n] for p in pools for n in p.neutral},
            "bad": {p.cell: sum(p.bad) for p in pools},
            "bad_rows": [(p.cell, r["arm"], r["seed"], r["rep"], p.bad_why[i]) for p in pools for i, r in enumerate(p.rows) if p.bad[i]],
            "slow_rows": [(p.cell, r["arm"], r["seed"], r["rep"], r["mbps"]) for p in pools for i, r in enumerate(p.rows) if p.slow[i]],
            "incomplete": incomplete}


def resolution(rows, arm="BASE", cells=None, clause_set="v1"):
    """BASE alone: per cell and clause the q95 of |x_c| over the half-per-seed splits, beside the §21 tolerance."""
    from place38_parse import S3_REL
    out = []
    for cell, _ in (cells or CELLS):
        base = live(rows, cell, arm)
        defs = clause_defs(cell, clause_set)
        vals = {n: [value(r, cell, k) for r in base] for n, k, _ in defs}
        seeds = sorted({r["seed"] for r in base})
        groups = {s: [i for i, r in enumerate(base) if r["seed"] == s] for s in seeds}
        splits = [sum(c, ()) for c in itertools.product(*[list(itertools.combinations(groups[s], len(groups[s]) // 2)) for s in seeds])]
        rel = S3_REL[cell]
        for n, k, sg in defs:
            xv = []
            for sel in splits:
                ref = [i for i in range(len(base)) if i not in set(sel)]
                x = x_of(vals[n], sel, ref, sg)
                if x is not None:
                    xv.append(abs(x))
            allv = [v for v in vals[n] if v is not None]
            tol = rel["gp"] if n == "goodput" else rel["cpu"] if n.startswith("cpu") else spread_rel(allv)
            out.append({"cell": cell, "clause": n, "q95": q95(xv), "tol": tol, "splits": len(xv), "n_base": len(base)})
    return out


def tail_lines(rows, out, cells=None, arms=("BASE", "MAIN", "WIRE")):
    """Reported only: per cell and arm the lowest LIVE row's goodput against the cell median (the median of all live rows at the
    cell, every arm pooled), and how many of the arm's rows lie below 0.5 x that median."""
    for cell, _ in (cells or CELLS):
        pool = [r for a in arms for r in live(rows, cell, a) if r.get("mbps") is not None and not r.get("dnf")]
        m = med([r["mbps"] for r in pool])
        if not m:
            continue
        for arm in arms:
            rs = [r for r in pool if r["arm"] == arm]
            if not rs:
                continue
            lo = min(rs, key=lambda r: r["mbps"])
            n_lo = sum(1 for r in rs if r["mbps"] < 0.5 * m)
            out(f"  TAIL {cell} {arm:<4} lowest {lo['mbps']:.1f} Mbit/s (s{lo['seed']} r{lo['rep']}) = {lo['mbps'] / m:.3f} x cell median {m:.1f}; "
                f"rows below 0.5 x median: {n_lo} of {len(rs)}")


def report(rows, out=print, dry=False, cells=None, test_arm="MAIN", with_wire=True, title="§41b GUARD", gate_name="GATE-41b",
           subject="the gate-off binary", method="relabel-max", exclude=(), design=None, no_verdict_reason=None, clause_set="v1"):
    """The registered guard. Defaults reproduce status 41b (BASE against MAIN, WIRE reported, c1s and c1d); the merge-candidate guard
    (status 47) passes cells=CELLS_GUARD, test_arm="CAND", with_wire=False."""
    cells = cells or CELLS
    ta = test_arm
    arms_all = ("BASE", ta, "WIRE") if with_wire else ("BASE", ta)
    ncell = {2: "both", 3: "all three", 4: "all four"}.get(len(cells), str(len(cells)))
    out(f"{title} ({'DRY RUN on a ledger with fewer BASE rows' if dry else 'real scoring'}): N_PERM={N_PERM} RNG seed {RNG_SEED}, one-sided, "
        f"max over every clause of {ncell} cells, PASS iff p > {P_PASS}")
    cnt = {(c, a): len(live(rows, c, a)) for c, _ in cells for a in arms_all}
    out("LIVE ROWS " + "  ".join(f"{c} {a}={cnt[(c, a)]}" for c, _ in cells for a in arms_all))
    out("")
    out(f"RESOLUTION (computed from BASE rows alone, before {ta} is read): per clause the q95 of |x_c| over the half-per-seed splits of BASE, beside the §21 tolerance")
    for r in resolution(rows, cells=cells, clause_set=clause_set):
        q = r["q95"]
        out(f"  {r['cell']} {r['clause']:<14} q95|x|={('%.4f' % q) if q is not None else '-'} (splits={r['splits']}, nBASE={r['n_base']})  §21 tol={r['tol']:.4f}  "
            + ("" if q is None else ("q95 > tol: the guard cannot see this clause below q95" if q > r["tol"] else "q95 <= tol")))
    out("")
    if method == "rank-minp":
        res = statistic_rank(rows, "BASE", ta, cells=cells, exclude=exclude, design=design, clause_set=clause_set)
        pools = res["pools"]
        out(f"{ta} against BASE (stratified rank sums, min-p over the same joint relabellings)")
        for p in pools:
            out(f"  {p.cell}: pool {len(p.ref_rows)} BASE + {len(p.test_rows)} {ta}; relabelled {ta} rows per seed " + " ".join(f"s{s}:{p.k[s]}" for s in p.seeds))
        out(f"  clause: worse-signed relative median difference x, rank sum S (true / null mean), clause permutation p  (positive x = {ta} worse)")
        xt = {(p.cell, n): x for p in pools for n, x in p.x_all(p.true).items()}
        for k in res["p_true"]:
            out(f"    {k[0]} {k[1]:<14} x={(xt[k] if xt[k] is not None else float('nan')) * 100:+7.2f} %  S={res['S_true'][k]:6.1f} / {res['S_null_mean'][k]:6.2f}  p={res['p_true'][k]:.4f}")
        out(f"  neutral fills (an absent instrument value on a completed row gets the stratum's mean rank): "
            + (", ".join(f"{k[0]} {k[1]} {v}" for k, v in res["neutral"].items() if v) or "none") + f"  (total {sum(res['neutral'].values())})")
        out("  worst-ranked rows (DNF = harness 43's COLLAPSE; the worst rank on every clause of the cell): "
            + (", ".join(f"{c} {a} s{sd} r{rp} {w}" for c, a, sd, rp, w in res["bad_rows"]) or "none"))
        out(f"  slow rows (reported only, ranked by their own values): goodput < {SLOW_FRAC} x the POOLED (BASE + {ta}) median of the cell: "
            + (", ".join(f"{c} {a} s{sd} r{rp} {mb:.1f}" for c, a, sd, rp, mb in res["slow_rows"]) or "none"))
        if res["incomplete"]:
            out("  INCOMPLETE DESIGN (fewer live rows than the design): " + ", ".join(f"{c} {a} {got}/{want}" for c, a, want, got in res["incomplete"]))
        out(f"  min-p (true) = {res['T_true']:.5f} at {res['argmin'][0]} {res['argmin'][1]}")
        out(f"  p = {res['p']:.4f}  (share of the {res['n_perm']} relabellings plus the true labelling whose min-p <= the true min-p)")
        gate = "PASS" if res["p"] > P_PASS else "FAIL"
        if res["incomplete"] or no_verdict_reason:
            # A design with missing rows (a slot voided by a witness and not replaced, a cell that did not run) or beyond the replacement cap has NO
            # verdict: never PASS, whatever p reads; re-run. (DNF and crash rows fill their slots and are the worst rank: they are not "missing".)
            gate = "NO VERDICT"
            why = no_verdict_reason or "the design is incomplete"
            out(f"{gate_name}[rank-minp] NO VERDICT, re-run ({why}; p={res['p']:.4f} is not a verdict)")
        else:
            out(f"{gate_name}[rank-minp] {gate} (p={res['p']:.4f}; {subject} {'may' if gate == 'PASS' else 'may not'} reach main)")
    else:
        res = statistic(rows, "BASE", ta, cells=cells)
        pools = res["pools"]
        out(f"{ta} against BASE (pooled relabelling)")
        for p in pools:
            out(f"  {p.cell}: pool {len(p.ref_rows)} BASE + {len(p.test_rows)} {ta}; relabelled {ta} rows per seed " + " ".join(f"s{s}:{p.k[s]}" for s in p.seeds))
        out(f"  clause x_c(true), sd_c, z_c(true)  (x worse-signed: positive = {ta} worse)")
        for k in res["z_true"]:
            out(f"    {k[0]} {k[1]:<14} x={res['x_true'][k] * 100:+7.2f} %  sd={res['sd'][k] * 100:6.2f} %  z={res['z_true'][k]:+6.2f}")
        out(f"  T(true) = {res['T_true']:+.3f} at {res['arg_true'][0]} {res['arg_true'][1]}")
        out("  share of relabellings whose max is attained at each clause (top 8): "
            + ", ".join(f"{k[0]} {k[1]} {v:.3f}" for k, v in list(res["argmax_share"].items())[:8]))
        out(f"  p = {res['p']:.4f}  (share of {res['n_perm']} relabellings with T >= T(true))")
        gate = "PASS" if res["p"] > P_PASS else "FAIL"
        out(f"{gate_name} {gate} (p={res['p']:.4f}; {subject} {'may' if gate == 'PASS' else 'may not'} reach main)")
    out("")
    out(f"§21 READINGS of {ta} against all BASE rows (reported beside the gate)")
    import place38_parse as pp
    for cell, store in cells:
        xs_, rs_ = live(rows, cell, ta), live(rows, cell, "BASE")
        if xs_ and rs_:
            pp.clause_readings(xs_, rs_, cell, out, f"41b-{cell}@{store}", ta, "BASE")
    wres = None
    if with_wire and any(cnt[(c, "WIRE")] for c, _ in cells):
        out("")
        out("WIRE (RWM_PLACE_WIRE=1), reported only: its own pooled relabelling against BASE")
        wres = statistic(rows, "BASE", "WIRE", cells=cells)
        for k in wres["z_true"]:
            out(f"    {k[0]} {k[1]:<14} x={wres['x_true'][k] * 100:+7.2f} %  sd={wres['sd'][k] * 100:6.2f} %  z={wres['z_true'][k]:+6.2f}")
        out(f"  T(true) = {wres['T_true']:+.3f} at {wres['arg_true'][0]} {wres['arg_true'][1]};  p = {wres['p']:.4f}  (reported, not a gate)")
        for cell, store in cells:
            xs_, rs_ = live(rows, cell, "WIRE"), live(rows, cell, "BASE")
            if xs_ and rs_:
                pp.clause_readings(xs_, rs_, cell, out, f"41b-WIRE-{cell}@{store}", "WIRE", "BASE")
    out("")
    out("TAIL (reported only): lowest goodput per arm and cell against the cell median (all live rows pooled), and the count below 0.5 x median")
    tail_lines(rows, out, cells, arms_all)
    out("")
    out("RUN ORDER (ledger order; every row, any status): idx cell arm seed rep status mbps cpuC/GB cpuS/GB lagC lagS")
    for i, r in enumerate(rows):
        if r["cell"] in dict(cells):
            b = (r.get("bytes") or sp.CELL_SPEC[r["cell"]][3]) / 1e9
            f = lambda k, s=1.0: ("%.1f" % (r[k] / s)) if r.get(k) is not None else "-"  # noqa: E731
            out(f"  {i:>3} {r['cell']} {r['arm']:<4} s{r['seed']} r{r['rep']} {r['status']} {f('mbps')} {f('cpu_cli', b)} {f('cpu_srv', b)} {f('cli_lag_E')} {f('srv_lag_E')}")
    return {"gate": gate, "p": res["p"], "T_true": res["T_true"], "wire_p": wres["p"] if wres else None,
            "argmax_share": res.get("argmax_share"), "z_true": res.get("z_true")}


# The registered design of the merge-candidate guard (status 47): CAND 12 / BASE 12 at every cell, one interleaved session, 6 + 6 per seed.
GUARD_DESIGN = {cell: (12, 12) for cell, _ in CELLS_GUARD}


def report_guard(rows, out, design, no_verdict_reason=None, clause_set="v1"):
    """The merge-candidate guard: rank-minp over the four guard cells, CAND against BASE, WITH A MANDATORY DESIGN. A missing, empty or partial
    design is an error (never a silent PASS); a design with missing live rows reads `NO VERDICT, re-run`. clause_set "v2" (status 41d) prints under
    its own title and gate name, GATE-41d."""
    if not design or set(design) != {c for c, _ in CELLS_GUARD}:
        raise ValueError(f"the guard's design= is mandatory and must name every guard cell {[c for c, _ in CELLS_GUARD]}, got {design!r}")
    if clause_set_of(clause_set).get("trade") or clause_set_of(clause_set).get("reported"):
        raise ValueError("clause set v3 (trade and reported clauses) is read through score_v3, not the 41d report")
    v2 = clause_set != "v1"
    return report(rows, out, cells=CELLS_GUARD, test_arm="CAND", with_wire=False, method="rank-minp", design=design,
                  title="§41d GUARD v2 ON THE MERGE CANDIDATE" if v2 else "§41c GUARD ON THE MERGE CANDIDATE", gate_name="GATE-41d" if v2 else "GATE-41c",
                  subject="the candidate build", no_verdict_reason=no_verdict_reason, clause_set=clause_set)


def long_row_problems(rows, clause_set="v1", cells=None):
    """Rows that would make the in-order delay clause a neutral rank fill: a LIVE, completed row at a cell that scores it, whose mean is absent
    or whose last [DIAG] tick is earlier than MIN_TICK_S. [] under v1. The row parser already voids such a row (VOID-SHORT, re-run); this is the
    scorer's own check, so a ledger from any other source cannot read PASS on a fill."""
    cs = clause_set_of(clause_set)
    out = []
    for cell in (cells or [c for c, _ in CELLS_GUARD]):
        if cell not in cs["inorder"]:
            continue
        for r in rows:
            if r["cell"] == cell and r["status"] == "LIVE" and not r.get("dnf") and (r.get("inorder_mean") is None or (r.get("tick_span_s") or 0.0) < MIN_TICK_S):
                out.append(f"{cell} {r['arm']} s{r['seed']} r{r['rep']} (last tick {r.get('tick_span_s')}, in-order mean {r.get('inorder_mean')})")
    return out


def unread_rows(rows, clause_set, cells=None):
    """LIVE completed rows with no value on a scored clause (a neutral rank fill otherwise): the in-order delay rule of long_row_problems, plus every other
    clause the set scores whose value is None (v3's wire overhead: a row without its [TRUTH] egress or src). [] when every live row reads every clause."""
    out = list(long_row_problems(rows, clause_set, cells))
    for cell in (cells or [c for c, _ in CELLS_GUARD]):
        for n, k, _ in clause_defs(cell, clause_set):
            if n == "inorder_delay_mean":
                continue
            for r in rows:
                if r["cell"] == cell and r["status"] == "LIVE" and not r.get("dnf") and value(r, cell, k) is None:
                    out.append(f"{cell} {r['arm']} s{r['seed']} r{r['rep']} ({n} unread)")
    return out


def score_v3(rows, ref_arm, test_arm, design, out=print, n_perm=N_PERM, seed=RNG_SEED, clause_set="v3", method="exact"):
    """Stage G under clause set v3 (status 41e): rank-minp over the scored clauses (one-sided, test worse), the trade rule on the CPU clauses, the reported
    clauses beside, and v2's rank-minp of the same rows for continuity (decides nothing). -> dict(label PASS | TRADE | FAIL | NO VERDICT, p, argmin, n_clauses,
    p_minus_trade, argmin_minus_trade, trade_ratios {(cell, clause): test/ref median}, outside_band [..], reported {(cell, clause): {ratio, p}}, p_v2, unread).
    method "exact" (v3's registered null; n_perm and seed then do not enter) enumerates every within-seed labelling for the family, the family minus the trade clauses and the reported clauses; "mc"
    draws n_perm of them (the synthetic tests). The v2 continuity line stays Monte Carlo (the registered v2 reading)."""
    if not design or set(design) != {c for c, _ in CELLS_GUARD}:
        raise ValueError(f"score_v3's design is mandatory and must name every guard cell {[c for c, _ in CELLS_GUARD]}, got {design!r}")
    cs = clause_set_of(clause_set)
    cells = CELLS_GUARD
    res = statistic_rank(rows, ref_arm, test_arm, n_perm=n_perm, seed=seed, cells=cells, design=design, clause_set=clause_set, method=method)
    med_of = lambda arm, cell, k: med([value(r, cell, k) for r in live(rows, cell, arm)])  # noqa: E731
    keyof = {(c, n): k for c, _ in cells for n, k, _ in clause_defs(c, clause_set) + reported_defs(c, clause_set)}

    def ratio(cell, name):
        b, c = med_of(ref_arm, cell, keyof[(cell, name)]), med_of(test_arm, cell, keyof[(cell, name)])
        return None if not b or c is None else c / b
    o = {"p": res["p"], "argmin": res["argmin"], "p_true": dict(res["p_true"]), "bad_rows": res["bad_rows"], "n_clauses": len(res["p_true"]), "p_minus_trade": None, "argmin_minus_trade": None, "outside_band": [], "trade_ratios": {}}
    band = cs.get("trade_band")
    for cell, names in trade_defs(clause_set).items():
        for n in names:
            o["trade_ratios"][(cell, n)] = ratio(cell, n)
    o["unread"] = unread_rows(rows, clause_set)
    o["trade_reading"] = {k: trade_reading(x, k[1], band, cs.get("trade_res")) for k, x in o["trade_ratios"].items()}
    null = f"the EXACT null over all {res['n_perm']} within-seed labellings" if method == "exact" else f"N_PERM={n_perm} RNG seed {seed}"
    o["method"] = method
    fp = (lambda x: f"{x:.4f}") if method == "mc" else (lambda x: f"{x:.4f}" if x >= 1e-3 else f"{x:.2e}")      # the exact null resolves p far below 1e-4
    out(f"CLAUSE SET v3 (status 41e) ON STAGE G: {test_arm} against {ref_arm}, rank-minp, one-sided, {null}, {o['n_clauses']} scored clauses, PASS iff p > {P_PASS}; "
        f"trade clauses {', '.join(cs.get('trade') or ())} with band {test_arm}/{ref_arm} median <= {band}")
    out("LIVE ROWS " + "  ".join(f"{c} {a}={len(live(rows, c, a))}" for c, _ in cells for a in (ref_arm, test_arm)))
    for k, p in res["p_true"].items():
        r_ = ratio(*k)
        out(f"  CLAUSE {k[0]} {k[1]:<18} {test_arm}/{ref_arm} {('%.4f' % r_) if r_ is not None else '-':>7}  p={fp(p)}" + ("  (trade)" if k[1] in (cs.get("trade") or ()) else ""))
    out("  worst-ranked rows (DNF or crash: the worst rank on every clause of the cell): " + (", ".join(f"{c} {a} s{sd} r{rp} {w}" for c, a, sd, rp, w in res["bad_rows"]) or "none"))
    if res["incomplete"]:
        out("  INCOMPLETE DESIGN (fewer live rows than the design): " + ", ".join(f"{c} {a} {got}/{want}" for c, a, want, got in res["incomplete"]))
    if o["trade_ratios"]:
        out("  TRADE-RESOLUTION (identical-seat c8 shifts, aa5 / aa7: " + ", ".join(f"{n} {v}" for n, v in (cs.get("trade_res") or {}).items()) + f"; RESOLVED iff |ratio - {band}| > res, else EDGE, within the measurement's resolution of the band; the label is unchanged): "
            + ", ".join(f"{c} {n} {x:.4f} {o['trade_reading'][(c, n)]}" if x is not None else f"{c} {n} - UNREAD" for (c, n), x in o["trade_ratios"].items()))
    out(f"  min-p (true) = {fp(res['T_true'])} at {res['argmin'][0]} {res['argmin'][1]};  family p = {fp(res['p'])}")
    if res["p"] > P_PASS:
        label = "PASS"
    else:
        rest = statistic_rank(rows, ref_arm, test_arm, n_perm=n_perm, seed=seed, cells=cells, exclude=tuple(cs.get("trade") or ()), design=design, clause_set=clause_set, method=method) if cs.get("trade") else None
        if rest is None:
            label = "FAIL"
        else:
            o["p_minus_trade"], o["argmin_minus_trade"] = rest["p"], rest["argmin"]
            o["outside_band"] = [f"{c} {n}" for (c, n), x in o["trade_ratios"].items() if x is None or x > band]
            out(f"  TRADE RULE: the family minus the trade clauses p = {fp(rest['p'])} (argmin {rest['argmin'][0]} {rest['argmin'][1]}); trade ratios "
                + ", ".join(f"{c} {n} {x:.4f}" if x is not None else f"{c} {n} -" for (c, n), x in o["trade_ratios"].items())
                + ("; outside the band: " + ", ".join(o["outside_band"]) if o["outside_band"] else "; every ratio inside the band"))
            label = "TRADE" if rest["p"] > P_PASS and not o["outside_band"] else "FAIL"
    if res["incomplete"] or o["unread"]:
        if o["unread"]:
            out("  UNREAD (a live row without a scored clause's value would be a neutral rank fill): " + "; ".join(o["unread"]))
        label = "NO VERDICT"
    o["label"] = label
    # reported clauses: each its own unadjusted one-sided p (the same statistic on that clause alone), never in the family
    o["reported"] = {}
    for cell, _ in cells:
        for n, k, sg in reported_defs(cell, clause_set):
            one = {"floor": (), "inorder": (), "reported": {}}
            rr = statistic_rank(rows, ref_arm, test_arm, n_perm=n_perm, seed=seed, cells=[(cell, "def")], clause_set=one, exclude=[x for x, _, _ in clause_defs(cell, one)], extra_defs=[(n, k, sg)], method=method)
            o["reported"][(cell, n)] = {"ratio": ratio(cell, n), "p": rr["p_true"][(cell, n)]}
            r_ = o["reported"][(cell, n)]["ratio"]
            out(f"  REPORTED {cell} {n} {test_arm}/{ref_arm} {('%.4f' % r_) if r_ is not None else '-'} unadjusted p={fp(rr['p_true'][(cell, n)])} (decides nothing)")
    v2 = statistic_rank(rows, ref_arm, test_arm, n_perm=n_perm, seed=seed, cells=cells, clause_set="v2")
    o["p_v2"] = v2["p"]
    out(f"  V2-CONTINUITY the v2 rank-minp of the same rows: p = {v2['p']:.4f} (argmin {v2['argmin'][0]} {v2['argmin'][1]}; decides nothing)")
    out(f"GATE-V3 {label} (p={fp(res['p'])}" + (f"; minus trade p={fp(o['p_minus_trade'])}" if o["p_minus_trade"] is not None else "") + ")"
        + ("  -> the owner: a TRADE never merges without the owner's word" if label == "TRADE" else ""))
    return o


def reported_only_lines(rows, out, clause_set="v1", cells=None, arms=("BASE", "CAND")):
    """Reported only, never scored: what the clause set leaves off the gate. Per cell and arm the median [min-max] of each rtp_floor_p<i> that
    is not a scored clause of the set, and (where the row carries it) the in-order delay p95 (quantised at the 250 ms tick: never scored)."""
    out("REPORTED ONLY (not scored under this clause set): start-up RTT floor per leg (us) and in-order delay p95 (ms), median [min-max] per cell and arm")
    for cell in (cells or [c for c, _ in CELLS_GUARD]):
        scored = {n for n, _, _ in clause_defs(cell, clause_set)}
        for a in arms:
            rs = live(rows, cell, a)
            parts = []
            for i in range(sp.N_LEGS[cell]):
                if f"rtp_floor_p{i}" in scored:
                    continue
                v = [r[f"rtp_floor_p{i}"] for r in rs if r.get(f"rtp_floor_p{i}") is not None]
                if v:
                    parts.append(f"rtp_floor_p{i} {lc.med(v):.0f} [{min(v):.0f}-{max(v):.0f}]")
            v = [r["inorder_p95"] for r in rs if r.get("inorder_p95") is not None]
            if v:
                parts.append(f"inorder_p95 {lc.med(v):.0f} [{min(v):.0f}-{max(v):.0f}]")
            if parts:
                out(f"  {cell} {a:<4} " + "; ".join(parts))


# ── the guard's resolution, recomputed from THIS session's BASE rows (reported only; status 47) ─────────────────────────────────
# Per cell and clause: the smallest shift of that clause (CAND rows worse by delta: goodput x (1 - delta), the rest x (1 + delta)) that the
# rank-minp gate catches (p <= 0.05) in >= RES_POWER of RES_DRAWS datasets resampled from this session's own BASE rows (BASE and "CAND" drawn
# with replacement from the cell's BASE rows, balanced per seed, at the design's sizes), plus the power at +2.4 % CPU and -5 % goodput.
# N_PERM is small (RES_NPERM) so the whole table costs minutes, not hours; it is a resolution estimate, never part of the verdict.
RES_GRID = [0.01, 0.02, 0.024, 0.03, 0.05, 0.08, 0.12, 0.20, 0.50, 1.00]
RES_DRAWS = 30
RES_NPERM = 1000                 # must be >= 1000: with 26 clauses the gate p cannot reach 0.05 at a few hundred relabellings (floor about 26 / (N + 1))
RES_POWER = 0.8
RES_MAX_PROCS = 2                # the cap on resolution workers (a host-side script may raise it)
RES_SEED_DEFAULT = 0             # resolution41c's seed when none is given (printed in its header)
NAMED_SHIFTS = {"cpu_cli/GB": 0.024, "cpu_srv/GB": 0.024, "goodput": 0.05}
_RES = {}


def _res_init(data):
    _RES["data"] = data


def _res_dataset(rng, data, cells, design):
    rows = []
    for cell, _ in cells:
        nb, nc = design[cell]
        for sd in sorted(data[cell]):
            src = data[cell][sd]
            for arm, n in (("BASE", nb // 2), ("CAND", nc // 2)):
                for i in range(n):
                    r = dict(rng.choice(src))
                    r["arm"], r["rep"], r["status"], r["dnf"] = arm, f"{arm}{i}", "LIVE", False
                    rows.append(r)
    return rows


def _res_eval(task):
    cell, clause, delta, draw, cells, design, *cs = task
    clause_set = cs[0] if cs else "v1"                     # v1 tasks stay the six-tuple they always were
    rng = random.Random(1009 * draw + int(delta * 10000) + sum(map(ord, cell + clause)))
    rows = _res_dataset(rng, _RES["data"], cells, design)
    key = {n: k for n, k, _ in clause_defs(cell, clause_set)}[clause]
    for r in rows:
        if r["cell"] == cell and r["arm"] == "CAND" and r.get(key) is not None:
            r[key] = r[key] * (1 - delta) if clause == "goodput" else r[key] * (1 + delta)
    return statistic_rank(rows, "BASE", "CAND", n_perm=RES_NPERM, cells=cells, clause_set=clause_set)["p"] <= P_PASS


def session_resolution(rows, cells=None, design=None, draws=None, grid=None, procs=None, seed=0, clause_set="v1", only_cells=None):
    """-> {(cell, clause): {"d80": smallest grid delta with power >= RES_POWER or None, "power": {delta: power}}} from this ledger's BASE rows,
    or None if a (cell, seed) has fewer than 2 BASE rows. clause_set: the guard's clause-set version (the whole family is relabelled, as in the
    verdict); only_cells: evaluate the clauses of these cells only (the statistic still runs over every cell)."""
    cells = cells or CELLS_GUARD
    scored = [(c, s_) for c, s_ in cells if only_cells is None or c in only_cells]
    design = design or GUARD_DESIGN
    draws, grid = draws or RES_DRAWS, grid or RES_GRID
    if RES_NPERM < 1000:
        raise ValueError(f"RES_NPERM={RES_NPERM} is too small for a 26-clause gate (needs >= 1000)")
    data = {}
    for cell, _ in cells:
        data[cell] = {}
        for sd in sorted({r["seed"] for r in live(rows, cell, "BASE")}):
            data[cell][sd] = [r for r in live(rows, cell, "BASE") if r["seed"] == sd and not r.get("dnf")]
        if len(data[cell]) < 2 or any(len(v) < 2 for v in data[cell].values()):
            return None
    xt = () if clause_set == "v1" else (clause_set,)
    tasks = [(cell, n, d, k + 100000 * seed, tuple(cells), dict(design)) + xt
             for cell, _ in scored for n, _, _ in clause_defs(cell, clause_set) for d in grid for k in range(draws)]
    procs = min(procs or 2, RES_MAX_PROCS, os.cpu_count() or 1)          # at most 2 workers by default: the step must not push the host into the memory reaper
    res = None
    if procs > 1:
        try:
            import multiprocessing as mp
            with mp.Pool(procs, initializer=_res_init, initargs=(data,)) as pool:
                res = pool.map(_res_eval, tasks, chunksize=8)
        except Exception:                                # no usable process pool here: serial
            res = None
    if res is None:
        _res_init(data)
        res = [_res_eval(t) for t in tasks]
    caught = {}
    for t, hit in zip(tasks, res):
        caught.setdefault((t[0], t[1], t[2]), []).append(hit)
    out = {}
    for cell, _ in scored:
        for n, _, _ in clause_defs(cell, clause_set):
            pw = {d: sum(caught[(cell, n, d)]) / len(caught[(cell, n, d)]) for d in grid}
            ok = [d for d in grid if pw[d] >= RES_POWER]
            out[(cell, n)] = {"d80": min(ok) if ok else None, "power": pw}
    return out


def resolution_report(rows, out, cells=None, design=None, **kw):
    """Prints the session resolution table (reported only). Deterministic: the same ledger (and seed) gives the same table."""
    cells = cells or CELLS_GUARD
    design = design or GUARD_DESIGN
    des = {c: design[c] for c, _ in cells}
    out(f"RESOLUTION FROM THIS SESSION'S BASE ROWS (reported only; a lower bound on the 10 000-permutation verdict's power (N_PERM {RES_NPERM}); not part of the verdict): BASE rows resampled with replacement to the design "
        f"{des}, balanced per seed; {kw.get('draws') or RES_DRAWS} draws per point, N_PERM {RES_NPERM}, grid "
        f"{[f'{100 * d:g} %' for d in (kw.get('grid') or RES_GRID)]}")
    sr = session_resolution(rows, cells, design, **kw)
    if sr is None:
        out("  not computed: a (cell, seed) has fewer than 2 live BASE rows")
        return None
    out(f"  per clause: smallest shift caught in >= {int(100 * RES_POWER)} % of draws (d80), and the power at the named shifts (client / server CPU +2.4 %, goodput -5 %)")
    for (cell, n), v in sr.items():
        nm = f"  power at {100 * NAMED_SHIFTS[n]:g} % = {v['power'].get(NAMED_SHIFTS[n], float('nan')):.2f}" if n in NAMED_SHIFTS else ""
        out(f"  {cell:<8} {n:<14} d80 = {('%g %%' % (100 * v['d80'])) if v['d80'] is not None else '> %g %%' % (100 * max(kw.get('grid') or RES_GRID))}{nm}")
    return sr


def main(argv):
    if len(argv) < 2 or argv[0] not in ("score", "dry"):
        print(__doc__)
        return 2
    import place38_parse as pp
    args, method, cells, ta = list(argv[1:]), "relabel-max", None, "MAIN"
    if "--method" in args:
        i = args.index("--method")
        method = args[i + 1]
        del args[i:i + 2]
    if "--guard" in args:           # the merge-candidate guard: four cells, CAND against BASE, no WIRE
        args.remove("--guard")
        cells, ta = CELLS_GUARD, "CAND"
    rows, _ = pp.rows_of(args)
    report(rows, dry=argv[0] == "dry", cells=cells, test_arm=ta, with_wire=(ta == "MAIN"), method=method)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
