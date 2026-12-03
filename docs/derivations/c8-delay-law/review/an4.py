import sys, os, statistics as st
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "c8-delay-law"))
import reread, law, waits
rows = reread.load(os.path.join(TREE, "docs/l1-raw/hoff69/69b/a/diag-ld.tgz"), "diag-ld/")
for (arm, seed, rep), v in sorted(rows.items()):
    if arm == "G" or "c" not in v: continue
    o = reread.row(v); p = law.predict(o, "PLAT")
    print(arm, seed, rep, "D=%.2f C=%.0f O=%.0f pin=%.2f r_src=%.0f r0+r1=%.0f retx=%.0f on=%.0f F=%.0f FW=%.0f E0=%.3f E1=%.3f W0=%.3f W1=%.3f B0=%.0f B1=%.0f rh=%.0f fire_age=%s Dlaw=%.2f floor=%s Dfire=%.2f Dfire0=%.2f tend=%.0f" % (
        o["PLAT.D"], o["PLAT.C"], o["PLAT.O"], o["PLAT.pin"], o["PLAT.r"], o["PLAT.r0"]+o["PLAT.r1"], o["PLAT.retx"], o["PLAT.on0"]+o["PLAT.on1"], o["PLAT.F"], o["PLAT.FW"], o["PLAT.E0"], o["PLAT.E1"], o["PLAT.W0"], o["PLAT.W1"], o["PLAT.B0"], o["PLAT.B1"], p["rh"], o.get("PLAT.fire_age"), p["Dlaw"], p["floor"], p["Dfire"], p["Dfire0"], o["tend"]))
