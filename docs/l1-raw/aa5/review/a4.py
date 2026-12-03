# Fable's review of aa5-result 251b7081 (2026-12-03): copied unchanged below this line. Needs numpy. Arguments: see sys.argv below (HERE = this directory, T = tools/l1, LD5 / LD7 = docs/l1-raw/aa5/a/ld.log and docs/l1-raw/aa7/a/ld.log).
"""a4: seat omnibus tests and variance components; schedule simulations (drift / AR / group / seat effect) on the real run orders; confirmation variants; T-window arithmetic."""
import sys, math, itertools
HERE, LD5, LD7 = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, HERE)
import numpy as np
import common as cm
R5 = cm.load(LD5); R7 = cm.load(LD7)
rng = np.random.default_rng(20261203)
METS = cm.CL5 + ["ldm2"]

# ---------- 1. seat omnibus: stratified (seed) Kruskal-Wallis H per metric, permutation of seat labels within seed; min-p over metrics
def kw_stat(vals, seeds, labs, k):
    H = 0.0
    for s in set(seeds):
        ii = [i for i in range(len(vals)) if seeds[i] == s]
        rk = cm.midranks([vals[i] for i in ii])
        n = len(ii)
        for a in range(k):
            m = [rk[j] for j, i in enumerate(ii) if labs[i] == a]
            H += len(m) * (np.mean(m) - (n + 1) / 2) ** 2
    return H
def omnibus(rows, mets, nperm=20000):
    arms = sorted({r["arm"] for r in rows}); k = len(arms)
    labs = np.array([arms.index(r["arm"]) for r in rows]); seeds = [r["seed"] for r in rows]
    sidx = {s: np.array([i for i in range(len(rows)) if seeds[i] == s]) for s in set(seeds)}
    # ranks per metric within seed
    RK = {}
    for m in mets:
        rk = np.zeros(len(rows))
        for s, ii in sidx.items():
            rk[ii] = cm.midranks([cm.val(rows[i], m) for i in ii]) - (len(ii) + 1) / 2
        RK[m] = rk
    def H(l):
        out = []
        for m in mets:
            h = 0.0
            for s, ii in sidx.items():
                for a in range(k):
                    sel = ii[l[ii] == a]
                    h += len(sel) * RK[m][sel].mean() ** 2
            out.append(h)
        return np.array(out)
    obs = H(labs)
    sims = np.empty((nperm, len(mets)))
    for t in range(nperm):
        l = labs.copy()
        for s, ii in sidx.items():
            l[ii] = rng.permutation(labs[ii])
        sims[t] = H(l)
    p = (1 + (sims >= obs - 1e-12).sum(0)) / (nperm + 1)
    # min-p null
    ps = np.empty_like(sims)
    for j in range(len(mets)):
        order = np.sort(sims[:, j])
        ps[:, j] = 1 - np.searchsorted(order, sims[:, j] - 1e-12, side="left") / nperm
    fam = (1 + (ps.min(1) <= p.min() + 1e-12).sum()) / (nperm + 1)
    return dict(zip(mets, p)), fam
print("== 1. is there a seat (install) effect? stratified Kruskal-Wallis over the seats, permutation within seed, min-p over the listed metrics")
for name, rows, cell, mets in (("aa5", R5, "c8-100", METS), ("aa5", R5, "c2-100", cm.CL5), ("aa7", R7, "c8-100", METS)):
    rr = [r for r in rows if r["cell"] == cell]
    p, fam = omnibus(rr, mets)
    print(f"  {name} {cell[:2]} ({len({r['arm'] for r in rr})} seats): " + "  ".join(f"{m.split('/')[0][:8]}:{p[m]:.4f}" for m in mets) + f"   min-p family p={fam:.4f}")

