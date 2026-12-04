#!/usr/bin/env python3
"""Host pre-score of plan 70's clauses on stored VM rows (reg-c8-store-place.md section 6), before any session.

usage (repo root): python3 -I docs/derivations/reg-c8-store-place/prescore.py > docs/derivations/reg-c8-store-place/prescore.out
Part A: the baseline-arm clauses of full-store-holes.md section 4a, read from plan 54b's c8 rows with
bbrrs-c8-delay/waits.py (the same readout as full-store-holes/vm_read.py), arm medians.
Part B: the clauses that stored rows can reach, all at T = 0.15 (no stored row ran another temperature): W98(0.15)
from store-coupling/coupling.out, and the per-arm share clause from store-coupling/queueterm.out (column P_lb, the
queue term at its lower bound with sum cwnd: these eras log no scw=), on the arms whose W is on part B's grid.
"""
import os
import re
import statistics as st
import sys
import tarfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "bbrrs-c8-delay"))
import waits  # noqa: E402

S54B = os.path.join(ROOT, "docs", "l1-raw", "s54", "rep54b-diag-ld.tgz")
QT = os.path.join(HERE, "..", "store-coupling", "queueterm.out")
CP = os.path.join(HERE, "..", "store-coupling", "coupling.out")
B_GRID = (192, 256, 320, 384, 448, 512, 640, 768, 2048)


def arms_54b():
    rows = waits.load(S54B, "c8-100")
    gp = {}
    with tarfile.open(S54B) as tf:
        for m in tf.getmembers():
            n = waits.NAME.search(m.name)
            if n and n[1] == "c8-100" and n[6] == "drv":
                g = re.search(r'"mean_mbps":([\d.]+)', tf.extractfile(m).read().decode("utf-8", "replace"))
                if g:
                    gp[(n[2], n[3], int(n[4]))] = float(g[1])
    out = {}
    for k, v in sorted(rows.items()):
        if "c" in v:
            o = waits.row_readout(v)
            o["gp"] = gp.get(k)
            out.setdefault(k[0], []).append(o)
    return out


def med(os_, c):
    v = [o[c] for o in os_ if o.get(c) is not None]
    return st.median(v) if v else None


def verdict(ok):
    return "PASS" if ok else "FAIL"


def main():
    a = arms_54b()
    d2048, d1024 = med(a["B2048"], "D") / 1000, med(a["B1024"], "D") / 1000
    g = med(a["B1024"], "gp") / med(a["B2048"], "gp")
    k = med([o for o in a["B2048"] if (o.get("room_rt") or 0) > 300], "kappa")
    print("PART A: full-store-holes.md section 4a's baseline clauses on plan 54b's c8 rows (n = 6 per arm)")
    print(f"  A-C1 B2048 D in 3.7-4.9 s:                 {d2048:.2f} s  {verdict(3.7 <= d2048 <= 4.9)}")
    print(f"  A-C2 B1024 D in 0.75-1.0 s:                {d1024:.2f} s  {verdict(0.75 <= d1024 <= 1.0)}")
    print(f"  A-C3 B1024 / B2048 goodput in 1.05-1.11:   {g:.3f}  {verdict(1.05 <= g <= 1.11)}")
    print(f"  A-C4 B2048 kappa in 1.05-1.30 (room > 300): {k:.2f}  {verdict(1.05 <= k <= 1.30)}")
    print(f"  inputs: B2048 F_rt {med(a['B2048'], 'F_rt'):.0f}, room {med(a['B2048'], 'room_rt'):.0f}; "
          f"r_src {med(a['B2048'], 'r_src'):.0f}/s, p {med(a['B2048'], 'p_loss'):.3f}")
    print()
    w98 = float(re.search(r"c8-100\s+W95 =\s*[\d.]+\s+W98 =\s*([\d.]+)", open(CP, encoding="utf-8").read())[1])
    print("PART B: the clauses stored rows reach, all at T = 0.15")
    print(f"  B-C1 W98(0.15) = {w98:.1f} (store-coupling.md section 4: '414 (as stored)'; the bands for 0.075 and 0.30 are scaled from it)")
    print("  B-C2 share clause, pred(P_lb) / meas in 0.6-1.5 on arms with measured share >= 0.01, W on part B's grid:")
    fails = []
    for line in open(QT, encoding="utf-8"):
        m = re.match(r"(\S+) (\S+) W=(\d+) n=(\d+) \| ([\d.]+) \| [\d.]+ \([\d.]+\) \| ([\d.]+) \(([\d.]+)\)", line)
        if not m or int(m[3]) not in B_GRID:
            continue
        meas, ratio = float(m[5]), float(m[7])
        if meas < 0.01:
            print(f"    {m[1]:5s} {m[2]:6s} W {m[3]:>5s}: meas {meas:.4f} < 0.01, not scored")
            continue
        ok = 0.6 <= ratio <= 1.5
        if not ok:
            fails.append(f"{m[1]} {m[2]} W{m[3]}")
        print(f"    {m[1]:5s} {m[2]:6s} W {m[3]:>5s}: meas {meas:.4f} pred/meas {ratio:.2f}  {verdict(ok)}")
    print(f"  share clause failures on the grid: {len(fails)} ({', '.join(fails) or 'none'})")
    below = [f for f in fails if int(f.rsplit('W', 1)[1]) <= 512]
    print(f"  of which at W <= 512 (below the flat edge): {len(below)} ({', '.join(below) or 'none'})")


if __name__ == "__main__":
    main()
