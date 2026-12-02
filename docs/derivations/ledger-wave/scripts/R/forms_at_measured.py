# post-hoc: every P_fec form at the MEASURED operating points (not the spec's nominal ones).
# Functions are taken read-only from docs/derivations/pfec-continuous/pfec_review.py (which execs pfec_check.py).
import math, os, sys, time
import numpy as np
HERE = sys.argv[1]
os.chdir(HERE)
__file__ = os.path.join(HERE, "pfec_review.py")
src = open(__file__, encoding="utf-8").read()
exec(src.rsplit("# ================================================================= output", 1)[0])

def row(name, e, s2, r, A, slide=True, T=40000, seeds=(7, 11, 13), deltas=(1,)):
    out = [f"{name}: eps {e:.4f} s2 {s2:.2f} r {r:.3f} A {A} (r_c {e/(1-e):.4f})"]
    out.append(f"   shipped {p_cur(r,e,A,s2):.4f}  phi {p_phi(r,e,A,s2):.4f}  C6 {p_palm(r,e,A,s2):.4f}")
    if A <= 12:
        out.append(f"   C5(exact joint, interleaved) {palm_joint_exact(r,e,s2,A):.4f}")
    if slide:
        for d in deltas:
            t0 = time.time(); v = []; n = 0
            for sd in seeds:
                p, h = sliding_decode(e, s2, r, A, d, T=T, seed=sd); v.append(p); n += h
            m = float(np.mean(v)); se = float(np.std(v, ddof=1) / math.sqrt(len(v))) if len(v) > 1 else float('nan')
            out.append(f"   sliding bound (no deadline, generic rank) delta {d}: {m:.4f} (seed SE {se:.4f}, {n} holes, {time.time()-t0:.0f}s)")
    print("\n".join(out)); sys.stdout.flush()

which = sys.argv[2]
if which == "astar":
    print("== PL (block E, evicting, c2-100 single, Realtime, 700 sym/s): A* 5-6, Delta 1")
    row("PL law inputs (est eps, est s2, handed r)", 0.0072, 3.4, 0.41, 6, T=400000)
    row("PL law inputs, A* 5", 0.0072, 3.4, 0.41, 5, T=400000)
    row("PL wire truth (netem GE eps, s2 2.9; consumed r = W1*r = 0.51*0.41)", 0.0253, 2.9, 0.21, 6, T=150000)
    row("PL wire truth, handed r", 0.0253, 2.9, 0.41, 6, T=150000)
    row("PL est eps, consumed r", 0.0072, 3.4, 0.21, 6, T=400000)
elif which == "pm":
    print("== PM (block E, 8855 sym/s): A* 77, Delta 1")
    row("PM law inputs", 0.0035, 10.2, 0.245, 77, T=300000, seeds=(7, 11))
    row("PM wire truth eps, consumed r = .857*.245", 0.0253, 10.2, 0.21, 77, T=60000, seeds=(7, 11))
elif which == "w201":
    print("== W 201 Auto (VM batch 1 stage A, no-copy S2), Delta 1")
    row("c2 law inputs (handed rr p50)", 0.025, 16.6, 0.235, 201, T=60000, seeds=(7, 11))
    row("c2 consumed r, honest dispersion", 0.0253, 13.0, 0.188, 201, T=60000, seeds=(7, 11))
    row("c8 worst leg law inputs", 0.048, 20.0, 0.28, 201, T=60000, seeds=(7, 11))
    row("c8 consumed r, honest dispersion", 0.048, 12.0, 0.249, 201, T=60000, seeds=(7, 11))
