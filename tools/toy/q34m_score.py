"""Q34, receivers matched (three-knobs-revision4.md 15.16.11): each build against the old arm with the SAME receiver, scored by U_N and by 7.4's p95 form.

The builds and the old arm differ in two parts: the sender law, and the receiver's order hold (builds RH with H = 0; today's Realtime R0e, H = inf).
Pairing A sets the old arm's receiver to the builds' (recv RH, Hk 0); pairing B sets the builds' receiver to the old arm's (recv R0e, Hk inf, r0e_max 500).
Only the receiver fields (recv, Hk, r0e_max) are changed; every sender field stays as registered.

    Q34_OUT=<store> python q34m_score.py --part CAL|MATCH [--workers N]

    CAL    seed 30 (already seen in FRESH and IDENT2): read before 15.16.11's bands were written, as inputs.  Not scored.
    MATCH  the registered cells of 15.16.11, seeds 50-52.
Results are appended to results-q34.md (Q34_RESULTS overrides).
"""
import argparse
import dataclasses
import json
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q34_score as Q  # noqa: E402
import q34n_score as QN  # noqa: E402

TS, LAWS, D20 = Q.TS, Q.LAWS, Q.D20
RECV = {"RH0": dict(recv="RH", Hk=0.0, r0e_max=math.inf), "R0e": dict(recv="R0e", Hk=math.inf, r0e_max=500)}
SEEDS = {"CAL": (30,), "MATCH": (50, 51, 52)}
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34m"))
JOBS = None


def jobs():
    """(cell, label, T, receiver pairing, job) for the no-queue arm and every build, under each pairing."""
    out = []
    for part, cell, label, job, _, T in Q.jobs():
        if part != "FRESH" or label == "rteq":
            continue
        for rv in RECV:
            out.append((cell, label, T, rv, job))
    return out


