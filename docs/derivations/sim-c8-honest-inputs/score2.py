"""Round-2 scorer (sim-c8-honest-inputs.md §4.3-4.7), applied literally.

Usage: python -I score2.py <rows dir> [...] > reg2.out
Arms M, MW, F, FW, FWX; static W 192..448, W 2048, dyn. Order: NO_DATA, STALL (stall2.py, blind), the static-store
witness on surviving rows, n >= 8 per cell, arm witnesses, then the scores.
"""
import os
import random
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hi  # noqa: E402
import stall2  # noqa: E402

ARMS = ("M", "MW", "F", "FW", "FWX")
WS = (192, 224, 256, 288, 320, 384, 448)
NB = 2000
R1 = {
    "M": (0.007, 0.014, 0.032, 0.059, 0.084, 0.116, 0.125),
    "MW": (0.043, 0.064, 0.086, 0.107, 0.127, 0.147, 0.151),
    "F": (0.008, 0.021, 0.045, 0.069, 0.096, 0.123, 0.127),
    "FW": (0.042, 0.052, 0.062, 0.078, 0.093, 0.122, 0.140),
}
FWX_PRED = (0.003, 0.020, 0.057, 0.102, 0.126, 0.153, 0.16)


def med(v, k, i=None):
    return st.median([(r[k][i] if i is not None else r[k]) for r in v])


def diff_ci(a, b, k="share", seed=11):
    """90 % bootstrap interval of median(a[k]) - median(b[k])."""
    rnd = random.Random(seed)
    xs = sorted(st.median(rnd.choice(a)[k] for _ in a) - st.median(rnd.choice(b)[k] for _ in b) for _ in range(NB))
    return xs[int(0.05 * NB)], xs[int(0.95 * NB) - 1]


def gt(a, b):
    lo, _ = diff_ci(a, b)
    return lo > 0


def lt(a, b):
    _, hi_ = diff_ci(a, b)
    return hi_ < 0


