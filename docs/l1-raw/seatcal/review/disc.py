# Fable's re-check of seat-calibration 62f77f2d (2026-12-03), copied unchanged below this line. Needs numpy.
"""Review sim (62f77f2d): does the registered copy/install label discriminate persisted from changed?
Imports the registered seatcal_power.py (stat, centre) by path. Joint outcomes of the copy6 and inst12 family tests on the SAME data and draws,
plus an interaction statistic (12 cell means minus the pooled copy means), same reference set. argv: SP_PATH NSIM B SEED [realised]"""
import sys, importlib.util, random
import numpy as np
spec = importlib.util.spec_from_file_location("sp", sys.argv[1]); sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
G, K, NC = 12, 6, 6
half = (np.arange(G) >= 6).astype(int)

def cell_tot(Yc, L12):
    tot = np.zeros(L12.shape[:-2] + (12,))
    for l in range(12):
        tot[..., l] = (np.broadcast_to(Yc, L12.shape) * (L12 == l)).sum(-1).sum(-1)
    return tot / 6.0

def stats3(Yc, L):   # L (..., G, K) copy labels -> copy6 SS, inst12 SS, interaction SS
    c = cell_tot(Yc, L + K * half[:, None])
    a, b = c[..., :6], c[..., 6:]
    return (((a + b) / 2) ** 2).sum(-1), (c ** 2).sum(-1), ((a - b) ** 2).sum(-1)

def fam(s):          # s (NC, B+1), index 0 observed -> family p
    p = (s[:, None, :] >= s[:, :, None] - 1e-12).sum(2) / float(s.shape[1])
    mn = p.min(0)
    return float((mn <= mn[0] + 1e-12).mean())

def one(rng, B, sd, ncl, kind, lab_fixed=None):
    lab = lab_fixed if lab_fixed is not None else np.array([rng.permutation(K) for _ in range(G)])
    P = np.argsort(rng.random((B, G, K)), axis=2)
    Lp = np.concatenate([lab[None], np.take_along_axis(np.broadcast_to(lab, (B, G, K)), P, 2)])
    S = [[], [], []]
    for c in range(NC):
        e = rng.normal(0, sd if c < ncl else 0, (2, K))
        eff = e[0][lab] if kind == "copy" else e[half[:, None], lab]
        Y = sp.centre(rng.normal(0, 1, (G, K)) + rng.normal(0, 1, (G, 1)) + eff)
        for i, s in enumerate(stats3(Y, Lp)):
            S[i].append(s)
    return [fam(np.stack(s)) for s in S]

if __name__ == "__main__":
    nsim, B, seed = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    rng = np.random.default_rng(seed)
    fixed = None
    if len(sys.argv) > 5:
        r = random.Random(20261204); fixed = []
        for _ in range(G):
            l = list(range(K)); r.shuffle(l); fixed.append(l)
        fixed = np.array(fixed)
    print("disc.py nsim=%d B=%d seed=%d design=%s" % (nsim, B, seed, "REALISED K1 table" if fixed is not None else "fresh draw per sim"), flush=True)
    for name, kind, sd, ncl in (("null", "copy", 0, 0), ("copy-bound 0.5 x3", "copy", 0.5, 3), ("copy-bound 0.9 x3", "copy", 0.9, 3), ("copy-bound 0.9 x1", "copy", 0.9, 1),
                                ("install-bound 0.5 x3", "inst", 0.5, 3), ("install-bound 0.9 x3", "inst", 0.9, 3)):
        r = np.array([one(rng, B, sd, ncl, kind, fixed) for _ in range(nsim)]) <= 0.05
        cp, i12, ix = r[:, 0], r[:, 1], r[:, 2]
        print("%-22s copy %.2f inst12 %.2f | registered label: install-bound(copy&inst12) %.2f copy-bound(copy&!inst12) %.2f inst12-only %.2f | interaction %.2f; copy&interaction %.2f copy&!interaction %.2f"
              % (name, cp.mean(), i12.mean(), (cp & i12).mean(), (cp & ~i12).mean(), (~cp & i12).mean(), ix.mean(), (cp & ix).mean(), (cp & ~ix).mean()), flush=True)
