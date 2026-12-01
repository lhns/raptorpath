"""15.18: the derived horizons (min, summed over Gott) with band a and band c+, beside R7' and R9, in the CL-long drain delta sweep and in OVD, an overload
that starts after rate evidence exists.  Receivers matched (RH, H = 0, on both sides); fresh seeds 70-72.

    Q34_OUT=<store> python q34v_score.py [--workers N]
"""
import argparse
import math
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q34_score as Q  # noqa: E402
import q34m_score as QM  # noqa: E402

DELTAS = (0.02, 0.05, 0.1, 0.2, 0.5, 2.0, 20.0, 50.0)
OVD_DELTAS = (0.05, 50.0)
OVD_KW = dict(rate2=13000.0, rate2_t=4.5, n_total=246500)        # 10 000/s to 4.5 s (mid-drain at T = 2, the drain's end at T = 0.4), then 13 000/s to 20 s
SEEDS = (70, 71, 72)
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34v"))
LAWS = {"R7'": None, "R9": "rev9", "MIN-c": "rev10min_c", "MIN-a": "rev10min_a", "SUM-a": "rev10sum_a"}


def jobs():
    import confirm_r8 as R8
    out = []
    for kind, ds in (("drain", DELTAS), ("OVD", OVD_DELTAS)):
        for d in ds:
            cell = ("CL-long-d%g" if kind == "drain" else "OVD-d%g") % d
            R8._cell(cell, "CL-long", d)
            R8.DELTA[cell] = d
            ex = {} if kind == "drain" else dict(OVD_KW)
            out.append((cell, "rt", None, "RH0", R8.rt_rows(cell, ex)[0]))
            for T, key in ((2.0, R8.T2), (0.4, R8.T04)):
                for lw, form in LAWS.items():
                    kw = dict(ex, **({} if form is None else dict(wait_limit_form=form)))
                    out.append((cell, lw, T, "RH0", R8.bjob(cell, key, "R7'", 3, kw, lw)))
    return out


def lit(r, T):
    """Section 7.4's literal score of a row: ln g - delta ln lat_p95, g the delivered share, the p95 over delivered units."""
    return math.log(r["n_del"] / r["N"]) - r["delta"] * math.log(r["p95_del"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    QM.JOBS, QM.OUT = jobs(), OUT
    t0 = time.time()
    tasks = [(k, s, "V") for k in range(len(QM.JOBS)) for s in SEEDS]
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(QM.run_one, tasks, chunksize=1)
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs}
    f = QM.QN.fmt
    cells = sorted({k[0] for k in by}, key=lambda c: (c.startswith("OVD"), float(c.split("-d")[1])))
    L = ["\n### V (15.18; receivers RH0 on both sides; seeds 70-72): R7', R9 and the derived horizons\n",
         "| cell | T | build | delivered | on time (0.4 s) | recovery (s) | dU_N vs arm | 7.4 literal dU vs arm | 7.4 p95 lost-at-T dU | dequeue expiries | drain/overload onset / y_max | he bind / y<=1 / dequeues |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cell in cells:
        ars = [by[(cell, "rt", None, s)] for s in SEEDS]
        L.append("| %s | - | arm | %s | %s | %s | - | - | - | - | - | - |" % (cell, ", ".join("%.4f" % r["delivered"] for r in ars), ", ".join("%.4f" % r["on_time"] for r in ars),
                                                                   ", ".join(f(r["recovery"], "%.2f") for r in ars)))
        for T in Q.TS:
            for lw in LAWS:
                rs = [by[(cell, lw, T, s)] for s in SEEDS]
                g = [r["gauges"] for r in rs]
                L.append("| %s | %g | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    cell, T, lw, ", ".join("%.4f" % r["delivered"] for r in rs), ", ".join("%.4f" % r["on_time"] for r in rs), ", ".join(f(r["recovery"], "%.2f") for r in rs),
                    ", ".join("%+.3f" % (QM.U(r, T) - QM.U(ar, T)) for r, ar in zip(rs, ars)),
                    ", ".join("%+.3f" % (lit(r, T) - lit(ar, T)) for r, ar in zip(rs, ars)),
                    ", ".join("%+.3f" % (QM.P95(r, T) - QM.P95(ar, T)) for r, ar in zip(rs, ars)),
                    ", ".join(f(x["deq_expired"], "%d") for x in g),
                    ", ".join("%s / %s" % (f(x.get("y1_t") if x.get("y1_t") is not None else x["onset_t"]), f(x["y_max"])) for x in g),
                    ", ".join("%s / %s / %s" % (f(x.get("he_bind_n"), "%d"), f(x.get("y_le1_n"), "%d"), f(x.get("deq_n"), "%d")) for x in g)))
    L.append("\n(V: %d runs, %.0f s wall at %d workers)\n" % (len(tasks), time.time() - t0, a.workers))
    with open(Q.RESULTS, "a", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print("V done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
