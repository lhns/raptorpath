"""Research 32 (1): the stored Auto sweep rows (section 28) re-read with below-grid rows VOIDED, not clamped, and U(0.5) of each arm paired
against aN; the model's own rate at Auto (section 22's P rows: [PRICE] r_u and the realised r_sent) placed among the arms; and the
difference between the model's neighbouring arms against the spread over seeds.
usage: python -I reread_voided.py <section 28 dump> <section 22 dump> <docs/derivations/realtime-goodput-098 dir>"""
import glob, math, os, re, statistics as st, sys
sys.path.insert(0, sys.argv[3]); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import autosweep_read as A   # the section 28 reader's row(): r_sent from [DEBT], io, x, dcurve

def main():
    rows = {}
    for p in glob.glob(os.path.join(sys.argv[1], "*.log")):
        n = A.NAME.search(os.path.basename(p))
        if n:
            rows[(int(n.group(1)), n.group(2), n.group(3))] = A.row(p)
    for run in (2, 8):
        print(f"== Auto run {run} (U(0.5) against aN, paired; rows with r_sent below the dcurve grid's 0.02 VOID)")
        arms = sorted({k[1] for k in rows if k[0] == run and k[1] != "aN"})
        per = {}
        for arm in arms:
            us, rs = [], []
            for sd in ("42", "7", "1"):
                v, u = rows.get((run, arm, sd)), rows.get((run, "aN", sd))
                if not v or not u:
                    continue
                if v["r"] < 0.02:
                    continue
                us.append(math.log(v["x"] / u["x"]) - 0.5 * math.log(v["io"] / u["io"])); rs.append(v["r"])
            if us:
                per[arm] = (st.median(rs), us)
                print(f"   {arm}: r_sent {st.median(rs):.4f}  U {st.median(us):+.4f} [{min(us):+.4f}, {max(us):+.4f}]  n={len(us)}")
            else:
                print(f"   {arm}: VOID (r_sent below the grid in every seed)")
        best = max(per, key=lambda a: st.median(per[a][1]))
        print(f"   best measured arm {best} (r_sent {per[best][0]:.4f})")
        # the model's rate: section 22 P rows of the same run
        ps = []
        for p in glob.glob(os.path.join(sys.argv[2], f"au_b{run}_P-*.log")):
            pr, debt = [], None
            for ln in open(p, encoding="utf-8", errors="replace"):
                if "[PRICE]" in ln:
                    m = re.search(r" r_u=([0-9.]+)", ln); t = re.search(r"t=([0-9.]+)s", ln)
                    if m and t and float(t.group(1)) >= 2.0:
                        pr.append(float(m.group(1)))
            if pr:
                ps.append(st.median(pr))
        if ps:
            print(f"   model r_U (provisioned) median {st.median(ps):.4f}; sent at the dead-zone map ~{st.median(ps) * 0.75:.3f} (section 22 P realised 0.060 / 0.026 at runs 2 / 8)")
        # neighbours: per-seed difference between the two arms bracketing the model's sent rate
        order = sorted(per, key=lambda a: per[a][0])
        for a, b in zip(order, order[1:]):
            d = [y - x for x, y in zip(per[a][1], per[b][1])]
            print(f"   {b} - {a}: per-seed U difference {[round(x, 4) for x in d]}")

if __name__ == "__main__":
    main()
