"""D4 sensitivity (post hoc, not a rescoring): paired S_x - S_M per cell, per-seed values, interval under other bootstrap seeds.
usage: python -I d4sens.py <dir holding sgs.py> <rows dir>"""
import sys, io, contextlib, statistics as st
sys.path.insert(0, sys.argv[1])
import sgs
with contextlib.redirect_stdout(io.StringIO()):
    cells, cv, led = sgs.load([sys.argv[2]])
sh = sgs.share
for x, y in (("G7", "M"), ("G7", "R"), ("R", "M"), ("G", "M")):
    for w in (256, 288, 320):
        a, b = cells[(x, w)]["sh"], cells[(y, w)]["sh"]
        pb = {r["seed"]: r for r in b}
        d = sorted((r["seed"], sh(r) - sh(pb[r["seed"]])) for r in a if r["seed"] in pb)
        lo, hi = sgs.diff_ci(a, b, sh, seed=w)
        los = [sgs.diff_ci(a, b, sh, seed=s)[0] for s in range(1, 41)]
        his = [sgs.diff_ci(a, b, sh, seed=s)[1] for s in range(1, 41)]
        print(f"S_{x}-S_{y} W{w}: n pairs {len(d)} median {st.median(v for _, v in d):+.4f} registered [{lo:+.4f},{hi:+.4f}] | 40 other bootstrap seeds: lo>0 on {sum(l > 0 for l in los)}, hi<0 on {sum(h < 0 for h in his)}; lo range [{min(los):+.4f},{max(los):+.4f}]")
        if (x, y) == ("G7", "M"):
            print("    per seed: " + " ".join(f"s{s}:{v:+.4f}" for s, v in d))
            # leave-one-out on the registered seed
            loo = []
            for k in range(len(d)):
                aa = [r for r in a if r["seed"] != d[k][0]]
                loo.append(sgs.diff_ci(aa, b, sh, seed=w)[0] if len(aa) >= 9 else None)
            print("    leave-one-pair-out lower bounds:", " ".join("%+.4f" % v if v is not None else "-" for v in loo), "| pairs needed for paired:", sgs.NMIN)
