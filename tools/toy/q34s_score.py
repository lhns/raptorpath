"""Q34 / model-fix-drain-backlog (three-knobs-revision4.md 15.17.2): a fixed-delta sweep of the CL-long drain across the predicted break-even, receivers matched (RH0).

    Q34_OUT=<store> python q34s_score.py [--workers N] [--law existing|r9]

Each delta is its own cell (CL-long's link, load and outage at that delta).  The builds B'', R7', R8 (or, with --law r9, the R9 build of 15.17.3) at T = 2
and T = 0.4 are scored against the no-queue arm with the builds' receiver (RH, H = 0), on seeds 60-62, by U_N and by 7.4's p95 form with losses at T.
Results are appended to results-q34.md (Q34_RESULTS overrides).
"""
import argparse
import dataclasses
import math
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q34_score as Q  # noqa: E402
import q34m_score as QM  # noqa: E402

DELTAS = (0.02, 0.05, 0.1, 0.2, 0.5, 2.0)
DELTAS_R9 = DELTAS + (20.0, 50.0)          # 15.17.4: R9 also at the two high-price drains of 15.16
SEEDS = (60, 61, 62)
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34s"))


def cell_of(d):
    return "CL-long-d%g" % d


def jobs(law="existing"):
    import confirm_r8 as R8
    out = []
    for d in (DELTAS if law == "existing" else DELTAS_R9):
        cell = cell_of(d)
        R8._cell(cell, "CL-long", d)
        R8.DELTA[cell] = d
        out.append((cell, "rt", None, "RH0", R8.rt_rows(cell)[0]))
        for T, key in ((2.0, R8.T2), (0.4, R8.T04)):
            if law == "existing":
                for lw in Q.LAWS:
                    out.append((cell, lw, T, "RH0", R8.bjob(cell, key, lw, 3)))
            else:                                  # B'' beside R9 on the same seeds: at the sweep's deltas it must reproduce SWEEP's printed values (identity)
                out.append((cell, "B''", T, "RH0", R8.bjob(cell, key, "B''", 3)))
                out.append((cell, "R9", T, "RH0", R8.bjob(cell, key, "R7'", 3, dict(wait_limit_form="rev9", r9_gauge=False), "R9")))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--law", default="existing", choices=("existing", "r9"))
    a = ap.parse_args(argv)
    QM.JOBS = jobs(a.law)
    QM.OUT = OUT
    part = "SWEEP" if a.law == "existing" else "SWEEP-R9"
    t0 = time.time()
    tasks = [(k, s, part) for k in range(len(QM.JOBS)) for s in SEEDS]
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(QM.run_one, tasks, chunksize=1)
    laws = Q.LAWS if a.law == "existing" else ("B''", "R9")
    L = ["\n### %s (15.17.2%s; receivers RH0 on both sides; seeds 60-62)\n" % (part, "" if a.law == "existing" else ", the R9 build"),
         "| delta | T | build | dU_N per seed | word | p95 form (lost at T) per seed | witness: onset_t / y_max / w_min_over_c / x_peak / dequeue expiries (per seed) |", "|---|---|---|---|---|---|---|"]
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs}
    for d in (DELTAS if a.law == "existing" else DELTAS_R9):
        cell = cell_of(d)
        for T in Q.TS:
            for lw in laws:
                du, dp, wt = [], [], []
                for s in SEEDS:
                    b, ar = by[(cell, lw, T, s)], by[(cell, "rt", None, s)]
                    du.append(QM.U(b, T) - QM.U(ar, T)); dp.append(QM.P95(b, T) - QM.P95(ar, T))
                    g = b["gauges"]
                    wt.append("%s / %s / %s / %s / shed %s" % (QM.QN.fmt(g["onset_t"] if g.get("y1_t") is None else g["y1_t"]), QM.QN.fmt(g["y_max"]), QM.QN.fmt(g["w_min_over_c"], "%.4f"), QM.QN.fmt(g["x_peak"], "%.3f"),
                                                            QM.QN.fmt(g["deq_expired"], "%d")))
                w = "worse" if all(x < 0 for x in du) else "better" if all(x > 0 for x in du) else "mixed"
                L.append("| %g | %g | %s | %s | %s | %s | %s |" % (d, T, lw, ", ".join("%+.4f" % x for x in du), w, ", ".join("%+.3f" % x for x in dp), "; ".join(wt)))
    L.append("\n(%s: %d runs, %.0f s wall at %d workers)\n" % (part, len(tasks), time.time() - t0, a.workers))
    with open(Q.RESULTS, "a", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
