import sys, os, statistics as st
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "auto-store-identity"))
import autoid
from autoid import reread, law, waits
RAW = os.path.join(TREE, "docs", "l1-raw")
# --- A: Auto rows, variants of the F correction with drops in r_h
rows = reread.load(os.path.join(RAW, "hoff69/69b/a/diag-ld.tgz"), "diag-ld/")
print("== Auto rows: Lbar - D under each F variant (drops in r_h in all three); room; floor")
print("row            D   | F_s(hand)+drops: room Lbar-D | F_s2(tx)+drops: room Lbar-D | F_s2, no drops: Lbar-D | F_src bound margin | evsrc share assumed: all-source / none-source Lbar-D")
for (arm, seed, rep), v in sorted(rows.items()):
    if arm == "G" or "c" not in v: continue
    r = autoid.analyse(v); o = r["o"]; o2 = r["o2"]
    # variant: handoff-weighted F_s with drop-corrected p
    oa = dict(o2); oa["PLAT.F"] = r["oc"]["PLAT.F"]; oa["PLAT.room"] = o["PLAT.O"] - oa["PLAT.F"]
    pa = law.predict(oa, "PLAT")
    # variant: tx-weighted F, no drops
    ob = dict(r["oc"]); ob["PLAT.F"] = o2["PLAT.F"]; ob["PLAT.room"] = o2["PLAT.room"]
    pb = law.predict(ob, "PLAT")
    p2 = r["p_cor2"]
    # sensitivity to the drop's source share: all evictions are sources / leg source share halved
    def with_share(f):
        oc_ = dict(o2); T = r["T"]
        for i in (0, 1):
            orig = r["n"]["s"][i] / T
            ev = r["ev"][i] * f(i)
            if orig > 0: oc_[f"p{i}"] = ((orig - ev) * o[f"p{i}"] + ev) / orig
        return law.predict(oc_, "PLAT")
    pall = with_share(lambda i: 1.0); phalf = with_share(lambda i: 0.5 * (r["n"]["s"][i] / r["n"]["hand"][i] if r["n"]["hand"][i] else 0))
    print(f"{arm} {seed:>2} {rep}  D={o['PLAT.D']:.3f} | {pa['room']:6.0f} {pa['Lacc']-o['PLAT.D']:+.3f} fl={pa['floor']!s:5} | {p2['room']:6.0f} {p2['Lacc']-o['PLAT.D']:+.3f} fl={p2['floor']!s:5} | {pb['Lacc']-o['PLAT.D']:+.3f} | {o['PLAT.O']-max(r['Fsrc'],r['Fsrc_tx']):5.0f} | {pall['Lacc']-o['PLAT.D']:+.3f} / {phalf['Lacc']-o['PLAT.D']:+.3f} | Eo={p2['Eo']:.3f} mEr={p2['m']*p2['Er']:.3f} room/rh={p2['room']/p2['rh']:.3f} srcshare0={r['n']['s'][0]/r['n']['hand'][0]:.2f}")