# ---------- 2. variance components (log scale): within-seat-and-seed row sd; between-seat sd of seat means (seed-balanced), method of moments per session
print("\n== 2. variance components at c8 and c2 (ln scale, %): row sd within seat and seed; sd of the seat means; the part of it not explained by row noise (sqrt(max(0, var_means - var_row/12)))")
for name, rows, cells in (("aa5", R5, ["c2-100", "c8-100"]), ("aa7", R7, ["c8-100"])):
    for cell in cells:
        for m in (cm.CL5 if cell == "c2-100" else METS):
            rr = [r for r in rows if r["cell"] == cell]
            arms = sorted({r["arm"] for r in rr}); seeds = sorted({r["seed"] for r in rr})
            res, means = [], []
            for a in arms:
                sm = []
                for s in seeds:
                    v = np.log([cm.val(r, m) for r in rr if r["arm"] == a and r["seed"] == s])
                    res += list(v - v.mean()); sm.append(v.mean())
                means.append(np.mean(sm))
            dfw = len(rr) - len(arms) * len(seeds)
            s2 = float(np.sum(np.square(res)) / dfw)
            vm = float(np.var(means, ddof=1))
            F = vm / (s2 / 12)
            print(f"  {name} {cell[:2]} {m:20s} row sd {100*math.sqrt(s2):6.2f}  seat-mean sd {100*math.sqrt(vm):6.2f} (k={len(arms)})  F={F:5.2f}  excess seat sd {100*math.sqrt(max(0.0, vm - s2/12)):6.2f}")

# ---------- 3. schedule simulation: one clause, two-sided, stratified exact rank-sum at 12+12 (6+6 per seed, no ties)
def null_table():
    # distribution of the sum of 6 of the ranks 1..12, then convolve two seeds
    cnt = {}
    for cb in itertools.combinations(range(1, 13), 6):
        s = sum(cb); cnt[s] = cnt.get(s, 0) + 1
    tot = {}
    for a, ca in cnt.items():
        for b, cb_ in cnt.items():
            tot[a + b] = tot.get(a + b, 0) + ca * cb_
    ks = sorted(tot); n = sum(tot.values())
    c = np.array([tot[k] for k in ks], float) / n
    le = np.cumsum(c); ge = np.cumsum(c[::-1])[::-1]
    return {k: min(1.0, 2 * min(le[i], ge[i])) for i, k in enumerate(ks)}
NT = null_table()
def sched(rows, cell, a, b):
    rr = [r for r in rows if r["cell"] == cell and r["arm"] in (a, b)]
    t = np.array([r["idx"] for r in rr], float)
    lab = np.array([r["arm"] == b for r in rr]); seed = np.array([r["seed"] for r in rr])
    grp = np.array([f"{r['seed']}-{r['rep']}" for r in rr])
    return t, lab, seed, grp
def pval(x, lab, seed):
    S = 0
    for s in np.unique(seed):
        ii = np.where(seed == s)[0]
        rk = np.argsort(np.argsort(x[ii])) + 1
        S += int(rk[lab[ii]].sum())
    return NT[S]
def simulate(t, lab, seed, grp, kind, par, n=20000):
    hits = 0
    N = len(t); order = np.argsort(t); tt = (t - t.min()) / (t.max() - t.min())
    ug = {g: i for i, g in enumerate(dict.fromkeys(grp[order]))}
    gi = np.array([ug[g] for g in grp])
    for _ in range(n):
        e = rng.standard_normal(N)
        if kind == "iid":
            x = e
        elif kind == "drift":            # linear session drift of `par` row-sd end to end
            x = e + par * tt
        elif kind == "group":            # a random level per group (time block), sd `par`
            x = e + par * rng.standard_normal(len(ug))[gi]
        elif kind == "ar1":              # AR(1) in run order over the scored rows (gaps ignored), coefficient `par`
            z = np.empty(N); z[0] = e[0]
            for i in range(1, N):
                z[i] = par * z[i - 1] + math.sqrt(1 - par * par) * e[i]
            x = np.empty(N); x[order] = z
        elif kind == "seat":             # one level per seat (install), sd `par`, drawn once per session
            x = e + par * rng.standard_normal() * lab + par * rng.standard_normal() * (~lab)
        hits += pval(x, lab, seed) <= 0.05
    return hits / n
