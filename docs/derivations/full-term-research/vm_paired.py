"""Step 2 (a): paired readings of the vm-knee session. Arms of a group share a netem seed (sNNN), so each capped arm is
compared with the uncapped arm of its own group: Δd (ms), Δlog x, and U(δ) = Δlog x − δ·Δlog d per group, then the median
and the range over the six groups. usage: python vm_paired.py <run dir>"""
import math, re, statistics as st, sys

def rows(stage):
    by = {}
    for ln in open(f"{sys.argv[1]}/{stage}/score.txt", errors="replace"):
        if ln.startswith("KNROW") and "status=VALID" in ln:
            arm = re.search(r"arm=(\S+)", ln).group(1); grp = re.search(r" (s\d+) ", ln).group(1)
            d = dict(re.findall(r"(\w+)=([0-9.]+)", ln))
            by.setdefault(grp, {})[arm] = (float(d["r"]), float(d["inorder_ms"]), float(d["goodput"]))
    return by

def show(stage, ref, deltas):
    by = rows(stage); arms = sorted({a for g in by.values() for a in g})
    print(f"== {stage} (against {ref} of the same group; median [min, max] over groups)")
    for a in arms:
        if a == ref:
            continue
        pr = [(g[a], g[ref]) for g in by.values() if a in g and ref in g]
        dd = [x[1] - y[1] for x, y in pr]; dlx = [math.log(x[2] / y[2]) for x, y in pr]; dld = [math.log(x[1] / y[1]) for x, y in pr]
        us = {dl: [lx - dl * ld for lx, ld in zip(dlx, dld)] for dl in deltas}
        f = lambda v: f"{st.median(v):+.3f} [{min(v):+.3f}, {max(v):+.3f}]"
        print(f"  {a:6s} n={len(pr)} r={st.median([x[0] for x, _ in pr]):.3f} Δd_ms={f(dd)} Δlogx={f(dlx)} " + " ".join(f"U(δ={dl})={f(u)}" for dl, u in us.items()))

show("kr", "rN", (50.0, 5.0))
show("ka", "r02", (0.5, 5.0))
show("ad", "t64", (0.5,))
