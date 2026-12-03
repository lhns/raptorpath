import sys, os, statistics as st
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "auto-store-identity"))
import autoid
from autoid import reread, law, waits
RAW = os.path.join(TREE, "docs", "l1-raw")
print("== the four merged c8-delay-law archives: correction (1) (coded out of F and r_h) and the full counter")
print(f"{'set':<5}{'arm':<8}{'n':>3}{'ok':>4}{'cod/s':>7}{'Fc':>6}{'room':>7}{'Fc/room':>8}{'full0/s max':>12}{'full1/s max':>12}{'rh raw':>8}{'rh cor':>8}{'res raw':>9}{'res cor':>9}{'shift':>8}{'res/D cor':>10}{'keff raw':>9}{'keff cor':>9}{'resF raw':>9}{'resF cor':>9}{'wit fail':>9}")
tot = {"rows": 0, "skipped": 0}
for lab, arc, must, ren in reread.SETS:
    rows = reread.load(os.path.join(RAW, arc), must)
    arms = {}
    for (arm, seed, rep), v in sorted(rows.items()):
        if "c" not in v: continue
        tot["rows"] += 1
        try:
            r = autoid.analyse(v)
        except Exception as e:
            tot["skipped"] += 1; arms.setdefault(ren.get(arm, arm), []).append(None); continue
        arms.setdefault(ren.get(arm, arm), []).append(r)
    for arm, L in arms.items():
        ok = [r for r in L if r is not None]
        if not ok:
            print(f"{lab:<5}{arm:<8}{len(L):>3}{0:>4}  (no [C8CONV-S] sp / field missing: correction cannot be computed)"); continue
        med = lambda f: st.median(f(r) for r in ok)
        wf = sum(1 for r in ok if not (r["w"]["sout"] == r["w"]["n"] and r["w"]["sp"] == r["w"]["n"] and r["w"]["on"] == r["w"]["n"]))
        print(f"{lab:<5}{arm:<8}{len(L):>3}{len(ok):>4}{med(lambda r: r['dcod']/r['T']):>7.0f}{med(lambda r: r['Fc']):>6.1f}{med(lambda r: r['o']['PLAT.room']):>7.0f}{med(lambda r: r['Fc']/r['o']['PLAT.room']):>8.2f}"
              f"{max(r['ev'][0] for r in ok):>12.1f}{max(r['ev'][1] for r in ok):>12.1f}{med(lambda r: r['p_raw']['rh']):>8.1f}{med(lambda r: r['p_cor']['rh']):>8.1f}"
              f"{med(lambda r: r['p_raw']['D']-r['p_raw']['Dlaw']):>+9.3f}{med(lambda r: r['p_cor']['D']-r['p_cor']['Dlaw']):>+9.3f}{med(lambda r: r['p_raw']['Dlaw']-r['p_cor']['Dlaw']):>+8.3f}{med(lambda r: (r['p_cor']['D']-r['p_cor']['Dlaw'])/r['p_cor']['D']):>+10.3f}"
              f"{med(lambda r: (r['p_raw']['D']-r['p_raw']['A'])/(r['p_raw']['room']/r['p_raw']['rh'])):>9.3f}{med(lambda r: (r['p_cor']['D']-r['p_cor']['A'])/(r['p_cor']['room']/r['p_cor']['rh'])):>9.3f}"
              f"{med(lambda r: r['p_raw']['D']-r['p_raw']['Dfire']):>+9.3f}{med(lambda r: r['p_cor']['D']-r['p_cor']['Dfire']):>+9.3f}{wf:>9}")
print(tot)