print("\n== 3. size of the stratified two-sided rank-sum at nominal 0.05 (attainable level printed as iid) on the REAL run orders, 20 000 draws each")
for name, rows, a, b in (("aa5 c8 B/C (cyclic rotation, 3 arms)", R5, "B", "C"), ("aa7 c8 B/C (B C | C B)", R7, "B", "C")):
    t, lab, seed, grp = sched(rows, "c8-100", a, b)
    out = [("iid", 0)] + [("drift", 2.0), ("drift", 5.0), ("group", 1.0), ("group", 2.0), ("ar1", 0.5), ("ar1", 0.8), ("ar1", -0.5), ("seat", 0.25), ("seat", 0.5), ("seat", 1.0)]
    print(f"  {name}: " + "  ".join(f"{k}{'' if k == 'iid' else par}:{simulate(t, lab, seed, grp, k, par):.3f}" for k, par in out))

# ---------- 4. the confirmation, scored other ways
print("\n== 4. aa7 scored other ways")
B7 = [r for r in R7 if r["arm"] == "B"]; C7 = [r for r in R7 if r["arm"] == "C"]
ep = cm.ExactPool(B7 + C7, cm.CL5)
p, T, pc = ep.score(range(12, 24))
print(f"  whole pool, two-sided (as registered): exact pool p={p:.4f}; per clause {dict((k, round(v, 4)) for k, v in pc.items())}")
# argmin clause of aa5 only (goodput), in aa5's direction (C higher): one-sided exact stratified p
sc = ep.scores["goodput"]; u, p2, allp = ep.pl["goodput"]
tot = ep.sums["goodput"][0]
for a_ in ep.sums["goodput"][1:]:
    tot = np.add.outer(tot, a_)
obs = sc[12:].sum()
print(f"  aa5's argmin clause alone (c8 goodput), aa5's direction (C higher): one-sided exact p={(tot >= obs - 1e-9).mean():.4f}; two-sided {pc['goodput']:.4f}")
# without the session's first row
B7x = [r for r in B7 if r["idx"] != 0]
epx = cm.ExactPool(B7x + C7, cm.CL5, k_per_seed={s: sum(1 for r in C7 if r["seed"] == s) for s in ("43", "8")})
p, T, pc = epx.score(range(len(B7x), len(B7x) + 12))
print(f"  without the session's first row (B s43 r1): exact pool p={p:.4f}; cpu_srv p={pc['cpu_srv/GB']:.4f}")
# cluster-style: per (seed, rep) pair difference, sign-flip min-p over 5 clauses (blocked test)
def blocked_minp(rows, cell, a, b):
    keys = sorted({(r["seed"], r["rep"]) for r in rows if r["cell"] == cell})
    D = np.array([[math.log([cm.val(r, c) for r in rows if r["cell"] == cell and (r["seed"], r["rep"]) == k and r["arm"] == b][0] / [cm.val(r, c) for r in rows if r["cell"] == cell and (r["seed"], r["rep"]) == k and r["arm"] == a][0]) for c in cm.CL5] for k in keys])
    R = np.array([cm.midranks(np.abs(D[:, j])) for j in range(D.shape[1])]).T * np.sign(D)       # signed ranks
    sg = np.array(list(itertools.product((1, -1), repeat=len(keys))))
    W = np.abs(sg @ R)                                # 4096 x 5
    obs = np.abs(R.sum(0))
    pcl = (W >= obs - 1e-9).mean(0)
    pall = np.array([(W[:, j][None, :] >= W[:, j][:, None] - 1e-9).mean(1) for j in range(R.shape[1])]).T
    return float((pall.min(1) <= pcl.min() + 1e-12).mean()), dict(zip(cm.CL5, np.round(pcl, 4)))
for name, rows, prs in (("aa5", R5, [("B", "C"), ("B", "P"), ("P", "C")]), ("aa7", R7, [("B", "C")])):
    for a, b in prs:
        fp, pcl = blocked_minp(rows, "c8-100", a, b)
        print(f"  blocked (within-group signed-rank, sign-flip, min-p over 5 clauses) {name} c8 {b}/{a}: pool p={fp:.4f} {pcl}")