def run_one(arg):
    k, seed, part = arg
    import toy2
    cell, label, T, rv, job = JOBS[k]
    p = os.path.join(OUT, "%s-%s-%s-%s-%s-%d.json" % (part, cell, label.replace("'", "p"), T, rv, seed))
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    cfg = dataclasses.replace(job.builder(seed), **RECV[rv])
    sm = toy2.Sim(cfg)
    r = sm.run()
    n = sm.n_sent
    h, dl, N = np.asarray(sm.h_seq[:n], float), np.asarray(sm.dlv[:n], float), int(sm.units_total)
    d = np.where(dl >= 0, dl - h, np.inf)
    full = np.concatenate([d, np.full(N - n, np.inf)])
    rec = dict(part=part, cell=cell, label=label, T=T, rv=rv, seed=seed, delta=float(cfg.delta), N=N, recv=cfg.recv, Hk=cfg.Hk,
               delivered=float((dl >= 0).sum()) / N, on_time=float((d <= 0.4 + 1e-9).sum()) / N, recovery=r.get("recovery_time"),
               un={str(t): QN.u_n(h, dl, N, t, 1.0) for t in TS},
               p95={str(t): float(np.percentile(np.minimum(full, t), 95)) for t in TS},
               p95_del=float(np.percentile(d[np.isfinite(d)], 95)), n_del=int(np.isfinite(d).sum()),       # 15.18: section 7.4's literal form reads these
               lost={str(t): float((~(full <= t)).mean()) for t in TS},
               steady={w: {str(t): float(np.log(np.minimum(d[(h >= lo) & (h < hi)], t)).mean()) for t in TS} for w, (lo, hi) in QN.STEADY.items()},
               gauges=QN.gauges(r, sm))
    os.makedirs(OUT, exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(rec, f)
    os.replace(p + ".tmp", p)
    return rec


def U(r, T):
    u = r["un"][str(T)]
    return u["thr"] - r["delta"] * u["delay"]


def P95(r, T):
    return r["un"][str(T)]["thr"] - r["delta"] * math.log(r["p95"][str(T)])


def read(recs, part):
    by = {(r["cell"], r["label"], r["T"], r["rv"], r["seed"]): r for r in recs}
    seeds = sorted({k[4] for k in by})
    L = ["\n### %s, receivers matched\n" % ("CAL (seed 30; read as inputs before 15.16.11's bands; not scored)" if part == "CAL" else "MATCH (registered in 15.16.11; seeds 50-52)"),
         "| cell | delta | T | receivers | build | seed | dU_N | thr term | p95 form, lost at T (dU) | p95 build / arm (s) | lost share build / arm | steady offset pre / post | delivered / on time / recovery (build) | (arm) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    words = []
    for cell in ("CL-long", D20):
        for T in TS:
            for rv in RECV:
                for law in LAWS:
                    du, dp = [], []
                    for s in seeds:
                        b, a = by.get((cell, law, T, rv, s)), by.get((cell, "rt", None, rv, s))
                        if b is None or a is None:
                            continue
                        t = str(T)
                        du.append(U(b, T) - U(a, T)); dp.append(P95(b, T) - P95(a, T))
                        L.append("| %s | %g | %g | %s | %s | %d | **%+.3f** | %+.4f | %+.3f | %.4f / %.4f | %.4f / %.4f | %+.4f / %+.4f | %.4f / %.4f / %s | %.4f / %.4f / %s |" % (
                            cell, b["delta"], T, rv, law, s, du[-1], b["un"][t]["thr"] - a["un"][t]["thr"], dp[-1], b["p95"][t], a["p95"][t], b["lost"][t], a["lost"][t],
                            b["steady"]["pre"][t] - a["steady"]["pre"][t], b["steady"]["post"][t] - a["steady"]["post"][t],
                            b["delivered"], b["on_time"], QN.fmt(b["recovery"], "%.2f"), a["delivered"], a["on_time"], QN.fmt(a["recovery"], "%.2f")))
                    w = lambda v: "worse" if v and all(y < 0 for y in v) else "better" if v and all(y > 0 for y in v) else "mixed"   # noqa: E731
                    words.append("| %s | %g | %s | %s | %s | %s | %s | %s |" % (cell, T, rv, law, w(du), ", ".join("%+.2f" % y for y in du), w(dp), ", ".join("%+.3f" % y for y in dp)))
    L += ["\n| cell | T | receivers | build | word, dU_N | dU_N per seed | word, p95 form (lost at T) | p95 dU per seed |", "|---|---|---|---|---|---|---|---|"] + words
    L += ["\n**Execution witness** (every row, both pairings)\n",
          "| cell | T | receivers | row | seed | recv / Hk | ov_frac | tov_max (s) | y_max | onset_t | n_cap_lt_c | w_min_over_c | x_peak | dequeue expiries |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (cell, label, T, rv, s), r in sorted(by.items(), key=lambda kv: (kv[0][0], str(kv[0][2]), kv[0][3], kv[0][1], kv[0][4])):
        g = r["gauges"]
        L.append("| %s | %s | %s | %s | %d | %s / %g | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cell, "-" if T is None else "%g" % T, rv, label, s, r["recv"], r["Hk"], QN.fmt(g["ov_frac"], "%.6f"), QN.fmt(g["tov_max"]), QN.fmt(g["y_max"]),
            QN.fmt(g["onset_t"]), QN.fmt(g["n_cap_lt_c"], "%d"), QN.fmt(g["w_min_over_c"], "%.4f"), QN.fmt(g["x_peak"], "%.4f"), QN.fmt(g["deq_expired"], "%d")))
    return L


def main(argv=None):
    global JOBS
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--part", required=True, choices=tuple(SEEDS))
    a = ap.parse_args(argv)
    JOBS = jobs()
    t0 = time.time()
    tasks = [(k, s, a.part) for k in range(len(JOBS)) for s in SEEDS[a.part]]
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(run_one, tasks, chunksize=1)
    lines = read(recs, a.part)
    lines.append("\n(%s: %d runs, %.0f s wall at %d workers)\n" % (a.part, len(tasks), time.time() - t0, a.workers))
    with open(Q.RESULTS, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("[%s] %s done" % (time.strftime("%H:%M:%S"), a.part), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
