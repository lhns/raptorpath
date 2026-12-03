# Fable's review of seat-calibration 1184e5fd (2026-12-03), copied unchanged below this line. Needs numpy.
"""Review sim 5: the position ("slot") test of the draft (group-centred SS of the 6 position means, position labels reassigned within groups)
under a copy effect, on IND and on the relabelled Williams design. Rejection rate at 0.05."""
import sys
import numpy as np
sys.argv = sys.argv[:1]
import s1
rng = s1.rng; G, K = s1.G, s1.K
def one(kind, k, slot_sd, nperm=499):
    lab = s1.design(kind)
    se = np.linspace(-1, 1, K); se = se / se.std() * slot_sd
    Y = rng.normal(0, 1, (G, K)) + rng.normal(0, k, K)[lab] + se[None, :]
    Yc = Y - Y.mean(1, keepdims=True)
    s0 = (Yc.mean(0) ** 2).sum()
    P = np.argsort(rng.random((nperm, G, K)), axis=2)
    sp = (np.take_along_axis(np.broadcast_to(Yc, P.shape), P, 2).mean(1) ** 2).sum(1)
    return ((sp >= s0 - 1e-12).sum() + 1) / (nperm + 1) <= 0.05
N = 1500
for k in (0.0, 0.9, 2.0):
    for sl in (0.0, 0.5):
        print("copy sd %.1f position sd %.1f: " % (k, sl) + "  ".join("%s %.3f" % (d, np.mean([one(d, k, sl) for _ in range(N)])) for d in ("IND", "WIL")), flush=True)