def main():
    dirs = sys.argv[1:]
    stalls = {f for f, v in stall2.scan(dirs).items() if v[3]}
    raw = hi.load(dirs)
    print(f"STALL rows voided: {len(stalls)}")
    # rows carry no file name; re-key by (arm, W, seed) from the stall scan
    sk = {(v[0], v[1] if v[1] == "dyn" else int(v[1]), v[2]) for f, v in stall2.scan(dirs).items() if v[3]}
    arms, cell_void, unscoreable = {}, set(), []
    for a in ARMS:
        A = {}
        for w, v in raw.get(a, {}).items():
            keep = [r for r in v if (a, w, r["seed"]) not in sk]
            if w != "dyn" and w <= 448:
                bad = [r for r in keep if r["capw"] < 0.95]
                if len(bad) > 1:
                    cell_void.add((a, w))
                    keep = []
                else:
                    keep = [r for r in keep if r["capw"] >= 0.95]
            A[w] = keep
            if w != "dyn" and len(keep) < 8:
                unscoreable.append((a, w, len(keep)))
        arms[a] = A
        print(f"{a}: n per cell after voids " + str({w: len(A[w]) for w in sorted(A, key=lambda x: (x == 'dyn', 0 if x == 'dyn' else x))}))
    print("VOID cells (static-store witness, > 1 failing row):", sorted(cell_void) or "none")
    print("UNSCOREABLE cells (n < 8):", unscoreable or "none")
    # arm witnesses
    wit_fail = set()
    for a in ARMS:
        rows = [r for v in arms[a].values() for r in v]
        won = a in ("MW", "FW", "FWX")
        okw = all(r["pw"] and ((r["pw"][0] == r["pw"][1] > 0 and r["pw"][2] == r["pw"][3] > 0) if won else (r["pw"][0] == 0 and r["pw"][2] == 0)) for r in rows)
        xon = a == "FWX"
        okx = all(r["px"] and ((r["px"][0] == 1 and r["px"][2] > 0 and r["px"][4] > 0) if xon else (r["px"][0] == 0 and r["px"][2] == 0 and r["px"][4] == 0)) for r in rows)
        if xon:
            frac = [r["px"][1] / r["px"][2] if (r["px"] and r["px"][2]) else 0.0 for w, v in arms[a].items() if w != "dyn" and 288 <= w <= 448 for r in v]
            okx = okx and frac and min(frac) >= 0.05
            print(f"  FWX excess non-zero share on leg 0 at W 288-448: min {min(frac) if frac else float('nan'):.3f}")
        okc = True
        if a in ("F", "FW", "FWX"):
            for w in WS:
                if arms[a].get(w) and arms["M"].get(w):
                    io_a, io_m = med(arms[a][w], "io", 0), med(arms["M"][w], "io", 0)
                    okc &= io_a >= 0.6 and io_a >= 1.5 * io_m
        print(f"  {a}: seam W {'on' if won else 'off'} {'PASS' if okw else 'FAIL'}; seam X {'on' if xon else 'off'} {'PASS' if okx else 'FAIL'}; count fix {'PASS' if okc else 'FAIL'}")
        if not (okw and okx and okc):
            wit_fail.add(a)
    # primary: share curves
    S = {a: {w: (med(arms[a][w], "share") if len(arms[a].get(w, [])) >= 8 else float("nan")) for w in WS} for a in ARMS}
    s0 = {a: {w: (med(arms[a][w], "s", 0) if len(arms[a].get(w, [])) >= 8 else float("nan")) for w in WS} for a in ARMS}
    print("-- share curve S(W) (median); s0 ms in brackets")
    print("arm | " + " | ".join(str(w) for w in WS))
    for a in ARMS:
        print(f"{a} | " + " | ".join(f"{S[a][w]:.4f} ({s0[a][w]:.1f})" for w in WS))
    ok = lambda a, w: len(arms[a].get(w, [])) >= 8
    # H criterion
    H = {a: (ok(a, 288) and S[a][288] >= 0.12 and s0[a][288] <= 18.5) for a in ARMS}
    print("-- H(X): S(288) >= 0.12 and s0(288) <= 18.5 ms: " + ", ".join(f"{a} {H[a]}" for a in ARMS))
    # predictions
    print("-- predictions")
    tol = lambda p: max(0.01, 0.30 * p)
    for a in ("M", "MW", "F", "FW"):
        out = [w for i, w in enumerate(WS) if ok(a, w) and abs(S[a][w] - R1[a][i]) > tol(R1[a][i])]
        print(f"  R1 {a}: outside tolerance at W {out} -> {'REFUTED' if len(out) >= 3 else 'HOLDS' if len(out) <= 2 else ''}")
    bad = [w for w in WS if w <= 320 and ok("MW", w) and ok("M", w) and diff_ci(arms["MW"][w], arms["M"][w])[1] <= 0]
    allgt = all(gt(arms["MW"][w], arms["M"][w]) for w in WS if w <= 320 and ok("MW", w) and ok("M", w))
    print(f"  R2 MW > M at every W <= 320: {'HOLDS' if allgt else 'REFUTED' if bad else 'NOT SHOWN'} (MW <= M at {bad})")
    r3w = (224, 256, 288, 320)
    notgt = [w for w in r3w if not gt(arms["F"][w], arms["M"][w])] if all(ok("F", w) and ok("M", w) for w in r3w) else None
    ratio = st.median(S["F"][w] / S["M"][w] for w in r3w) if notgt is not None else float("nan")
    r3 = "UNSCORED" if notgt is None else ("REFUTED" if (len(notgt) >= 2 or ratio > 2) else ("HOLDS" if (not notgt and 1.05 <= ratio <= 1.6) else "NOT SHOWN"))
    print(f"  R3 F > M at W 224-320, ratio 1.05-1.6: F not > M at {notgt}; median ratio {ratio:.2f} -> {r3}")
    r4w = (224, 256, 288, 320, 384)
    ge = [w for w in r4w if ok("FW", w) and ok("MW", w) and diff_ci(arms["FW"][w], arms["MW"][w])[0] >= 0]
    alllt = all(lt(arms["FW"][w], arms["MW"][w]) for w in r4w if ok("FW", w) and ok("MW", w))
    print(f"  R4 FW < MW at W 224-384: {'HOLDS' if alllt else 'REFUTED' if ge else 'NOT SHOWN'} (FW >= MW at {ge})")
    if all(ok("FWX", w) and ok("FW", w) for w in (192, 224, 288, 320, 384)):
        x_lo = lt(arms["FWX"][192], arms["FW"][192]) and lt(arms["FWX"][224], arms["FW"][224])
        x_hi = all(gt(arms["FWX"][w], arms["FW"][w]) for w in (288, 320, 384))
        ref1 = gt(arms["FWX"][192], arms["FW"][192]) or diff_ci(arms["FWX"][320], arms["FW"][320])[1] <= 0
        print(f"  X1 FWX < FW at 192, 224 ({x_lo}); FWX > FW at 288, 320, 384 ({x_hi}) -> {'REFUTED' if ref1 else 'HOLDS' if (x_lo and x_hi) else 'NOT SHOWN'}")
        x2r = s0["FWX"][320] <= 19.0 or H["FWX"]
        x2h = 21.0 <= s0["FWX"][320] <= 26.0 and not H["FWX"]
        print(f"  X2 s0,FWX(320) = {s0['FWX'][320]:.1f} ms (21-26), H(FWX) {H['FWX']} -> {'REFUTED' if x2r else 'HOLDS' if x2h else 'NOT SHOWN'}")
        outx = [w for i, w in enumerate(WS) if 256 <= w <= 384 and not (0.6 * FWX_PRED[i] <= S["FWX"][w] <= 1.6 * FWX_PRED[i])]
        print(f"  X3 FWX within x0.6-1.6 of the model at W 256-384: outside at {outx} -> {'REFUTED' if len(outx) >= 2 else 'HOLDS'}")
    else:
        print("  X1-X3: UNSCORED (an FWX or FW cell is unscoreable)")
    print(f"  H0 no arm meets H: {'HOLDS' if not any(H.values()) else 'REFUTED'}")
    # secondary: W95 against a pooled control
    pool = [r["gp"] for a in ARMS for r in arms[a].get(2048, [])]
    ctl = st.median(pool) if pool else float("nan")
    print(f"-- secondary: pooled W 2048 control = {ctl:.1f} Mbit/s (n = {len(pool)})")
    for a in ARMS:
        pts = [(w, med(arms[a][w], "gp") / ctl) for w in WS if ok(a, w)] + [(2048, 1.0)]
        print(f"  {a}: gp/ctl " + " ".join(f"{w}:{g:.3f}" for w, g in pts[:-1]) + f"  W95 = {hi.interp_point(pts, 0.95):.1f}  W98 = {hi.interp_point(pts, 0.98):.1f}")
    # decision
    print("-- decision (§4.7)")
    crit = [(a, w) for a in ARMS for w in (256, 288, 320, 384) if not ok(a, w)]
    if wit_fail & {"M", "FW"} or crit:
        print(f"  UNSCOREABLE (witness failures {sorted(wit_fail)}, unscoreable deciding cells {crit})")
    elif any(H[a] for a in ("MW", "F", "FW") if a not in wit_fail):
        print("  DECISION: INPUTS SUFFICE (H holds for " + ", ".join(a for a in ("MW", "F", "FW") if H[a]) + ")")
    elif "FWX" not in wit_fail and H["FWX"]:
        print("  DECISION: LOAD-TERM FORM")
    elif "FWX" in wit_fail:
        print("  FWX VOID: the input arms fail H; the load-term test is NEEDS-MORE-excess-witness")
    else:
        print("  DECISION: LAW BEYOND THE LOAD TERM")


if __name__ == "__main__":
    main()
