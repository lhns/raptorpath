"""Q34 after review (three-knobs-revision4.md 15.16.7): the CL-long drain scored over every unit handed over, a unit not delivered by T charged delay T.

    U_N(T, delta) = ln(n_T / N) - delta * (1/N) * sum_{i=1..N} ln min(d_i, T),     d_i = +inf for a unit never delivered (or never sent)

    Q34_OUT=<store> python q34n_score.py [--workers N]

Parts, in order:
    IDENT2   seed 30 of every FRESH row of q34_score.py, re-run.  Gate: the registered mean-ln dU (results-q34.md, FRESH, seed 30) to 3 decimals, and
             dU_N at B'' to the review's arrays (15.16.7), or the chain stops.  Not scored.
    FRESH2   the registered cells of 15.16.8: delta 50 and delta 20, B'', R7', R8 at T = 2 and 0.4, the no-queue and engine-queue arms, seeds 40-42.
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
import q34_score as Q  # noqa: E402

TS, LAWS, D20 = Q.TS, Q.LAWS, Q.D20
STEADY = {"pre": (0.5, 2.0), "post": (12.0, 19.5)}       # hand-over windows outside the outage and its drain
IDENT_SEED, FRESH2_SEEDS = 30, (40, 41, 42)
RESULTS = Q.RESULTS
OUT = os.environ.get("Q34_OUT", os.path.join(HERE, "out-q34n"))
# results-q34.md FRESH, seed 30, mean-ln dU (identical for every build); and dU_N from the review's seed-30 arrays (15.16.7)
IDENT_MEANLN = {("CL-long", 2.0): -109.702, ("CL-long", 0.4): -15.161, (D20, 2.0): -43.954, (D20, 0.4): -6.009}
IDENT_UN = {("CL-long", 2.0): -88.204, ("CL-long", 0.4): -10.892, (D20, 2.0): -35.364, (D20, 0.4): -4.304}


# ---- the score -----------------------------------------------------------------------------------------------------------------------
def ln_min(h, dl, N, T):
    """ln min(d_i, T) for every one of the N units: the sent ones from (h, dl), every unit never sent charged ln T."""
    h, dl = np.asarray(h, float), np.asarray(dl, float)
    d = np.where(dl >= 0, dl - h, np.inf)
    return np.concatenate([np.log(np.minimum(d, T)), np.full(N - len(h), math.log(T))])


def u_n(h, dl, N, T, delta):
    """U_N and its two terms."""
    h, dl = np.asarray(h, float), np.asarray(dl, float)
    d = np.where(dl >= 0, dl - h, np.inf)
    n_T = int((np.isfinite(d) & (d <= T)).sum())
    thr = math.log(n_T / N)
    delay = delta * float(ln_min(h, dl, N, T).sum()) / N
    return dict(thr=thr, delay=delay, U=thr - delay, n_T=n_T)


# ---- the runs ------------------------------------------------------------------------------------------------------------------------
JOBS = None


def jobs():
    return [j for j in Q.jobs() if j[0] == "FRESH"]


def gauges(r, sm):
    g = r.get("rev4") or {}
    xs = [x for x in (g.get("xraw_series") or []) if isinstance(x[1], (int, float)) and math.isfinite(x[1])]
    return dict(ov_frac=g.get("ov_frac"), tov_max=g.get("tov_max"), y_max=g.get("y_max"), onset_t=g.get("onset_t"), ov_t0=g.get("ov_t0"),
                n_cap_lt_c=g.get("n_cap_lt_c"), w_min_over_c=g.get("w_min_over_c"), x_peak=max((x[1] for x in xs), default=None),
                deq_expired=getattr(sm, "intake_expired_deq", None), y1_t=g.get("y1_t"), he_bind_n=g.get("he_bind_n"), y_le1_n=g.get("y_le1_n"), deq_n=g.get("deq_n"))


def run_one(arg):
    k, seed, part = arg
    import toy2
    _, cell, label, job, _, T = JOBS[k]
    p = os.path.join(OUT, "%s-%s-%s-%s-%d.json" % (part, cell, label.replace("'", "p"), T, seed))
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    cfg = job.builder(seed)
    sm = toy2.Sim(cfg)
    r = sm.run()
    n = sm.n_sent
    h, dl, N = np.asarray(sm.h_seq[:n], float), np.asarray(sm.dlv[:n], float), int(sm.units_total)
    d = np.where(dl >= 0, dl - h, np.inf)
    rec = dict(part=part, cell=cell, label=label, T=T, seed=seed, delta=float(cfg.delta), N=N,
               delivered=float((dl >= 0).sum()) / N, on_time=float((d <= 0.4 + 1e-9).sum()) / N, recovery=r.get("recovery_time"),
               meanln={str(t): Q.terms(h, dl, t) for t in TS},
               un={str(t): u_n(h, dl, N, t, 1.0) for t in TS},           # delay term at delta = 1; scaled by the cell's delta when read
               p95={str(t): [float(np.percentile(d[d <= t], 95)), float(np.percentile(np.minimum(np.concatenate([d, np.full(N - n, np.inf)]), t), 95))] for t in TS},
               steady={w: {str(t): float(np.log(np.minimum(d[(h >= lo) & (h < hi)], t)).mean()) for t in TS} for w, (lo, hi) in STEADY.items()},
               gauges=gauges(r, sm))
    os.makedirs(OUT, exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(rec, f)
    os.replace(p + ".tmp", p)
    return rec


# ---- the reading -----------------------------------------------------------------------------------------------------------------------
def scored(b, a, T):
    """dU_N, its terms, the steady offset and the steady-corrected dU*_N, the mean-ln and the two p95 forms, build minus arm."""
    t, dl = str(T), b["delta"]
    ub = dict(b["un"][t], delay=dl * b["un"][t]["delay"]); ua = dict(a["un"][t], delay=dl * a["un"][t]["delay"])
    dU = (ub["thr"] - ub["delay"]) - (ua["thr"] - ua["delay"])
    off = {w: b["steady"][w][t] - a["steady"][w][t] for w in STEADY}
    both = (off["pre"] * 1.5 + off["post"] * 7.5) / 9.0              # unit-weighted over the two windows (constant hand-over rate)
    mb, ma = Q.utility(b["meanln"][t], b["N"], dl), Q.utility(a["meanln"][t], a["N"], dl)
    thr = ub["thr"] - ua["thr"]
    p95 = [thr - dl * math.log(b["p95"][t][i] / a["p95"][t][i]) for i in (0, 1)]
    return dict(dU=dU, thr=thr, delay=-(ub["delay"] - ua["delay"]), off=off, off_both=both, dUs=dU + dl * both, meanln=mb["U"] - ma["U"], p95=p95)


def fmt(v, f="%.3f"):
    return "-" if v is None else f % v


def read(recs, part):
    by = {(r["cell"], r["label"], r["T"], r["seed"]): r for r in recs}
    seeds = sorted({k[3] for k in by})
    L = ["\n### %s\n" % ("IDENT2 (seed 30 re-run; not scored)" if part == "IDENT2" else "FRESH2 (registered in 15.16.8; seeds 40-42)"),
         "| cell | delta | T | build | seed | thr term | delta x delay term | **dU_N** | steady offset pre / post (mean ln min(d,T), build - arm) | **dU*_N** (steady-corrected) | mean-ln dU (15.16.1) | p95 dU (delivered / lost at T) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    words, bad = [], []
    for cell in ("CL-long", D20):
        for T in TS:
            for law in LAWS:
                du, dus = [], []
                for s in seeds:
                    b, a = by.get((cell, law, T, s)), by.get((cell, "rt", None, s))
                    if b is None or a is None:
                        continue
                    x = scored(b, a, T)
                    du.append(x["dU"]); dus.append(x["dUs"])
                    L.append("| %s | %g | %g | %s | %d | %+.4f | %+.3f | **%+.3f** | %+.4f / %+.4f | **%+.3f** | %+.3f | %+.2f / %+.2f |" % (
                        cell, b["delta"], T, law, s, x["thr"], x["delay"], x["dU"], x["off"]["pre"], x["off"]["post"], x["dUs"], x["meanln"], x["p95"][0], x["p95"][1]))
                    if part == "IDENT2":
                        if round(x["meanln"], 3) != IDENT_MEANLN[(cell, T)]:
                            bad.append("%s T %g %s: mean-ln %.3f against %.3f" % (cell, T, law, x["meanln"], IDENT_MEANLN[(cell, T)]))
                        if law == "B''" and abs(x["dU"] - IDENT_UN[(cell, T)]) > 0.0015:
                            bad.append("%s T %g %s: dU_N %.4f against %.3f" % (cell, T, law, x["dU"], IDENT_UN[(cell, T)]))
                w = lambda v: "worse" if v and all(y < 0 for y in v) else "better" if v and all(y > 0 for y in v) else "mixed"   # noqa: E731
                words.append("| %s | %g | %s | %s | %s | %s | %s |" % (cell, T, law, w(du), ", ".join("%+.2f" % y for y in du), w(dus), ", ".join("%+.2f" % y for y in dus)))
    L += ["\n| cell | T | build | word, dU_N | dU_N per seed | word, dU*_N | dU*_N per seed |", "|---|---|---|---|---|---|---|"] + words
    L += ["\n**Execution witness** (the wait limit's gauges per build row; x_peak = the largest 10 ms bin minimum of the raw reading x_raw = lambda/D)\n",
          "| cell | T | build | seed | ov_frac | tov_max (s) | y_max | onset_t | n_cap_lt_c | w_min_over_c | x_peak | dequeue expiries | delivered / on time / recovery |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (cell, label, T, s), r in sorted(by.items(), key=lambda kv: (kv[0][0], str(kv[0][2]), kv[0][1], kv[0][3])):
        g = r["gauges"]
        L.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %.4f / %.4f / %s |" % (
            cell, "-" if T is None else "%g" % T, label, s, fmt(g["ov_frac"], "%.6f"), fmt(g["tov_max"]), fmt(g["y_max"]), fmt(g["onset_t"]), fmt(g["n_cap_lt_c"], "%d"),
            fmt(g["w_min_over_c"], "%.4f"), fmt(g["x_peak"], "%.4f"), fmt(g["deq_expired"], "%d"), r["delivered"], r["on_time"], fmt(r["recovery"], "%.2f")))
    eq = []
    for (cell, label, T, s), r in by.items():
        if label == "rteq":
            a = by[(cell, "rt", None, s)]
            eq.append("%s seed %d: %s" % (cell, s, ", ".join("T %g %+.4f" % (t, (r["un"][str(t)]["thr"] - r["delta"] * r["un"][str(t)]["delay"]) - (a["un"][str(t)]["thr"] - a["delta"] * a["un"][str(t)]["delay"])) for t in TS)))
    L += ["\nEngine-queue arm minus the no-queue arm, U_N (reported): " + "; ".join(sorted(eq))]
    return L, bad


def main(argv=None):
    global JOBS
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    JOBS = jobs()
    with mp.get_context("fork").Pool(a.workers) as pool:
        for part, seeds in (("IDENT2", (IDENT_SEED,)), ("FRESH2", FRESH2_SEEDS)):
            t0 = time.time()
            tasks = [(k, s, part) for k in range(len(JOBS)) for s in seeds]
            recs = pool.map(run_one, tasks, chunksize=1)
            lines, bad = read(recs, part)
            if part == "IDENT2":
                lines.insert(1, "Identity gate: " + ("**failed**: " + "; ".join(bad) if bad else "every mean-ln dU equals results-q34.md FRESH seed 30, and every B'' dU_N the review's arrays"))
            lines.append("\n(%s: %d runs, %.0f s wall at %d workers)\n" % (part, len(tasks), time.time() - t0, a.workers))
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            if bad:
                print("STOP: identity", bad[:5], flush=True)
                return 1
            print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
