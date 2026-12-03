import numpy as np
rng = np.random.default_rng(7)
G, K, NC = 12, 6, 6
def sim(k, nsim, nperm=300, nclause_eff=1):
    hit = 0
    for _ in range(nsim):
        lab = np.array([rng.permutation(K) for _ in range(G)])
        Y = rng.normal(0, 1, (NC, G, K)) + rng.normal(0, 1, (NC, G, 1))
        for c in range(nclause_eff):
            Y[c] += rng.normal(0, k, K)[lab]
        Yc = Y - Y.mean(2, keepdims=True)
        def S(l):
            oh = np.stack([(l == c) for c in range(K)])            # K,G,K
            m = np.einsum('xgj,cgj->xc', Yc, oh) / (G)             # per clause copy mean
            return (m ** 2).sum(1)                                  # NC
        s0 = S(lab)
        P = np.argsort(rng.random((nperm, G, K)), axis=2)
        Sp = np.array([S(P[i]) for i in range(nperm)])              # nperm, NC
        # per-clause p of observed and of each perm (rank among perms), then min-p
        def pvals(s): return ((Sp >= s).sum(0) + 1) / (nperm + 1)
        p_obs = pvals(s0).min()
        # null distribution of min-p over perms
        ranks = np.array([((Sp >= Sp[i]).sum(0) + 1) / (nperm + 1) for i in range(nperm)]).min(1)
        pf = ((ranks <= p_obs).sum() + 1) / (nperm + 1)
        hit += pf <= 0.05
    return hit / nsim
for k in (0.5, 0.9):
    print("family min-p (6 clauses), effect in 1 clause, copy sd %.1f x row sd: power %.2f; effect in 3 clauses: %.2f" % (k, sim(k, 150, 300, 1), sim(k, 150, 300, 3)), flush=True)
