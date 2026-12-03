# Fable's review of aa5-result 251b7081 (2026-12-03): copied unchanged below this line. Needs numpy. Arguments: see sys.argv below (HERE = this directory, T = tools/l1, LD5 / LD7 = docs/l1-raw/aa5/a/ld.log and docs/l1-raw/aa7/a/ld.log).
"""a3: run-order tables, covariates, serial structure, position effects, and the ldm[2] gauge."""
import sys
HERE, LD5, LD7 = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, HERE)
import numpy as np
import common as cm
R5 = cm.load(LD5); R7 = cm.load(LD7)

def spearman(a, b):
    ra, rb = cm.midranks(a), cm.midranks(b)
    return float(np.corrcoef(ra, rb)[0, 1])

print("== aa7 in run order")
print(" idx arm sd rep  t(s) gap wall  mbps  cpu_srv cpu_cli delay  coded  ldm2  ifd  twin  load1 io_b  srvlagE clilagE busy_med util")
pt = None
for r in R7:
    gap = r["h_t"] - pt if pt is not None else 0
    pt = r["h_t"]
    w = r["w69"]
    print(f" {r['idx']:3d}  {r['arm']}  {r['seed']:>2s}  {r['rep']} {r['h_t']:5d} {gap:3d} {r['wall_s']:4.0f} {r['mbps']:6.2f} {w['cpu_srv_gb']:6.2f} {w['cpu_cli_gb']:6.2f} {w['inorder_mean_ms']:6.0f} {w['coded_share']:.4f} {r['law']['ldm[2]']:5.0f} {r['law']['ifd']:4.0f} {r['twin_share']:.3f} {r.get('h_load1', float('nan')):5.2f} {r['io_before']:.2f} {r['srv_lag_E']:6.0f} {r['cli_lag_E']:6.0f} {r['busy_med']:4.0f} {r['util']:.3f}")

print("\n== aa5 c8 rows in run order")
pt = None
for r in R5:
    gap = r["h_t"] - pt if pt is not None else 0
    pt = r["h_t"]
    if r["cell"] != "c8-100":
        continue
    w = r["w69"]
    print(f" {r['idx']:3d}  {r['arm']}  {r['seed']:>2s}  {r['rep']} {r['h_t']:5d} {gap:3d} {r['wall_s']:4.0f} {r['mbps']:6.2f} {w['cpu_srv_gb']:6.2f} {w['cpu_cli_gb']:6.2f} {w['inorder_mean_ms']:6.0f} {w['coded_share']:.4f} {r['law']['ldm[2]']:5.0f} {r['law']['ifd']:4.0f} {r['twin_share']:.3f} {r.get('h_load1', float('nan')):5.2f} {r['io_before']:.2f} {r['srv_lag_E']:6.0f} {r['cli_lag_E']:6.0f} {r['busy_med']:4.0f} {r['util']:.3f}")

print("\n== per seat (install) medians at c8 [min..max]")
for name, rows in (("aa5", R5), ("aa7", R7)):
    for arm in sorted({r["arm"] for r in rows}):
        rr = [r for r in rows if r["cell"] == "c8-100" and r["arm"] == arm]
        print(f"  {name} {arm}: " + "  ".join(f"{c.split('/')[0][:8]} {cm.med([cm.val(r, c) for r in rr]):.4g} [{min(cm.val(r, c) for r in rr):.4g}..{max(cm.val(r, c) for r in rr):.4g}]" for c in cm.CL5 + ["ldm2"]))

print("\n== seed-centred (within cell and seed, log) residual correlations, pooled over seats and both sessions, c8 (60 rows): Spearman")
def resid(rows, c, by=("seed",)):
    out = np.zeros(len(rows))
    keys = sorted({tuple(r[k] for k in by) for r in rows})
    for k in keys:
        ii = [i for i, r in enumerate(rows) if tuple(r[x] for x in by) == k]
        v = np.log(np.array([max(cm.val(rows[i], c), 1e-9) for i in ii], float))
        out[ii] = v - np.median(v)
    return out
c8 = [dict(r, sess="5") for r in R5 if r["cell"] == "c8-100"] + [dict(r, sess="7") for r in R7]
names = cm.CL5 + ["ldm2", "twin", "wall_s", "h_load1", "io_before", "srv_lag_E", "cli_lag_E", "busy_med"]
res = {c: resid(c8, c, by=("sess", "seed")) for c in names}
print("            " + " ".join(f"{n.split('/')[0][:8]:>8s}" for n in names))
for a in names:
    print(f"  {a.split('/')[0][:10]:10s} " + " ".join(f"{spearman(res[a], res[b]):8.2f}" for b in names))
