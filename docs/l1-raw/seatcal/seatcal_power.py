"""Seat-calibration power and size of the REGISTERED design (seat-calibration-registration.md sections 3-4).
Design: 12 groups x 6 copies, independent per-group permutations (the registered draw), a re-install of all six copies between
groups 6 and 7. Six clauses with independent unit row noise plus a unit group effect; effects are copy-level normals (sd in row-sd units).
Test: values centred on group means and position means; statistic = sum of squared label means; reference = every within-group
relabelling (sampled, B draws shared by the six clauses); family p = min-p over the six clauses calibrated on the same draws.
Usage: python seatcal_power.py NSIM B SEED [null]"""
import sys
import numpy as np

G, K, NC = 12, 6, 6


def centre(Y):
    Y = Y - Y.mean(1, keepdims=True)
    return Y - Y.mean(0, keepdims=True)


def stat(Yc, L, nl):
    """Yc (..., G, K) by (group, column), L (..., G, K) integer label of each cell -> sum over labels of squared label means."""
    tot = np.zeros(L.shape[:-2] + (nl,))
    cnt = np.zeros(nl)
    for l in range(nl):
        m = (L == l)
        cnt[l] = m.sum(-1).sum(-1).flat[0]
        tot[..., l] = (np.broadcast_to(Yc, L.shape) * m).sum(-1).sum(-1)
    return ((tot / cnt) ** 2).sum(-1)


HALF = (np.arange(G) >= 6).astype(int)


def inter_stat(Yc, L, nl=None):
    """Copy x install interaction: sum over copies of (install-1 cell mean - install-2 cell mean)^2 of the centred values (6 groups a cell)."""
    t = np.zeros(L.shape[:-2] + (2, K))
    for h in (0, 1):
        for l in range(K):
            t[..., h, l] = (np.broadcast_to(Yc, L.shape) * ((L == l) & (HALF[:, None] == h))).sum(-1).sum(-1) / 6.0
    return ((t[..., 0, :] - t[..., 1, :]) ** 2).sum(-1)


def family_p(Ycs, L, nl, rng, B, statf=None):
    """Ycs: list of NC centred (G,K) arrays sharing the labelling L (G,K); permutes labels within groups. Returns (family p, per-clause p)."""
    P = np.argsort(rng.random((B, G, K)), axis=2)
    Lp = np.take_along_axis(np.broadcast_to(L, (B, G, K)), P, 2)
    f = statf or stat
    s = np.stack([np.concatenate([[f(Y, L, nl)], f(Y, Lp, nl)]) for Y in Ycs])    # (NC, B+1), index 0 observed
    p = (s[:, None, :] >= s[:, :, None] - 1e-12).sum(2) / (B + 1.0)                      # p[c, b]: rank of draw b among the draws
    mn = p.min(0)
    return float((mn <= mn[0] + 1e-12).mean()), p[:, 0]


def one(rng, B, copy_sd, nclauses, kind="copy", pos_sd=0.0, reinstall=True, test="copy"):
    """kind: copy (path/file-bound effect), inst (install-bound: fresh normal per (path, install)); test: copy | interaction | position."""
    lab = np.array([rng.permutation(K) for _ in range(G)])       # lab[g, position] = copy
    half = (np.arange(G) >= 6).astype(int) if reinstall else np.zeros(G, int)
    Ycs, Yps = [], []
    for c in range(NC):
        act = c < nclauses
        e = rng.normal(0, copy_sd if act else 0, (2, K))
        ee = e[0] if kind == "copy" else e[half[:, None], lab]
        eff = ee[lab] if kind == "copy" else ee
        se = np.linspace(-1, 1, K) * pos_sd / 0.7071 if pos_sd else np.zeros(K)
        Y = rng.normal(0, 1, (G, K)) + rng.normal(0, 1, (G, 1)) + eff + se[None, :]      # (group, position)
        Ycs.append(centre(Y))
        Z = np.take_along_axis(Y, np.argsort(lab, axis=1), 1)                              # (group, copy)
        Yps.append(centre(Z))
    if test == "copy":
        return family_p(Ycs, lab, K, rng, B)[0]
    if test == "interaction":      # the same centring and draws; statistic = the copy x install interaction (registration section 3)
        return family_p(Ycs, lab, K, rng, B, inter_stat)[0]
    return family_p(Yps, np.argsort(lab, axis=1), K, rng, B)[0]     # position test: columns = copy, labels = position


if __name__ == "__main__":
    nsim, B, seed = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    rng = np.random.default_rng(seed)
    print("seatcal_power.py nsim=%d B=%d seed=%d; rejection rate of family p <= 0.05 (se <= %.3f)" % (nsim, B, seed, 0.5 / nsim ** 0.5))
    rows = [("null", "copy", 0.0, 0, 0.0), ("copy-bound 0.5, 1 clause", "copy", 0.5, 1, 0.0), ("copy-bound 0.5, 3 clauses", "copy", 0.5, 3, 0.0),
            ("copy-bound 0.9, 1 clause", "copy", 0.9, 1, 0.0), ("copy-bound 0.9, 3 clauses", "copy", 0.9, 3, 0.0),
            ("install-bound 0.5, 3 clauses", "inst", 0.5, 3, 0.0), ("install-bound 0.9, 3 clauses", "inst", 0.9, 3, 0.0),
            ("null + position effect sd 0.5", "copy", 0.0, 0, 0.5), ("copy-bound 0.5, 3 clauses + position sd 0.5", "copy", 0.5, 3, 0.5)]
    if len(sys.argv) > 4 and sys.argv[4] == "null":      # the null row alone, for a tighter size
        rows = rows[:1]
    for name, kind, sd, nc, ps in rows:
        r = {t: np.mean([one(rng, B, sd, nc, kind, ps, True, t) <= 0.05 for _ in range(nsim)]) for t in ("copy", "interaction", "position")}
        print("%-46s copy6 %.2f  interaction %.2f  position %.2f" % (name, r["copy"], r["interaction"], r["position"]), flush=True)
