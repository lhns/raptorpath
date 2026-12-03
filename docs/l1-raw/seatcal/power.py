import numpy as np, sys
rng = np.random.default_rng(20261203)
G, K = 12, 6                       # 12 groups, each copy once per group (blocked Latin by randomisation)
def stat(y, lab):                  # y: (G,K) row values in copy order; lab: perm of copy per group -> between-copy SS after removing group means
    yc = y - y.mean(1, keepdims=True)
    m = np.zeros(K)
    for c in range(K):
        m[c] = yc[lab == c].mean()
    return (m ** 2).sum()
def pval(y, nperm=1000):
    # y[g, j] = value of row at (group g, row j); lab[g, j] = copy run in that row
    lab = np.array([rng.permutation(K) for _ in range(G)])
    yc = y - y.mean(1, keepdims=True)
    def S(l):
        return sum((yc[l == c].mean()) ** 2 for c in range(K))
    s0 = S(lab)
    cnt = 1
    for _ in range(nperm):
        l2 = np.array([rng.permutation(K) for _ in range(G)])
        # null relabel: rows are exchangeable within a group: reassign copy labels randomly
        if S(l2) >= s0: cnt += 1
    return cnt / (nperm + 1)
def sim(k, nsim, nperm=400):
    ps = []
    for _ in range(nsim):
        lab = np.array([rng.permutation(K) for _ in range(G)])
        eff = rng.normal(0, k, K)
        y = rng.normal(0, 1, (G, K)) + rng.normal(0, 1, (G, 1)) + eff[lab]
        yc = y - y.mean(1, keepdims=True)
        s0 = sum((yc[lab == c].mean()) ** 2 for c in range(K))
        # vectorised permutations of the labels
        P = np.argsort(rng.random((nperm, G, K)), axis=2)       # perm labels
        ge = 0
        for p in range(nperm):
            l2 = P[p]
            if sum((yc[l2 == c].mean()) ** 2 for c in range(K)) >= s0: ge += 1
        ps.append((ge + 1) / (nperm + 1))
    return np.array(ps)
for k in (0.0, 0.5, 0.9):
    ps = sim(k, 300, 300)
    print("copy sd = %.1f x row sd: power at 0.05 = %.2f, at 0.05/6 = %.2f (n=%d sims)" % (k, (ps <= .05).mean(), (ps <= .05/6).mean(), len(ps)), flush=True)
