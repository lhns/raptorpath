import sys, os, math, statistics as st, tarfile, io
TREE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
sys.path.insert(0, os.path.join(TREE, "docs", "derivations", "c8-delay-law"))
import reread, law, waits
RAW = os.path.join(TREE, "docs", "l1-raw")
SETS = [("69bK", "hoff69/69b/k/diag-ld.tgz"), ("69bA", "hoff69/69b/a/diag-ld.tgz"), ("69aG1", "hoff69/69a/g1/diag-ld.tgz"), ("69aG2", "hoff69/69a/g2/diag-ld.tgz"), ("68", "hoff68/rep68/diag-ld")]
print("out-of-sample: law.py/reread.py unchanged, PLAT window; arm medians")
print(f"{'set':<6}{'arm':<6}{'n':>3}{'D':>8}{'C':>7}{'F':>7}{'room':>7}{'room/rh':>8}{'rh':>6}{'Dlaw':>8}{'res':>8}{'res/D':>7}{'keff':>7}{'Dfire':>8}{'resF':>8}{'resF0':>8}{'plat':>6}{'pin':>6}{'sack':>6}{'m':>6}{'Fb/F':>7}{'E0':>7}{'E1':>7}{'FW0/qc':>7}{'FW1/qc':>7}")
allp = []
for lab, arc in SETS:
    path = os.path.join(RAW, arc)
    if os.path.isdir(path):
        rows = waits.load(path, "c8-100")
    else:
        rows = reread.load(path, "diag-ld/")
    arms = {}
    for (arm, seed, rep), v in sorted(rows.items()):
        if "c" not in v: continue
        try:
            o = reread.row(v)
        except Exception as e:
            print("ERR", lab, arm, seed, rep, repr(e)[:100]); continue
        if o.get("PLAT.D") is None or o.get("p0") is None or o.get("PLAT.retx") is None:
            print("SKIP", lab, arm, seed, rep, "no PLAT/TRUTH/retx"); continue
        try:
            p = law.predict(o, "PLAT")
        except Exception as e:
            print("ERRP", lab, arm, seed, rep, repr(e)[:100]); continue
        arms.setdefault(arm, []).append((o, p)); allp.append((lab, arm, o, p))
    for arm, L in arms.items():
        med = lambda f: st.median([f(o, p) for o, p in L if f(o, p) is not None])
        print(f"{lab:<6}{arm:<6}{len(L):>3}{med(lambda o,p:p['D']):>8.3f}{med(lambda o,p:o['PLAT.C']):>7.0f}{med(lambda o,p:o['PLAT.F']):>7.0f}{med(lambda o,p:p['room']):>7.0f}{med(lambda o,p:p['room']/p['rh']):>8.3f}{med(lambda o,p:p['rh']):>6.0f}"
              f"{med(lambda o,p:p['Dlaw']):>8.3f}{med(lambda o,p:p['D']-p['Dlaw']):>+8.3f}{med(lambda o,p:(p['D']-p['Dlaw'])/p['D']):>+7.2f}{med(lambda o,p:(p['D']-p['A'])/(p['room']/p['rh'])):>7.3f}"
              f"{med(lambda o,p:p['Dfire']):>8.3f}{med(lambda o,p:p['D']-p['Dfire'] if p['Dfire'] is not None else None):>+8.3f}{med(lambda o,p:p['D']-p['Dfire0'] if p['Dfire0'] is not None else None):>+8.3f}"
              f"{sum(1 for o,p in L if p['plat']):>3}/{len(L):<2}{med(lambda o,p:o['PLAT.pin']):>6.2f}{med(lambda o,p:p['sack']):>6.2f}{med(lambda o,p:p['m']):>6.2f}{med(lambda o,p:o['PLAT.Fb']/o['PLAT.F']):>7.3f}{med(lambda o,p:o['PLAT.E0']):>7.3f}{med(lambda o,p:o['PLAT.E1']):>7.3f}"
              f"{med(lambda o,p:o['PLAT.FW0']/o['PLAT.qcw0'] if o.get('PLAT.qcw0') else None) if any(o.get('PLAT.qcw0') for o,p in L) else float('nan'):>7.2f}{med(lambda o,p:o['PLAT.FW1']/o['PLAT.qcw1'] if o.get('PLAT.qcw1') else None) if any(o.get('PLAT.qcw1') for o,p in L) else float('nan'):>7.2f}")
