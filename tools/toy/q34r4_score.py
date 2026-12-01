"""15.17.6, step 4: the registered cells where the gauge-first pass (GAUGE-R9) shows R9 departing from R7' -- CL, CL-long, CLw-long at delta 50 and the
CL-long biased rows -- re-run with R9 beside R7' against today's Realtime (both arms), each row with its registered receiver, under the outage cells' registered
readouts (whole-run delivered, on time within 0.4 s, recovery; confirm3e) plus U_N.  Seeds 0-2, the registered B-row seeds.

    Q34_OUT=<store> python q34r4_score.py [--workers N]
"""
import argparse
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q34_score as Q  # noqa: E402
import q34m_score as QM  # noqa: E402

CELLS = ("CL", "CL-long", "CLw-long")
BIAS = (0.02, 0.108)
SEEDS = (0, 1, 2)
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34r4"))
QM.RECV["nat"] = {}                       # each row's registered receiver (the builds RH, H = 0; today's Realtime R0e, H = inf)


def jobs():
    import confirm_r8 as R8
    for c in CELLS:
        R8.DELTA.setdefault(c, 50.0)
    out = []
    for cell in CELLS:
        rt, rteq = R8.rt_rows(cell)
        out += [(cell, "rt", None, "nat", rt), (cell, "rteq", None, "nat", rteq)]
        for T, key in ((2.0, R8.T2), (0.4, R8.T04)):
            out.append((cell, "R7'", T, "nat", R8.bjob(cell, key, "R7'", 3)))
            out.append((cell, "R9", T, "nat", R8.bjob(cell, key, "R7'", 3, dict(wait_limit_form="rev9"), "R9")))
    for b in BIAS:
        for lw, ex in (("R7'", {}), ("R9", dict(wait_limit_form="rev9"))):
            out.append(("CL-long", "%s-b%g" % (lw, b), 2.0, "nat", R8.bjob("CL-long", R8.T2, "R7'", 3, dict(ex, dhat_bias=b), "%s-b%g" % (lw, b))))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    QM.JOBS, QM.OUT = jobs(), OUT
    t0 = time.time()
    tasks = [(k, s, "STEP4") for k in range(len(QM.JOBS)) for s in SEEDS]
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(QM.run_one, tasks, chunksize=1)
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs}
    f = QM.QN.fmt
    L = ["\n### STEP4 (15.17.6; registered receivers; seeds 0-2): R9 and R7' against today's Realtime (no-queue arm) on the outage cells' readouts\n",
         "| cell | T | row | delivered per seed | on time (0.4 s) per seed | recovery (s) per seed | dU_N vs arm per seed | dequeue expiries | R9 drain onset / y_max |",
         "|---|---|---|---|---|---|---|---|---|"]
    for (cell, label, T, s0) in sorted({(k[0], k[1], k[2], 0) for k in by}, key=lambda k: (k[0], str(k[2]), k[1])):
        rs = [by[(cell, label, T, s)] for s in SEEDS]
        ars = [by[(cell, "rt", None, s)] for s in SEEDS]
        du = "-" if T is None else ", ".join("%+.3f" % (QM.U(r, T) - QM.U(ar, T)) for r, ar in zip(rs, ars))
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cell, "-" if T is None else "%g" % T, label, ", ".join("%.4f" % r["delivered"] for r in rs), ", ".join("%.4f" % r["on_time"] for r in rs),
            ", ".join(f(r["recovery"], "%.2f") for r in rs), du, ", ".join(f(r["gauges"]["deq_expired"], "%d") for r in rs),
            ", ".join("%s / %s" % (f(r["gauges"].get("y1_t")), f(r["gauges"]["y_max"])) for r in rs)))
    L.append("\n(STEP4: %d runs, %.0f s wall at %d workers)\n" % (len(tasks), time.time() - t0, a.workers))
    with open(Q.RESULTS, "a", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print("STEP4 done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
