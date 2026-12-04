import sys, os, math, statistics as st, pickle
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "c8-delay-law"))
import reread, law
res = reread.all_rows()
P = {k: law.predict(o, "PLAT") for k, o in res.items()}
S = {k: law.predict(o, "SRC") for k, o in res.items()}
def ols(xs, ys):
    n = len(xs); mx, my = sum(xs)/n, sum(ys)/n
    sxx = sum((x-mx)**2 for x in xs); sxy = sum((x-mx)*(y-my) for x, y in zip(xs, ys))
    b = sxy/sxx; a = my - b*mx
    r = [y - a - b*x for x, y in zip(xs, ys)]
    se = math.sqrt(sum(e*e for e in r)/(n-2)/sxx) if n > 2 else float('nan')
    return a, b, se, n
main_big = ["P1536","P2048","B2048","B69","Z69"]; rp_big = ["RP1024","RP1536","RP2048","R69"]
print("== (1) per-row OLS, D on room/r_h (PLAT), big-room arms")
for name, arms, onp in (("main", main_big, False), ("RP", rp_big, False), ("main on-plateau", main_big, True), ("RP on-plateau", rp_big, True), ("70a main only", ["P1536","P2048"], False), ("70a RP only", ["RP1024","RP1536","RP2048"], False), ("70a main+P1024", ["P1024","P1536","P2048"], False)):
    rows = [p for k, p in P.items() if p and k[1] in arms and (p["plat"] or not onp)]
    xs = [p["room"]/p["rh"] for p in rows]; ys = [p["D"] for p in rows]
    a, b, se, n = ols(xs, ys)
    ys2 = [p["D"] - p["A"] for p in rows]   # D minus law's additive term (A = Dlaw - room/rh)
    a2, b2, se2, _ = ols(xs, ys2)
    print(f"{name:<18} n={n:3d} free: slope={b:.3f}+-{se:.3f} icpt={a:+.3f} | (D-A_law) on room/rh: slope={b2:.3f}+-{se2:.3f} icpt={a2:+.3f} | ratio-through-origin med={(st.median((p['D']-p['A'])/(p['room']/p['rh']) for p in rows)):.3f}")
print("\n== per-arm: kappa_eff=(D-A_law)/(room/rh); A_law; A_meas=D-room/rh; res; res/A_law; retry realised=res0/(res0-res_fire); dF seqs; credit=rh*(Eo+m*Er); m; ramp=rh*dD/dt/rh")
arms = {}
for k, p in P.items():
    if p: arms.setdefault(k[1], []).append((k, p))
for arm, lst in arms.items():
    ps = [p for _, p in lst]
    med = lambda f: st.median([f(p) for p in ps if f(p) is not None])
    def ramp(k):
        o = res[k]; d = o["PLAT.dfrac"]*o["PLAT.D"]; half = (o["PLAT.t1"]-o["PLAT.t0"])/2
        return d/half  # s/s
    rmp = st.median(ramp(k) for k, _ in lst)
    print(f"{arm:<7} n={len(ps):2d} D={med(lambda p:p['D']):.3f} room/rh={med(lambda p:p['room']/p['rh']):.3f} keff={med(lambda p:(p['D']-p['A'])/(p['room']/p['rh'])):.3f} A_law={med(lambda p:p['A']):.3f} A_meas={med(lambda p:p['D']-p['room']/p['rh']):.3f} res={med(lambda p:p['D']-p['Dlaw']):+.3f} res/A={med(lambda p:(p['D']-p['Dlaw'])/p['A']):+.2f} "
          f"real={med(lambda p:(p['D']-p['Dfire0'])/((p['D']-p['Dfire0'])-(p['D']-p['Dfire'])) if p['Dfire'] is not None and p['Dfire']!=p['Dfire0'] else None):+.2f} dF={med(lambda p:p['dF']):+.0f} credit={med(lambda p:p['rh']*(p['Eo']+p['m']*p['Er'])):.0f} m={med(lambda p:p['m']):.3f} 1/(1-pr)={med(lambda p:1/(1-p['pr'])):.3f} ramp={rmp:+.3f}s/s rp/rh={med(lambda p:p['rp']/p['rh']):.3f} D-fire_m={med(lambda p:p['D']-p['fa_m']):.3f} Er={med(lambda p:p['Er']):.3f}")
print("\n== (4) 70a A6 under F counted once (SRC window, room=C-F, r*p as scored) vs biased")
for arm in ["P2048","P1536","P1024","RP2048","RP1536","RP1024"]:
    rows = [(k, res[k], S[k]) for k in res if k[0]=="70a" and k[1]==arm]
    kb = [o["SRC.D"]/(o["SRC.roomb"]/s["rp"]) for k,o,s in rows if o["SRC.roomb"]>300]
    ku = [o["SRC.D"]/(o["SRC.roomC"]/s["rp"]) for k,o,s in rows if o["SRC.roomC"]>300]
    print(arm, "biased: med room_b=%.0f n(room>300)=%d kappa=%s" % (st.median(o["SRC.roomb"] for _,o,_ in rows), len(kb), f"{st.median(kb):.3f}" if kb else "-"),
          "| once: med room=%.0f n=%d kappa=%s" % (st.median(o["SRC.roomC"] for _,o,_ in rows), len(ku), f"{st.median(ku):.3f}" if ku else "-"),
          "| Fb=%.0f F=%.0f Fb/F=%.4f" % (st.median(o["SRC.Fb"] for _,o,_ in rows), st.median(o["SRC.F"] for _,o,_ in rows), st.median(o["SRC.Fb"]/o["SRC.F"] for _,o,_ in rows)),
          "per-row once:", " ".join(f"{o['SRC.D']/(o['SRC.roomC']/s['rp']):.2f}" for k,o,s in rows))
print("\nFb/F all rows PLAT: min %.4f max %.4f ; SRC: min %.4f max %.4f" % (min(o["PLAT.Fb"]/o["PLAT.F"] for o in res.values() if o.get("PLAT.F")), max(o["PLAT.Fb"]/o["PLAT.F"] for o in res.values() if o.get("PLAT.F")), min(o["SRC.Fb"]/o["SRC.F"] for o in res.values() if o.get("SRC.F")), max(o["SRC.Fb"]/o["SRC.F"] for o in res.values() if o.get("SRC.F"))))
