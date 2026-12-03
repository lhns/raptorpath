# Copied from the reviewer's (Fable) check of bbr-scoring-audit 73c59c95; run from the repo root: python -I docs/derivations/bbr-scoring-audit/margin_sens.py .
"""Sensitivity of the post-hoc margin rescoring to the margin's size (reviewer check; reads committed rows only)."""
import os, sys
wt = sys.argv[1]
os.chdir(wt)
sys.path.insert(0, os.path.join(wt, "docs", "derivations", "bbr-scoring-audit"))
sys.path.insert(0, os.path.join(wt, "tools", "l1"))
import noise as nz
pb = nz.pb

def run(name, base, cand, cells, scale=1.0, use_q95=False, only=None):
    res0 = pb.resolution(nz.labelled(base, "BASE"), "BASE", cells=[(c, "def") for c in cells], clause_set="v2")
    tol = {(r["cell"], r["clause"]): (r["q95"] if use_q95 else r["tol"] * scale) for r in res0}
    shifted = []
    for r in nz.labelled(cand, "CAND"):
        r = dict(r)
        for n, k, sg in pb.clause_defs(r["cell"], "v2"):
            if r.get(k) is not None and (only is None or only(n)):
                t = tol[(r["cell"], n)]
                r[k] = r[k] / (1 + t) if sg > 0 else r[k] / (1 - t)
        shifted.append(r)
    rows = nz.labelled(base, "BASE") + shifted
    res = pb.statistic_rank(rows, "BASE", "CAND", cells=[(c, "def") for c in cells], clause_set="v2")
    fl = sorted((p, k) for k, p in res["p_true"].items() if p <= 0.05)
    print(f"{name:<34} family p {res['p']:.4f} min-p {res['T_true']:.4f} at {res['argmin']}; flags: " + ", ".join(f"{k[0]} {k[1]} {p:.4f}" for p, k in fl))

G1b, G1c = nz.arm_rows(nz.G1, "BASE", nz.ALL4), nz.arm_rows(nz.G1, "CAND", nz.ALL4)
G3b, G3c = nz.arm_rows(nz.G3, "BASE", nz.ALL4), nz.arm_rows(nz.G3, "CAND", nz.ALL4)
for s in (0.0, 0.25, 0.5, 0.75, 1.0):
    run(f"G1 margin = {s:.2f} x tol", G1b, G1c, nz.ALL4, s)
run("G1 margin = B's own q95 |x|", G1b, G1c, nz.ALL4, use_q95=True)
run("G1 margin only on goodput (tol)", G1b, G1c, nz.ALL4, 1.0, only=lambda n: n == "goodput")
run("G1 margin only on CPU (tol)", G1b, G1c, nz.ALL4, 1.0, only=lambda n: n.startswith("cpu"))
for s in (0.5, 1.0):
    run(f"G3 margin = {s:.2f} x tol", G3b, G3c, nz.ALL4, s)
run("G3 margin = B's own q95 |x|", G3b, G3c, nz.ALL4, use_q95=True)