# the same with the seat (arm) median also removed: within-seat correlations
res2 = {c: resid(c8, c, by=("sess", "seed", "arm")) for c in names}
print("  within seat and seed:")
for a in ("cpu_srv/GB", "ldm2", "inorder_delay_mean", "goodput"):
    print(f"  {a.split('/')[0][:10]:10s} " + " ".join(f"{spearman(res2[a], res2[b]):8.2f}" for b in names))

print("\n== serial structure in run order (seed-centred log residuals): lag-k autocorrelation, per session and cell")
def acf(x, k):
    x = x - x.mean()
    return float((x[:-k] * x[k:]).sum() / (x * x).sum())
for name, rows, cells in (("aa5", R5, ["c2-100", "c8-100"]), ("aa7", R7, ["c8-100"])):
    for cell in cells:
        rr = [r for r in rows if r["cell"] == cell]
        for c in cm.CL5 + ["ldm2"]:
            if c == "ldm2" and cell == "c2-100":
                continue
            x = resid(rr, c)
            print(f"  {name} {cell[:2]} {c:20s} n={len(rr)} acf lag1..6: " + " ".join(f"{acf(x, k):+.2f}" for k in range(1, 7)) + f"   (2/sqrt(n)={2/np.sqrt(len(rr)):.2f})  trend rho(idx)={spearman(x, [r['idx'] for r in rr]):+.2f}")

print("\n== position within the group and cell, aa5 (position 0 follows a row of the other cell), medians")
for cell in ("c2-100", "c8-100"):
    rr = [r for r in R5 if r["cell"] == cell]
    gi = {}
    for r in rr:
        gi.setdefault((r["seed"], r["rep"]), []).append(r)
    for lst in gi.values():
        for p, r in enumerate(lst):
            r["pos"] = p
    for c in cm.CL5 + ["wall_s"]:
        print(f"  {cell[:2]} {c:20s} " + "  ".join(f"pos{p} {cm.med([cm.val(r, c) for r in rr if r['pos'] == p]):.4g}" for p in range(3)) + "   exact2 pos0 vs pos1+2: p=%.4f" % cm.exact2([cm.val(r, c) for r in rr if r["pos"] == 0], [cm.val(r, c) for r in rr if r["pos"] > 0]))

print("\n== ldm[2] at c8: exact two-sided rank-sum between seats (unstratified, as offbulk exact_rank_sum_p), and per-seat quartiles")
for name, rows, prs in (("aa5", R5, [("B", "C"), ("B", "P"), ("P", "C")]), ("aa7", R7, [("B", "C")])):
    for a, b in prs:
        x = [cm.val(r, "ldm2") for r in rows if r["cell"] == "c8-100" and r["arm"] == a]; y = [cm.val(r, "ldm2") for r in rows if r["cell"] == "c8-100" and r["arm"] == b]
        print(f"  {name} {b} vs {a}: medians {cm.med(x):.0f} vs {cm.med(y):.0f}  exact two-sided p={cm.exact2(x, y):.4f}")
for name, rows in (("aa5", R5), ("aa7", R7)):
    for arm in sorted({r["arm"] for r in rows}):
        v = sorted(cm.val(r, "ldm2") for r in rows if r["cell"] == "c8-100" and r["arm"] == arm)
        print(f"  {name} {arm} sorted ldm[2]: {[int(x) for x in v]}")
allv = np.array([cm.val(r, "ldm2") for r in c8])
print(f"  all 60 c8 rows: min {allv.min():.0f} q25 {np.percentile(allv, 25):.0f} median {np.median(allv):.0f} q75 {np.percentile(allv, 75):.0f} max {allv.max():.0f}; max/min {allv.max()/allv.min():.0f}; sd of ln = {np.log(allv).std():.2f}")
# within-seat structured splits of ldm2 (half, parity): exact two-sided 6+6
ps = []
for name, rows in (("aa5", R5), ("aa7", R7)):
    for arm in sorted({r["arm"] for r in rows}):
        rr = [r for r in rows if r["cell"] == "c8-100" and r["arm"] == arm]
        for sn, sf in (("half", lambda r: r["rep"] >= 4), ("parity", lambda r: r["rep"] % 2 == 0), ("seed", lambda r: r["seed"] in ("42", "43"))):
            p = cm.exact2([cm.val(r, "ldm2") for r in rr if not sf(r)], [cm.val(r, "ldm2") for r in rr if sf(r)])
            ps.append((name, arm, sn, round(p, 4)))
print("  within-seat 6+6 splits of ldm[2] (exact two-sided p):", ps)
