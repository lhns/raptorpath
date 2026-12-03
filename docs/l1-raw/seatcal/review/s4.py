# Fable's review of seat-calibration 1184e5fd (2026-12-03), copied unchanged below this line. Needs numpy.
"""Review sim 4: a re-install of all six copies between groups 6 and 7 (same paths). Power at 0.05, one clause, IND design, within-group relabelling.
pooled6 = SS of the 6 per-path means over 12 groups (the draft's statistic); inst12 = SS of the 12 (path, install) means over 6 groups each."""
import numpy as np
rng = np.random.default_rng(4)
G, K = 12, 6
half = (np.arange(G) >= 6).astype(int)
def one(k_path, k_inst, reinstall, nperm=399):
    lab = np.array([rng.permutation(K) for _ in range(G)])
    ep = rng.normal(0, k_path, K); ei = rng.normal(0, k_inst, (2, K))
    inst = half if reinstall else np.zeros(G, int)
    Y = rng.normal(0, 1, (G, K)) + ep[lab] + ei[inst[:, None], lab]
    Yc = Y - Y.mean(1, keepdims=True)
    P = np.argsort(rng.random((nperm, G, K)), axis=2)
    pos = np.argsort(lab, axis=1)
    def stats(p):                                   # p (..., G, K) slot of each copy
        v = np.take_along_axis(np.broadcast_to(Yc, p.shape), p, -1)
        a = (v.mean(-2) ** 2).sum(-1)
        b = (v[..., :6, :].mean(-2) ** 2).sum(-1) + (v[..., 6:, :].mean(-2) ** 2).sum(-1)
        return a, b
    a0, b0 = stats(pos); a, b = stats(P)
    return ((a >= a0).sum() + 1) / (nperm + 1) <= 0.05, ((b >= b0).sum() + 1) / (nperm + 1) <= 0.05
N = 1500
for label, kp, ki, re in (("single install, copy sd 0.5 (draft)", 0.5, 0.0, False), ("single install, copy sd 0.9 (draft)", 0.9, 0.0, False),
                          ("re-install, install-bound 0.5", 0.0, 0.5, True), ("re-install, install-bound 0.9", 0.0, 0.9, True),
                          ("re-install, path-bound 0.5", 0.5, 0.0, True), ("re-install, path-bound 0.9", 0.9, 0.0, True), ("re-install, null", 0.0, 0.0, True)):
    r = np.array([one(kp, ki, re) for _ in range(N)]).mean(0)
    print("%-38s pooled6 %.2f  inst12 %.2f" % (label, r[0], r[1]), flush=True)
