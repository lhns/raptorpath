# Fable's review of aa5-result 251b7081 (2026-12-03): copied unchanged below this line. Needs numpy. Arguments: see sys.argv below (HERE = this directory, T = tools/l1, LD5 / LD7 = docs/l1-raw/aa5/a/ld.log and docs/l1-raw/aa7/a/ld.log).
"""a2: (i) MC-seed sensitivity of the registered p; (ii) seat-orthogonal 12+12 relabellings; (iii) within-seat structured 6+6 splits; (iv) blocked (within-group) sign-flip p beside the registered one."""
import sys, itertools, random
HERE, T, LD5, LD7 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, HERE)
import numpy as np
import common as cm
sys.path.insert(0, T)
import offbulk_rows as rw, offbulk_stats as st, offbulk_family as fam
cl = fam._clauses_for("A", False, True)
r5 = rw.load_rows(LD5); r7 = rw.load_rows(LD7)

def reg(rows, a, b, cells, seed, n=10000):
    pools = [st.Pool(("A", c), [r for r in rows if r["cell"] == c and r["arm"] == a], [r for r in rows if r["cell"] == c and r["arm"] == b], cl, rw.clause_value, rw.is_bad) for c in cells]
    return st.rank_minp(pools, n_perm=n, seed=seed)
print("== (i) registered scorer, N_PERM 10 000, other RNG seeds (4141 is the registered one)")
for name, rows, cells in (("aa5 family", r5, ["c2-100", "c8-100"]), ("aa7 pool", r7, ["c8-100"])):
    ps = []
    for sd in [4141] + list(range(1, 25)):
        f = reg(rows, "B", "C", cells, sd)
        ps.append(f["p"])
    print(f"  {name}: seed 4141 p={ps[0]:.4f}; 24 other seeds: min {min(ps[1:]):.4f} median {np.median(ps[1:]):.4f} max {max(ps[1:]):.4f}; share <= 0.05: {np.mean(np.array(ps[1:]) <= 0.05):.2f}")

R5 = cm.load(LD5); R7 = cm.load(LD7)
# group / position structure of aa5: rows in run order; a group = one (seed, rep); within a group and cell, position 0..2
def annotate5(rows):
    for cell in ("c2-100", "c8-100"):
        rr = [r for r in rows if r["cell"] == cell]
        gi = {}
        for r in rr:
            key = (r["seed"], r["rep"])
            gi.setdefault(key, []).append(r)
        for g, (key, lst) in enumerate(gi.items()):
            for p, r in enumerate(lst):
                r["grp"], r["pos"] = g, p
annotate5(R5)
ARM = {"B": 0, "P": 1, "C": 2}
print("\n== aa5 schedule: per group the arm order (c2 | c8) and the run index of the group's first row")
for g in range(12):
    a2 = [r for r in R5 if r["cell"] == "c2-100" and r["grp"] == g]; a8 = [r for r in R5 if r["cell"] == "c8-100" and r["grp"] == g]
    print(f"  g{g:2d} s{a2[0]['seed']:>2s} r{a2[0]['rep']} c2 {''.join(r['arm'] for r in a2)} idx {[r['idx'] for r in a2]} | c8 {''.join(r['arm'] for r in a8)} idx {[r['idx'] for r in a8]}")

def pool_score(rows, labfn, a, b):
    base = [r for r in rows if labfn(r) == a]; cand = [r for r in rows if labfn(r) == b]
    ep = cm.ExactPool(base + cand, cm.CL5)
    p, Tm, pc = ep.score(range(len(base), len(base) + len(cand)))
    return p, Tm, pc, ep, (len(base), len(cand))

print("\n== (ii) 12+12 relabellings of aa5's 36 rows per cell: seat, rotation position, and the Latin label orthogonal to both ((pos - seat) mod 3 = group-shift class)")
labs = {"seat": lambda r: ARM[r["arm"]], "position": lambda r: r["pos"], "latin(pos+seat)": lambda r: (r["pos"] + ARM[r["arm"]]) % 3, "latin(pos-seat)": lambda r: (r["pos"] - ARM[r["arm"]]) % 3}
for ln, lf in labs.items():
    for a, b in ((0, 1), (0, 2), (1, 2)):
        out = []
        pt = []
        for cell in ("c2-100", "c8-100"):
            rr = [r for r in R5 if r["cell"] == cell]
            p, Tm, pc, ep, nn = pool_score(rr, lf, a, b)
            seeds_ok = all(sum(1 for r in rr if lf(r) == x and r["seed"] == s) == 6 for x in (a, b) for s in ("42", "7"))
            am = min(pc, key=pc.get)
            out.append(f"{cell[:2]} pool p={p:.3f} (argmin {am} {pc[am]:.4f}){'' if seeds_ok else ' [seed-unbalanced]'}")
            pt.append((ep, Tm))
        fp, _ = cm.family_p(pt)
        print(f"  {ln:16s} {b} vs {a}: " + " | ".join(out) + f" | family p={fp:.3f}")