# ---------- 5. T-window
print("\n== 5. T-window: the 60 identical-binary c8 rows")
allr = [("aa5", r) for r in R5 if r["cell"] == "c8-100"] + [("aa7", r) for r in R7]
sh = np.array([r["twin_share"] for _, r in allr]); shw = np.array([r["twin_share_wrtt"] for _, r in allr]); nq = np.array([r["twin_nq"] for _, r in allr])
out = np.round((1 - sh) * nq).astype(int)
print(f"  rtt lag: below 0.90: {(sh < 0.9).sum()} of 60; below 0.85: {(sh < 0.85).sum()}; below 0.80: {(sh < 0.80).sum()}; below 0.75: {(sh < 0.75).sum()}; rows with any window out: {(out > 0).sum()}")
print(f"  wrtt lag: below 0.90: {(shw < 0.9).sum()} of 60; below 0.85: {(shw < 0.85).sum()}; below 0.80: {(shw < 0.80).sum()}; below 0.75: {(shw < 0.75).sum()}")
print(f"  qualifying windows per row: {nq.min()}..{nq.max()} (median {np.median(nq):.0f}); windows out of band: {out.sum()} of {nq.sum()} = {out.sum()/nq.sum():.4f}; out per row histogram {dict(zip(*np.unique(out, return_counts=True)))}")
print("  rows below 0.90:", [(s, r["arm"], r["seed"], r["rep"], round(r["twin_share"], 3), r["twin_nq"], int(round((1 - r["twin_share"]) * r["twin_nq"]))) for s, r in allr if r["twin_share"] < 0.9])
print("  exactly at 0.90 or with 2 windows out:", [(s, r["arm"], r["seed"], r["rep"], round(r["twin_share"], 3), r["twin_nq"]) for s, r in allr if int(round((1 - r["twin_share"]) * r["twin_nq"])) == 2])
for s in ("aa5", "aa7"):
    for arm in "BPC":
        rr = [r for ss, r in allr if ss == s and r["arm"] == arm]
        if rr:
            o = sum(int(round((1 - r["twin_share"]) * r["twin_nq"])) for r in rr); q = sum(r["twin_nq"] for r in rr)
            ow = sum(int(round((1 - r["twin_share_wrtt"]) * r["twin_nq"])) for r in rr)
            print(f"  {s} {arm}: pooled share (rtt) {1 - o/q:.4f} ({o} of {q} out); pooled (wrtt, same nq assumed) {1 - ow/q:.4f}; rows below 0.90: {sum(1 for r in rr if r['twin_share'] < 0.9)}; row median {np.median([r['twin_share'] for r in rr]):.3f}; row mean {np.mean([r['twin_share'] for r in rr]):.4f}")
def binom_tail(n, p, k):      # P(X >= k)
    return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))
def cp(k, n, a=0.05):
    from math import comb
    lo, hi = 0.0, 1.0
    def cdf(p, kk): return sum(comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(0, kk + 1))
    # lower: P(X>=k|p)=a/2 ; upper: P(X<=k|p)=a/2
    def solve(f, target):
        a_, b_ = 0.0, 1.0
        for _ in range(60):
            m = (a_ + b_) / 2
            if f(m) > target: a_ = m
            else: b_ = m
        return (a_ + b_) / 2
    upper = solve(lambda p: cdf(p, k), a / 2)
    lower = 1 - solve(lambda p: cdf(1 - p, n - k), a / 2) if k > 0 else 0.0
    return lower, upper
for k, n, tag in ((5, 60, "rtt < 0.90"), (int((shw < 0.9).sum()), 60, "wrtt < 0.90"), (int((sh < 0.85).sum()), 60, "rtt < 0.85"), (int((sh < 0.80).sum()), 60, "rtt < 0.80")):
    lo, hi = cp(k, n)
    print(f"  per-row rate {tag}: {k}/{n} = {k/n:.3f}, Clopper-Pearson 95 % [{lo:.3f}, {hi:.3f}]")
    for p in (k / n, hi):
        print(f"     at p={p:.3f}: 12-row arm P(more than a rows low) for a=1,2,3,4: " + " ".join(f"{binom_tail(12, p, a + 1):.3f}" for a in (1, 2, 3, 4)))
