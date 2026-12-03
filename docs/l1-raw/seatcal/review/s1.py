# Fable's review of seat-calibration 1184e5fd (2026-12-03), copied unchanged below this line. Needs numpy.
"""Review sim 1: Part 1 copy test, design x reference set, with and without a slot effect.
Designs: IND (independent per-group permutations), WIL (two Williams 6x6 squares, symbols relabelled per the draft),
WILR (the same 12 sequences assigned to the 12 groups at random).
Tests: T1 group-centred SS_copy against independent within-group relabellings (the draft's line 25);
       T2 the same after removing slot means too; T3 (WIL/WILR) reference = the 12 sequences reassigned to groups (design-based for WILR);
       T720 (WIL) reference = the 720 symbol relabellings (the draft's own draw)."""
import sys, itertools
import numpy as np
rng = np.random.default_rng(1)
G, K = 12, 6


def williams(n):
    base, lo, hi = [0], 1, n - 1
    while len(base) < n:
        base.append(lo); lo += 1
        if len(base) < n:
            base.append(hi); hi -= 1
    return np.array([[(b + i) % n for b in base] for i in range(n)])


W = williams(K)                                    # W[i, slot] = copy
# balance check
pos = np.zeros((K, K), int); pair = np.zeros((K, K), int)
for s in W:
    for j, c in enumerate(s):
        pos[c, j] += 1
        if j: pair[s[j - 1], c] += 1
assert (pos == 1).all() and (pair + np.eye(K, dtype=int) == 1).all()


def design(kind):
    """lab[g, slot] = copy."""
    if kind == "IND":
        return np.array([rng.permutation(K) for _ in range(G)])
    seqs = []
    for sq in range(2):
        p = rng.permutation(K)                     # symbol relabelling per square
        o = rng.permutation(K)                     # order of the square's sequences
        seqs.append(p[W][o])
    lab = np.concatenate(seqs)
    if kind == "WILR":
        lab = lab[rng.permutation(G)]
    return lab


def inv(lab):                                      # pos[g, copy] = slot
    return np.argsort(lab, axis=-1)


def ss(Yc, posn):                                  # Yc (G,K) by (group, slot); posn (..., G, K) slot of each copy -> SS of copy means
    y = np.broadcast_to(Yc, posn.shape[:-2] + Yc.shape)
    return (np.take_along_axis(y, posn, axis=-1).mean(-2) ** 2).sum(-1)


PERM6 = np.array(list(itertools.permutations(range(K))))


def one(kind, k, slot_sd, slot_shape, nperm):
    lab = design(kind)
    eff = rng.normal(0, k, K)
    if slot_shape == "lin":
        se = np.linspace(-1, 1, K); se = se / se.std() * slot_sd
    else:                                          # first-slot warm-up
        se = np.zeros(K); se[0] = 1.0; se = (se - se.mean()) / se.std() * slot_sd
    Y = rng.normal(0, 1, (G, K)) + rng.normal(0, 1, (G, 1)) + eff[lab] + se[None, :]
    Yc = Y - Y.mean(1, keepdims=True)
    Y2 = Yc - Yc.mean(0, keepdims=True)
    P = np.argsort(rng.random((nperm, G, K)), axis=2)
    out = {}
    p0 = inv(lab)
    for name, y in (("T1", Yc), ("T2", Y2)):
        s0 = ss(y, p0); sp = ss(y, P)
        out[name] = ((sp >= s0 - 1e-12).sum() + 1) / (nperm + 1)
    if kind != "IND":
        pi = np.argsort(rng.random((nperm, G)), axis=1)
        sp = ss(Yc, p0[pi]); s0 = ss(Yc, p0)
        out["T3"] = ((sp >= s0 - 1e-12).sum() + 1) / (nperm + 1)
    if kind == "WIL":
        sp = np.array([ss(Yc, inv(q[lab])) for q in PERM6[::8]])
        out["T720spread"] = float(sp.max() - sp.min())
    return out


def run(kind, k, slot_sd, slot_shape="lin", nsim=1500, nperm=499):
    acc = {}
    for _ in range(nsim):
        for n, v in one(kind, k, slot_sd, slot_shape, nperm).items():
            acc.setdefault(n, []).append(v)
    return {n: (np.mean(np.array(v) <= 0.05) if not n.endswith("spread") else max(v)) for n, v in acc.items()}


if __name__ == "__main__":
    nsim = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    print("rejection rate at 0.05; nsim=%d (se <= %.3f)" % (nsim, 0.5 / nsim ** 0.5))
    for shape in ("lin", "first"):
        for slot_sd in (0.0, 0.5, 1.0):
            if shape == "first" and slot_sd == 0.0:
                continue
            for k in (0.0, 0.5, 0.9):
                row = []
                for kind in ("IND", "WIL", "WILR"):
                    r = run(kind, k, slot_sd, shape, nsim)
                    row.append(kind + " " + " ".join("%s=%.3f" % (n, v) if not n.endswith("spread") else "%s=%.1e" % (n, v) for n, v in r.items()))
                print("slot %-5s sd %.1f copy sd %.1f | " % (shape, slot_sd, k) + " | ".join(row), flush=True)
