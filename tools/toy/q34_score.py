"""Q34 (three-knobs-revision4.md 15.16): the CL-long drain scored with the model's own utility, read per unit.

    U_run(T, delta) = ln(n_T / N) - delta * mean_{i in D_T} ln d_i,   D_T = units delivered with d_i <= T

    Q34_OUT=<store> python q34_score.py [--workers N]

Parts, in order:
    POSTHOC  RT50's seeds 0-2 (delta 50; both old arms, the builds at T = 2 and T = 0.4), re-run.  Identity gate: per-seed delivered, on time and
             recovery must equal results-neg.md's printed rows, or the chain stops.  Their U scores are post-hoc (the readouts were read before 15.16).
    FRESH    the registered cells: delta 50 and delta 20 (CL-long-20), the same rows, seeds 30-32.
Results are appended to results-q34.md (Q34_RESULTS overrides).
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OUTAGE = (2.0, 3.5)
PRE = (0.5, 2.0)                    # the pre-outage witness window (hand-over time)
TS = (2.0, 0.4)
LAWS = ("B''", "R7'", "R8")
D20 = "CL-long-20"
POSTHOC_SEEDS, FRESH_SEEDS = (0, 1, 2), (30, 31, 32)
RESULTS = os.environ.get("Q34_RESULTS", os.path.join(HERE, "results-q34.md"))
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34"))

# results-neg.md, RT50 per-seed rows: (delivered, on time, recovery) per seed 0, 1, 2
RT50 = {"rt": [(0.9251, 0.9251, 0.0), (0.9251, 0.9251, 0.0), (0.9250, 0.9250, 0.0)],
        2.0: [(0.9990, 0.6400, 5.8), (0.9991, 0.6437, 5.8), (0.9988, 0.6315, 6.0)],
        0.4: [(0.9412, 0.9412, 0.0), (0.9422, 0.9422, 0.0), (0.9409, 0.9409, 0.0)]}


# ---- the score -----------------------------------------------------------------------------------------------------------------------
def terms(h, dl, T, mask=None):
    """n_T, the sum of ln d and the sum of d over the units delivered with d <= T (d = delivery - hand-over)."""
    h, dl = np.asarray(h, float), np.asarray(dl, float)
    d = dl - h
    ok = (dl >= 0) & (d <= T)
    if mask is not None:
        ok &= mask
    dd = d[ok]
    return dict(n=int(ok.sum()), sum_ln=float(np.log(dd).sum()), sum_d=float(dd.sum()))


def utility(t, N, delta):
    """U = ln(n_T/N) - delta * mean ln d; the ln-of-mean form as a sensitivity."""
    thr = math.log(t["n"] / N)
    delay = delta * t["sum_ln"] / t["n"]
    return dict(thr=thr, delay=delay, U=thr - delay, U_lnmean=thr - delta * math.log(t["sum_d"] / t["n"]))


# ---- the rows --------------------------------------------------------------------------------------------------------------------------
def _registry():
    import confirm_r8 as R8
    R8._cell(D20, "CL-long", 20.0)
    R8.DELTA[D20] = 20.0
    return R8


def jobs():
    """(part, cell, label, job, seeds, T of the build or None for an old arm)."""
    R8 = _registry()
    out = []
    for part, cells, seeds in (("POSTHOC", ("CL-long",), POSTHOC_SEEDS), ("FRESH", ("CL-long", D20), FRESH_SEEDS)):
        for cell in cells:
            rt, rteq = R8.rt_rows(cell)
            out.append((part, cell, "rt", rt, seeds, None))
            out.append((part, cell, "rteq", rteq, seeds, None))
            for T, key in ((2.0, R8.T2), (0.4, R8.T04)):
                for law in LAWS:
                    out.append((part, cell, law, R8.bjob(cell, key, law, 3), seeds, T))
    return out


JOBS = None


def run_one(arg):
    k, seed = arg
    import toy2
    part, cell, label, job, _, T = JOBS[k]
    p = os.path.join(OUT, "%s-%s-%s-%s-%d.json" % (part, cell, label.replace("'", "p"), T, seed))
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    cfg = job.builder(seed)
    sm = toy2.Sim(cfg)
    r = sm.run()
    n = sm.n_sent
    h, dl, N = np.asarray(sm.h_seq[:n], float), np.asarray(sm.dlv[:n], float), int(sm.units_total)
    d = dl - h
    ok = dl >= 0
    pre = (h >= PRE[0]) & (h < PRE[1])
    rec = dict(part=part, cell=cell, label=label, T=T, seed=seed, delta=float(cfg.delta), N=N,
               delivered=float(ok.sum()) / N, on_time=float((ok & (d <= 0.4 + 1e-9)).sum()) / N,
               recovery=r.get("recovery_time"), d_max=float(d[ok].max()),
               by_T={str(t): terms(h, dl, t) for t in TS}, pre=terms(h, dl, math.inf, pre))
    os.makedirs(OUT, exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(rec, f)
    os.replace(p + ".tmp", p)
    return rec


# ---- the reading -----------------------------------------------------------------------------------------------------------------------
def _rec(r):
    return "none" if r["recovery"] is None else "%.2f" % r["recovery"]


def identity(recs):
    bad = []
    for r in recs:
        if r["part"] != "POSTHOC":
            continue
        exp = RT50["rt" if r["T"] is None else r["T"]][r["seed"]]
        got = (round(r["delivered"], 4), round(r["on_time"], 4), (None if r["recovery"] is None else round(r["recovery"], 2)))
        if got != (exp[0], exp[1], round(exp[2], 2)):
            bad.append("%s %s T=%s seed %d: %s against %s" % (r["cell"], r["label"], r["T"], r["seed"], got, exp))
    return bad


def read(recs, part):
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs if r["part"] == part}
    cells = sorted({k[0] for k in by}, key=lambda c: c != "CL-long")
    seeds = sorted({k[3] for k in by})
    L = ["\n### %s\n" % ("POST-HOC (RT50's seeds 0-2; readouts seen before 15.16, so this is not a test)" if part == "POSTHOC" else
                         "FRESH (registered in 15.16.3; seeds 30-32)"),
         "| cell | delta | T | build | seed | U thr term (build - arm) | delta x delay term (build - arm) | dU | dU, ln-of-mean form | pre-outage mean ln d (build / arm) | delivered / on time / recovery (build) | (arm) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    words = []
    for cell in cells:
        for T in TS:
            for law in LAWS:
                du = []
                for s in seeds:
                    b, a = by.get((cell, law, T, s)), by.get((cell, "rt", None, s))
                    if b is None or a is None:
                        continue
                    ub, ua = utility(b["by_T"][str(T)], b["N"], b["delta"]), utility(a["by_T"][str(T)], a["N"], a["delta"])
                    pb, pa = b["pre"]["sum_ln"] / b["pre"]["n"], a["pre"]["sum_ln"] / a["pre"]["n"]
                    du.append(ub["U"] - ua["U"])
                    L.append("| %s | %g | %g | %s | %d | %+.4f | %+.3f | **%+.3f** | %+.3f | %.3f / %.3f | %.4f / %.4f / %s | %.4f / %.4f / %s |" % (
                        cell, b["delta"], T, law, s, ub["thr"] - ua["thr"], -(ub["delay"] - ua["delay"]), ub["U"] - ua["U"], ub["U_lnmean"] - ua["U_lnmean"],
                        pb, pa, b["delivered"], b["on_time"], _rec(b), a["delivered"], a["on_time"], _rec(a)))
                w = "worse" if du and all(x < 0 for x in du) else "better" if du and all(x > 0 for x in du) else "mixed"
                words.append("| %s | %g | %s | %s | %s |" % (cell, T, law, w, ", ".join("%+.2f" % x for x in du)))
    L += ["\n| cell | T | build | word against the no-queue arm | dU per seed |", "|---|---|---|---|---|"] + words
    eq = []
    for (cell, label, T, s), r in by.items():
        if label == "rteq":
            a = by[(cell, "rt", None, s)]
            eq.append("%s seed %d: rteq - rt U(T=2) %+.4f, U(T=0.4) %+.4f" % (cell, s, *[
                utility(r["by_T"][str(t)], r["N"], r["delta"])["U"] - utility(a["by_T"][str(t)], a["N"], a["delta"])["U"] for t in TS]))
    L += ["\nEngine-queue arm against the no-queue arm (reported): " + "; ".join(sorted(eq))]
    return L


def main(argv=None):
    global JOBS
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    JOBS = jobs()
    ctx = mp.get_context("fork")
    with ctx.Pool(a.workers) as pool:
        for part in ("POSTHOC", "FRESH"):
            t0 = time.time()
            tasks = [(k, s) for k, j in enumerate(JOBS) if j[0] == part for s in j[4]]
            recs = pool.map(run_one, tasks, chunksize=1)
            lines = read(recs, part)
            if part == "POSTHOC":
                bad = identity(recs)
                lines.insert(1, "Identity gate against results-neg.md RT50: " + ("**failed**: " + "; ".join(bad) if bad else "every per-seed delivered, on time and recovery reproduced"))
            lines.append("\n(%s: %d runs, %.0f s wall at %d workers; deltas %s)\n" % (part, len(tasks), time.time() - t0, a.workers, sorted({r["cell"] + "=" + str(r["delta"]) for r in recs})))
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            if part == "POSTHOC" and bad:
                print("STOP: identity", bad[:5], flush=True)
                return 1
            print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
