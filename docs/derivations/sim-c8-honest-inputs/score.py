"""Scores the registered clauses of docs/derivations/sim-c8-honest-inputs.md §2.4-2.6 on the readout of hi.py.

Usage: python -I score.py <rows dir> [<rows dir> ...] > reg.out   (arms M, MW, F, FW; cells W 192..448, 2048, dyn)
Prints hi.py's per-arm tables first, then the witnesses, the predictions and the decision, literally as registered.
"""
import random
import statistics as st
import sys

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hi  # noqa: E402

BASE = 272.8                 # Σλᵢ·R̂ᵢ, store-coupling.md §0 (F0)
B = BASE * 1.15              # 313.7
NB = 2000
OFFGRID_LO, OFFGRID_HI = 192, 448


def med(rows, k, i=None):
    return st.median([(r[k][i] if i is not None else r[k]) for r in rows])


def w95(A):
    return hi.band({w: v for w, v in A.items() if w != "dyn"}, 0.95)


def resample(A, rnd):
    return {w: [rnd.choice(v) for _ in v] for w, v in A.items() if w != "dyn"}


def boot2(A, Bm, fn, seed=7):
    """90 % interval of fn(resampled A, resampled Bm) over NB independent resamples."""
    rnd = random.Random(seed)
    xs = sorted(fn(resample(A, rnd), resample(Bm, rnd)) for _ in range(NB))
    if any(x != x for x in xs):
        return float("nan"), float("nan")
    return xs[int(0.05 * NB)], xs[int(0.95 * NB) - 1]


def q0(A, w=320):
    return med(A[w], "s", 0) - 16.0 if A.get(w) else float("nan")    # nan: the cell is VOID or empty


def share(A, w=320):
    return med(A[w], "share") if A.get(w) else float("nan")


