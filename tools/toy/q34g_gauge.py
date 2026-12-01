"""15.17.5, gauge-first: every registered build row of the three-knob drivers, re-run at seed 0 with R7' as the build and R9's cap as a readout only.

    python q34g_gauge.py [--workers N]          (Q34_RESULTS overrides the results file)

For each unique (cell, lifetime, hold, extra) configuration among the build rows (design "B") of confirm3e, confirm13, confirm13q, confirm_rev5, confirm_rev6,
confirm_r8 and confirm_neg: the row's config with the law replaced by R7' (wait_limit_form rev7p, clamp_net) and r9_gauge on.  It reports the first dequeue at which R9
would expire a head R7' keeps (before it the two traces are equal), the count of such dequeues on R7''s path, the largest excess a - w9, and R7''s own y_max.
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

DRIVERS = (("confirm3e", "all_jobs"), ("confirm13", "all_jobs13"), ("confirm13q", "all_jobs13q"), ("confirm_rev5", "all_jobs5"), ("confirm_rev6", "all_jobs6"),
           ("confirm_r8", "all_jobs8"), ("confirm_neg", "all_jobs_neg"))
RESULTS = os.environ.get("Q34_RESULTS", os.path.join(HERE, "results-q34.md"))
CFGS = None


def collect():
    import importlib
    import batch3e as B
    seen, out = set(), []
    for mod, fn in DRIVERS:
        M = importlib.import_module(mod)
        for j in getattr(M, fn)():
            if j.design != "B":
                continue
            cfg = dataclasses.replace(j.builder(0), wait_limit=True, wait_limit_form="rev7p", clamp_net=True, r9_gauge=True, rev4_gauge=True)
            fp = B.fingerprint(cfg)
            if fp in seen:
                continue
            seen.add(fp)
            out.append((mod, j.cell, j.key, cfg))
    return out


def run_one(k):
    import toy2
    mod, cell, key, cfg = CFGS[k]
    sm = toy2.Sim(cfg)
    r = sm.run()
    g = r.get("rev4") or {}
    r9 = g.get("r9") or {}
    return dict(mod=mod, cell=cell, key=str(key), delta=cfg.delta, T=cfg.T, bias=getattr(cfg, "dhat_bias", 0.0), first=r9.get("first"), n=r9.get("n"), excess=r9.get("excess"),
                y_max=g.get("y_max"), onset_t=g.get("onset_t"), deq=sm.intake_expired_deq, units=sm.units_total)


def main(argv=None):
    global CFGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    CFGS = collect()
    t0 = time.time()
    with mp.get_context("fork").Pool(a.workers) as pool:
        recs = pool.map(run_one, range(len(CFGS)), chunksize=1)
    f = lambda v, s="%.3f": "-" if v is None else s % v          # noqa: E731
    L = ["\n### GAUGE-R9 (15.17.5; seed 0; R7' as the build, R9's cap as a readout)\n",
         "| driver | cell | key | delta | dhat_bias | R9 would first expire a head R7' keeps at (s) | such dequeues | largest excess a - w9 (s) | R7' y_max | R7' onset_t | units |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(recs, key=lambda r: (r["cell"], r["key"])):
        L.append("| %s | %s | %s | %g | %g | %s | %s | %s | %s | %s | %d |" % (r["mod"], r["cell"], r["key"], r["delta"], r["bias"] or 0.0, f(r["first"]), f(r["n"], "%d"),
                                                                       f(r["excess"]), f(r["y_max"]), f(r["onset_t"]), r["units"]))
    L.append("\n(GAUGE-R9: %d configurations, %.0f s wall at %d workers)\n" % (len(recs), time.time() - t0, a.workers))
    with open(RESULTS, "a", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print("GAUGE done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
