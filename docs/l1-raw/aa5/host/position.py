import sys, statistics as S
T, LD = sys.argv[1], sys.argv[2]
sys.path.insert(0, T)
import offbulk_rows as rw
rows = rw.load_rows(LD)
for cell in ("c8-100", "c2-100"):
    print("==", cell)
    cr = [(i, r) for i, r in enumerate(rows) if r["cell"] == cell]
    bypos = {}
    for g in range(12):
        grp = cr[3*g:3*g+3]
        line = []
        for p, (i, r) in enumerate(grp):
            gp = rw.clause_value(r, "goodput")
            bypos.setdefault((r["arm"], p), []).append(gp)
            bypos.setdefault(("pos", p), []).append(gp)
            line.append(f"{r['arm']}:{gp:.3f}:{r.get('twin_share') if r.get('twin_share') is None else round(r['twin_share'],3)}")
        print(g, grp[0][1]["seed"], grp[0][1]["rep"], " ".join(line))
    for k in sorted(bypos, key=str):
        print(k, f"median={S.median(bypos[k]):.3f} n={len(bypos[k])}")
    for arm in "BCP":
        v = [rw.clause_value(r, "goodput") for i, r in cr if r["arm"] == arm]
        print(arm, "median", round(S.median(v),3), "first6", round(S.median(v[:6]),3), "last6", round(S.median(v[6:]),3))
