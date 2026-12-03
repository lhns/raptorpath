"""POST HOC power check on the ROUND-1 rows (sim-c8-honest-inputs.md §5.2), run before the round-2 statistic was locked.

Usage: python -I power2.py <round-1 rows dir> > power2.out
Applies round 2's remedies to round 1's rows: the stall void by kind (stall2.py: "late" voids the row, "pre" voids
its goodput fields only), the pooled W 2048 control (all arms), W95 by linear interpolation of the per-W medians of
gp/ctl. Then, per arm, W95 and r = (W95(M) - W95(X)) / (W95(M) - 272.8) with 90 % bootstrap intervals (rows resampled
within each cell and within the pool, jointly, 2 000 resamples), and the share-crossing alternative W(S = S*) for
S* in {0.107, 0.12} beside it. A reading of round 1, not a result: it informs the choice of statistic and of n.
"""
import os
import random
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hi  # noqa: E402
import stall2  # noqa: E402

BASE = 272.8
WS = (192, 224, 256, 288, 320, 384, 448)


def main():
    import contextlib
    import io
    d = sys.argv[1]
    kinds = {(v[0], v[1] if v[1] == "dyn" else int(v[1]), v[2]): v[4] for v in stall2.scan([d]).values()}
    with contextlib.redirect_stdout(io.StringIO()):
        raw = hi.load([d])
    arms = sorted(raw)
    gp = {a: {w: [r for r in raw[a].get(w, []) if kinds.get((a, w, r["seed"])) is None] for w in WS + (2048,)} for a in arms}
    sh = {a: {w: [r for r in raw[a].get(w, []) if kinds.get((a, w, r["seed"])) != "late"] for w in WS} for a in arms}
    pool = [r for a in arms for r in gp[a][2048]]

    def w95(cells, pl):
        ctl = st.median(r["gp"] for r in pl)
        pts = [(w, st.median(r["gp"] for r in cells[w]) / ctl) for w in WS] + [(2048, 1.0)]
        return hi.interp_point(pts, 0.95)

    def wS(cells, s):
        return hi.interp_point([(w, st.median(r["share"] for r in cells[w])) for w in WS], s)

    rnd = random.Random(7)
    NB = 2000
    boots = []
    for _ in range(NB):
        pl = [rnd.choice(pool) for _ in pool]
        b = {}
        for a in arms:
            g = {w: [rnd.choice(v) for _ in v] for w, v in gp[a].items()}
            s = {w: [rnd.choice(v) for _ in v] for w, v in sh[a].items()}
            b[a] = (w95(g, pl), wS(s, 0.107), wS(s, 0.12))
        boots.append(b)
    ci = lambda xs: (sorted(xs)[int(0.05 * NB)], sorted(xs)[int(0.95 * NB) - 1])
    print(f"POST HOC (round-1 rows, round-2 remedies). pooled control n = {len(pool)}, "
          f"{st.median(r['gp'] for r in pool):.1f} Mbit/s; n per cell (goodput) shown per arm")
    point = {a: (w95(gp[a], pool), wS(sh[a], 0.107), wS(sh[a], 0.12)) for a in arms}
    for a in arms:
        n = {w: len(gp[a][w]) for w in WS}
        lo, hi_ = ci([b[a][0] for b in boots])
        print(f"{a}: W95 = {point[a][0]:.1f} [{lo:.1f}, {hi_:.1f}]  W(S=0.107) = {point[a][1]:.1f}  W(S=0.12) = {point[a][2]:.1f}  n {n}")
    for a in arms:
        if a == "M":
            continue
        r = (point["M"][0] - point[a][0]) / (point["M"][0] - BASE)
        rb = [(b["M"][0] - b[a][0]) / (b["M"][0] - BASE) for b in boots if b["M"][0] - BASE > 1]
        lo, hi_ = ci(rb)
        rs = [(point["M"][k] - point[a][k]) / (point["M"][k] - BASE) for k in (1, 2)]
        print(f"r({a}) on W95 = {r:.2f} [{lo:.2f}, {hi_:.2f}]   (share-crossing analogue: S*=0.107 {rs[0]:.2f}, S*=0.12 {rs[1]:.2f})")
    # n proxy: draw n rows per cell (with replacement) from round 1's rows, and a pool of 5·n control rows
    print("n proxy (rows drawn with replacement from round 1's; 1 500 draws; 90 % range of r):")
    for nn in (8, 10, 12, 16):
        rnd = random.Random(3)
        rs = {a: [] for a in arms if a != "M"}
        for _ in range(1500):
            pl = [rnd.choice(pool) for _ in range(5 * nn)]
            w = {a: w95({ww: [rnd.choice(v) for _ in range(nn)] for ww, v in gp[a].items()}, pl) for a in arms}
            for a in rs:
                if w["M"] - BASE > 1:
                    rs[a].append((w["M"] - w[a]) / (w["M"] - BASE))
        print(f"  n = {nn}: " + "  ".join(f"{a} [{sorted(v)[int(0.05 * len(v))]:.2f}, {sorted(v)[int(0.95 * len(v)) - 1]:.2f}]" for a, v in rs.items()))


if __name__ == "__main__":
    main()