print("\n== (ii-b) aa7 (24 rows): seat, and seat-orthogonal labels group parity / session half")
labs7 = {"seat C vs B": lambda r: r["arm"] == "C", "rep parity (even vs odd)": lambda r: r["rep"] % 2 == 0, "half (rep 4-6 vs 1-3)": lambda r: r["rep"] >= 4}
for ln, lf in labs7.items():
    p, Tm, pc, ep, nn = pool_score(R7, lf, False, True)
    print(f"  {ln:26s} n={nn} pool p={p:.4f}  " + "  ".join(f"{c.split('/')[0][:10]}:{pc[c]:.3f}" for c in cm.CL5))

print("\n== (iii) within-seat structured splits (same file, 6+6, 3+3 per seed; 400 labellings, so min two-sided clause p = 0.005). A drift / order screen, not the guard's rate")
splits = {"half (rep 4-6 vs 1-3)": lambda r: r["rep"] >= 4, "rep parity": lambda r: r["rep"] % 2 == 0}
res = []
for name, rows in (("aa5", R5), ("aa7", R7)):
    for cell in sorted({r["cell"] for r in rows}):
        for arm in sorted({r["arm"] for r in rows}):
            rr = [r for r in rows if r["cell"] == cell and r["arm"] == arm]
            for sn, sf in splits.items():
                p, Tm, pc, ep, nn = pool_score(rr, sf, False, True)
                am = min(pc, key=pc.get)
                res.append(p)
                print(f"  {name} {cell[:2]} {arm} {sn:22s} pool p={p:.3f} T={Tm:.3f} argmin {am}")
            if name == "aa5":
                # position 0 vs 2 (4+4, 2 per seed)
                rr2 = [r for r in rr if r["pos"] in (0, 2)]
                p, Tm, pc, ep, nn = pool_score(rr2, lambda r: r["pos"] == 2, False, True)
                print(f"  {name} {cell[:2]} {arm} position 2 vs 0 (4+4)   pool p={p:.3f} T={Tm:.3f}")
res = np.array(res)
print(f"  {len(res)} half/parity splits: share p<=0.05: {np.mean(res <= 0.05):.3f}; share <=0.10: {np.mean(res <= 0.10):.3f}; share <= 0.25: {np.mean(res <= 0.25):.3f}; median {np.median(res):.3f}")

print("\n== (iv) blocked view: within-group paired differences C - B (aa5: same group and cell; aa7: adjacent rows of the same seed and rep); sign-flip exact p on the mean log-ratio, signs")
def paired(rows, cell, a, b, c):
    d = []
    keys = sorted({(r["seed"], r["rep"]) for r in rows if r["cell"] == cell}, key=lambda k: min(r["idx"] for r in rows if r["cell"] == cell and (r["seed"], r["rep"]) == k))
    for k in keys:
        xa = [cm.val(r, c) for r in rows if r["cell"] == cell and (r["seed"], r["rep"]) == k and r["arm"] == a][0]
        xb = [cm.val(r, c) for r in rows if r["cell"] == cell and (r["seed"], r["rep"]) == k and r["arm"] == b][0]
        d.append(np.log(xb / xa))
    d = np.array(d)
    obs = abs(d.mean())
    cnt = sum(1 for sg in itertools.product((1, -1), repeat=len(d)) if abs((d * np.array(sg)).mean()) >= obs - 1e-15)
    return d, cnt / 2 ** len(d)
for name, rows, prs in (("aa5", R5, [("B", "C"), ("B", "P"), ("P", "C")]), ("aa7", R7, [("B", "C")])):
    for a, b in prs:
        for c in cm.CL5:
            d, p = paired(rows, "c8-100", a, b, c)
            print(f"  {name} c8 {b}/{a} {c:20s} mean ln ratio {d.mean():+.4f} signs +{int((d > 0).sum())}/-{int((d < 0).sum())} sign-flip p={p:.4f}  first6 {d[:6].mean():+.4f} last6 {d[6:].mean():+.4f}")