def main():
    arms = hi.main()
    print()
    print("================ SCORING (registration §2.4-2.6, applied literally) ================")
    need = ("M", "MW", "F", "FW")
    missing = [a for a in need if a not in arms]
    if missing:
        print("missing arms:", missing)
    # --- witnesses
    void = set()
    void_cells = set()       # (arm, W) cells voided by the static-store witness (§2.4); added after round 1
    print("-- witnesses")
    for a in need:
        A = arms.get(a, {})
        ns = {w: len(v) for w, v in A.items()}
        print(f"  {a}: n per cell {dict(sorted(ns.items(), key=lambda kv: (kv[0] == 'dyn', 0 if kv[0] == 'dyn' else kv[0])))}")
        rows = [r for v in A.values() for r in v]
        if a in ("MW", "FW"):
            ok = all(r["pw"] and r["pw"][0] == r["pw"][1] > 0 and r["pw"][2] == r["pw"][3] > 0 for r in rows)
        else:
            ok = all(r["pw"] and r["pw"][0] == 0 and r["pw"][2] == 0 for r in rows)
        print(f"     seam {'on' if a.endswith('W') else 'off'} witness: {'PASS' if ok else 'FAIL'}")
        if not ok:
            void.add(a)
        bad = sorted(w for w, v in A.items() if w != "dyn" and w <= 448 and any(r["capw"] < 0.95 for r in v))
        print(f"     static store C = W on >= 95 % of LATE ticks (W <= 448): {'PASS' if not bad else 'FAIL at W ' + str(bad) + ' -> those cells VOID (§2.4)'}")
        void_cells.update((a, w) for w in bad)
        live = {w: min(r["slow_s"] for r in v) for w, v in A.items() if w != "dyn" and w >= 320}
        print(f"     slow leg live (min share of LATE seconds with a leg-1 placement), W >= 320: {live}")
        print(f"     MAX_CWND bind share of scw, leg 0 / leg 1, median per W: " + "; ".join(
            f"{w}: {med(v, 'bind', 0):.2f}/{med(v, 'bind', 1):.2f}" for w, v in sorted(A.items(), key=lambda kv: (kv[0] == 'dyn', 0 if kv[0] == 'dyn' else kv[0]))))
    for a in ("F", "FW"):
        A, M = arms.get(a, {}), arms.get("M", {})
        ok = True
        for w in sorted(x for x in A if x != "dyn" and x <= 448):
            io_a, io_m = med(A[w], "io", 0), med(M[w], "io", 0) if w in M else float("nan")
            good = io_a >= 0.6 and io_a >= 1.5 * io_m
            ok &= good
            print(f"  count-fix witness {a} W{w}: infl/sout leg 0 = {io_a:.2f} vs M {io_m:.2f} -> {'ok' if good else 'FAIL'}")
        print(f"  count-fix witness {a}: {'PASS' if ok else 'FAIL -> VOID'}")
        if not ok:
            void.add(a)
    # §2.4 applied (round-1 omission, fixed after its results): a VOID cell leaves the arm's map and counts n = 0
    for a, w in sorted(void_cells, key=str):
        print(f"  VOID cell {a} W{w} (static-store witness): excluded; n = 0")
        arms[a][w] = []
    unsc = [f"{a} W{w} n={len(v)}" for a in need for w, v in arms.get(a, {}).items() if len(v) < 6]
    for a in need:
        arms[a] = {w: v for w, v in arms.get(a, {}).items() if v}
    print("  cells with n < 6 (UNSCOREABLE cells):", unsc or "none")
    # --- per-arm band points
    print("-- W95 per arm (median-based; bootstrap 90 %)")
    W = {}
    for a in need:
        if a not in arms:
            continue
        A = arms[a]
        W[a] = w95(A)
        lo, hi_ = hi.boot({w: v for w, v in A.items() if w != "dyn"}, lambda rs: hi.band(rs, 0.95))
        print(f"  {a}: W95 = {W[a]:.1f} ({lo:.1f}-{hi_:.1f});  S(320) = {share(A):.4f};  q0(320) = s0 - 16 ms = {q0(A):.1f} ms;  s1(320) = {(med(A[320], 's', 1) if A.get(320) else float('nan')):.1f} ms")
    M = arms["M"]
    # --- predictions
    print("-- predictions")
    lo, hi_ = boot2(arms["F"], M, lambda a, m: share(a) / share(m))
    rat = share(arms["F"]) / share(M)
    p1 = "REFUTED (below)" if hi_ < 1.16 else "REFUTED (above)" if lo > 3.70 else ("HOLDS" if 1.16 <= rat <= 3.70 else "NOT REFUTED, median outside the band")
    if rat != rat:
        p1 = "UNSCORED (a P1 cell is VOID or empty)"
    print(f"  P1: S(F,320)/S(M,320) = {rat:.3f} (boot 90 % {lo:.3f}-{hi_:.3f}); band 1.16-3.70 -> {p1}; absolute S(F,320) = {share(arms['F']):.4f} vs 0.089-0.285 (reported)")
    for name, a, target in (("P2", "MW", 306.0), ("P3", "FW", 263.0)):
        ab = abs(W[a] - target) <= 0.10 * target
        rel = abs(W[a] / W["M"] - target / 333.6) <= 0.08
        print(f"  {name}: W95({a}) = {W[a]:.1f} vs {target:.0f} ±10 % -> {'holds' if ab else 'fails'};  W95({a})/W95(M) = {W[a] / W['M']:.3f} vs {target / 333.6:.3f} ± 0.08 -> {'holds' if rel else 'fails'};  {name} {'HOLDS' if (ab or rel) else 'REFUTED'}")
    print(f"  P5: W95(M) = {W['M']:.1f} vs 333.6 ±15 % -> {'holds' if abs(W['M'] - 333.6) <= 0.15 * 333.6 else 'fails'};  S(M,320) = {share(M):.4f}, ratio to 0.077 = {share(M) / 0.077:.2f} (0.7-1.4)")
    # --- the decision
    print("-- decision (§2.6)")
    if W["M"] <= 290:
        print("  W95(M) <= 290: UNSCOREABLE")
        return
    verdict = {}
    for a in ("MW", "F", "FW"):
        A = arms[a]
        r = (W["M"] - W[a]) / (W["M"] - BASE)
        dlo, dhi = boot2(A, M, lambda x, m: w95(x) - w95(m))
        slo, shi = boot2(A, M, lambda x, m: share(x) - share(m))
        a_ok = W[a] <= B and dhi < 0
        b_ok = r >= 0.7
        c_ok = q0(A) <= 0.5 * q0(M) and slo > 0
        leaves = r <= 0.3 or not dhi < 0
        off = W[a] < OFFGRID_LO or W[a] > OFFGRID_HI
        v = "REMOVES" if (a_ok and b_ok and c_ok) else "LEAVES" if leaves else "PARTIAL"
        verdict[a] = (v, off)
        print(f"  {a}: W95 {W[a]:.1f} (<= B {B:.1f}: {W[a] <= B}); W95 - W95(M) boot 90 % {dlo:.1f}..{dhi:.1f}; r = {r:.2f}; "
              f"q0 {q0(A):.1f} vs 0.5*q0(M) {0.5 * q0(M):.1f}; S - S(M) at 320 boot 90 % {slo:.4f}..{shi:.4f}; "
              f"(a) {a_ok} (b) {b_ok} (c) {c_ok} -> {v}{' [W95 off the grid]' if off else ''}")
    if void & {"F", "FW"}:
        print("  F or FW VOID -> NEEDS-MORE-fix-witness")
    elif any(len(arms[a].get(w, [])) < 6 for a in need for w in (256, 288, 320, 384, 2048)):
        print("  a deciding cell has n < 6 -> UNSCOREABLE")
    elif verdict["FW"][1] and verdict["FW"][0] != "REMOVES":
        print("  FW's W95 off the grid -> NEEDS-MORE-grid-or-power")
    elif verdict["F"][0] == "REMOVES":
        print("  DECISION: COUNT-FIX SUFFICES (INPUTS SUFFICE)")
    elif verdict["FW"][0] == "REMOVES":
        print("  DECISION: WINDOW ALSO NEEDED (INPUTS SUFFICE)" + ("; MW also removes it: the window alone suffices too" if verdict["MW"][0] == "REMOVES" else ""))
    elif verdict["FW"][0] == "LEAVES":
        print("  DECISION: LAW CHANGE NEEDED")
    else:
        print("  DECISION: NEEDS-MORE-grid-or-power (FW PARTIAL)")
    # P4
    rem = [a for a in ("MW", "F", "FW") if verdict[a][0] == "REMOVES"]
    p4 = "supported" if any(abs(W[a] - BASE) <= 0.15 * BASE for a in rem) else "refuted" if (verdict["FW"][0] == "REMOVES" and not (232 <= W["FW"] <= 314)) else "not decided"
    print(f"  P4 (the base law is the no-queue store): {p4}")
    for a in ("MW", "F", "FW"):
        s_same = abs(share(arms[a]) / share(M) - 1) <= 0.15
        if s_same and W[a] < W["M"] * 0.95:
            print(f"  OUTSIDE THE PRE-REGISTERED SET: {a} moves W95 while its share at 320 stays within 15 % of M's")


if __name__ == "__main__":
    main()
