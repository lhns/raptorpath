import sys, os, math, statistics as st, pickle
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "c8-delay-law"))
import reread, law, waits
RAW = os.path.join(TREE, "docs", "l1-raw")
# ---- (4) 69c1 G3 and 70a: waits.row_readout's own kappa/room_rt, and the same with F counted once
print("== (4) scored readouts under F counted once (ratio Fb/F taken from reread's SRC window of the same row)")
for lab, arc, must in (("69c1", "bbrrs69c/69c1/g3/diag-ld.tgz", "diag-ld/"), ("70a", "s70/run70a.tgz", "rep70a/diag-ld/")):
    rows = reread.load(os.path.join(RAW, arc), must)
    per = {}
    for (arm, seed, rep), v in sorted(rows.items()):
        if "c" not in v: continue
        w = waits.row_readout(v); o = reread.row(v)
        ratio = o["SRC.Fb"] / o["SRC.F"]
        F1 = w["F_rt"] / ratio
        room1 = w["Csrc"] - F1
        rp = w["r_src"] * w["p_loss"] if w.get("r_src") else None
        # waits: D_rt = room_rt/(rate*p_loss) with rate over src window
        rate_p = w["room_rt"] / (w["D_rt"] / 1e3)
        k1 = (w["D_src"] / 1e3) / (room1 / rate_p)
        per.setdefault(arm, []).append(dict(k=w["kappa"], k1=k1, room=w["room_rt"], room1=room1, gap=w["succ_open"] - w["room_rt"] if w.get("succ_open") else None,
                                            gap1=w["succ_open"] - room1 if w.get("succ_open") else None, ratio=ratio))
    for arm, L in per.items():
        ks = [x["k"] for x in L if x["k"] is not None]; k1 = [x["k1"] for x in L]
        g = [x["gap"] for x in L if x["gap"] is not None]; g1 = [x["gap1"] for x in L if x["gap1"] is not None]
        k300 = [x["k"] for x in L if x["room"] > 300 and x["k"] is not None]; k1300 = [x["k1"] for x in L if x["room1"] > 300]
        print(f"{lab} {arm:<7} n={len(L):2d} kappa as scored {min(ks):.3f}..{max(ks):.3f} med {st.median(ks):.3f} | once {min(k1):.3f}..{max(k1):.3f} med {st.median(k1):.3f} in[1.05,1.30]: {sum(1 for x in k1 if 1.05<=x<=1.30)}/{len(k1)}"
              f" | room>300 rows: scored med {st.median(k300) if k300 else float('nan'):.3f} (n={len(k300)}) once med {st.median(k1300) if k1300 else float('nan'):.3f} (n={len(k1300)})"
              f" | open-room scored {min(g):.0f}..{max(g):.0f} once {min(g1):.0f}..{max(g1):.0f} | med room {st.median(x['room'] for x in L):.0f} -> {st.median(x['room1'] for x in L):.0f}")
