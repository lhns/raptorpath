"""15.19: oracle bounds for the CL-long drain (not laws).  Receivers RH0 on both sides; fresh seeds 80-82.

    Q34_OUT=<store> python q34o_score.py [--workers N]

CUT(a*): R7' plus one oracle cut at the outage's end (3.5 s): every queued unit handed over before 3.5 - a* is expired -- the best FIFO head-drop policy for a
given set of shed units (shedding them later only adds delay to the units behind).  LAG0: MIN-a / SUM-a handed the true x (0.83) from the outage's end, so their
evidence clock starts there instead of after D_hat's 10 flow-limited rounds.  The bound per score is the best seed-mean over the oracle rows.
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
import q34v_score as QV  # noqa: E402

DELTAS = (0.5, 2.0, 20.0, 50.0)
CUTS = {2.0: (0.0, 0.05, 0.1, 0.2, 0.4, 0.8), 0.4: (0.0, 0.05, 0.1, 0.2)}
T_END, X_TRUE = 3.5, 0.83
SEEDS = (80, 81, 82)
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34o"))
LAWS = {"R7'": {}, "MIN-a": dict(wait_limit_form="rev10min_a"), "SUM-a": dict(wait_limit_form="rev10sum_a"),
        "MIN-a LAG0": dict(wait_limit_form="rev10min_a", oracle_x=X_TRUE, oracle_cut_t=T_END), "SUM-a LAG0": dict(wait_limit_form="rev10sum_a", oracle_x=X_TRUE, oracle_cut_t=T_END)}
ORACLE = ("MIN-a LAG0", "SUM-a LAG0")


def jobs():
    import confirm_r8 as R8
    out = []
    for d in DELTAS:
        cell = "CL-long-d%g" % d
        R8._cell(cell, "CL-long", d)
        R8.DELTA[cell] = d
        out.append((cell, "rt", None, "RH0", R8.rt_rows(cell)[0]))
        for T, key in ((2.0, R8.T2), (0.4, R8.T04)):
            for lw, kw in LAWS.items():
                out.append((cell, lw, T, "RH0", R8.bjob(cell, key, "R7'", 3, kw, lw.replace(" ", "-"))))
            for a in CUTS[T]:
                lw = "CUT%g" % a
                out.append((cell, lw, T, "RH0", R8.bjob(cell, key, "R7'", 3, dict(oracle_cut_age=a, oracle_cut_t=T_END), lw)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    QM.JOBS, QM.OUT = jobs(), OUT
    t0 = time.time()
    tasks = [(k, s, "O") for k in range(len(QM.JOBS)) for s in SEEDS]
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(QM.run_one, tasks, chunksize=1)
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs}
    mean = lambda v: sum(v) / len(v)                                        # noqa: E731
    L = ["\n### O (15.19; oracle bounds; receivers RH0; seeds 80-82)\n",
         "| delta | T | row | delivered | on time | recovery (s) | dU_N vs arm (per seed) | 7.4 literal dU vs arm (per seed) |", "|---|---|---|---|---|---|---|---|"]
    H = ["\n**Headroom** (seed means; bound = best oracle row per score; spread = max - min over seeds of the law row)\n",
         "| delta | T | law row | score | law | oracle bound (row) | headroom | law spread | inside spread? | LAG0 share of the headroom |", "|---|---|---|---|---|---|---|---|---|---|"]
    for d in DELTAS:
        cell = "CL-long-d%g" % d
        ars = [by[(cell, "rt", None, s)] for s in SEEDS]
        for T in Q.TS:
            rows = list(LAWS) + ["CUT%g" % c for c in CUTS[T]]
            sc = {}
            for lw in rows:
                rs = [by[(cell, lw, T, s)] for s in SEEDS]
                du = [QM.U(r, T) - QM.U(ar, T) for r, ar in zip(rs, ars)]
                dl = [QV.lit(r, T) - QV.lit(ar, T) for r, ar in zip(rs, ars)]
                sc[lw] = {"dU_N": du, "7.4 literal": dl, "delivered": [r["delivered"] for r in rs], "on time": [r["on_time"] for r in rs],
                          "-recovery": [-(r["recovery"] if r["recovery"] is not None else 14.5) for r in rs]}
                L.append("| %g | %g | %s | %.4f | %.4f | %s | %s | %s |" % (d, T, lw, mean(sc[lw]["delivered"]), mean(sc[lw]["on time"]),
                                                                    ", ".join(QM.QN.fmt(r["recovery"], "%.2f") for r in rs), ", ".join("%+.3f" % x for x in du), ", ".join("%+.3f" % x for x in dl)))
            laws = ("MIN-a", "SUM-a") if T == 2.0 else ("R7'",)
            for score in ("dU_N", "7.4 literal", "delivered", "on time", "-recovery"):
                law = max(laws, key=lambda lw: mean(sc[lw][score]))
                orc = [lw for lw in rows if lw.startswith("CUT") or lw in ORACLE]
                best = max(orc, key=lambda lw: mean(sc[lw][score]))
                lv, bv = mean(sc[law][score]), mean(sc[best][score])
                spread = max(sc[law][score]) - min(sc[law][score])
                lag0 = max(ORACLE, key=lambda lw: mean(sc[lw][score]))
                share = (mean(sc[lag0][score]) - lv) / (bv - lv) if bv - lv > 1e-12 else float("nan")
                H.append("| %g | %g | %s | %s | %+.4f | %+.4f (%s) | %+.4f | %.4f | %s | %s |" % (d, T, law, score, lv, bv, best, bv - lv, spread,
                                                                                       "yes" if bv - lv <= spread else "no", "%.2f" % share if math.isfinite(share) else "-"))
    L += H
    L.append("\n(O: %d runs, %.0f s wall at %d workers)\n" % (len(tasks), time.time() - t0, a.workers))
    with open(Q.RESULTS, "a", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print("O done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
