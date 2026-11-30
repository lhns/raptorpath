"""R7' and R8 as builds beside B'' (three-knobs-revision4.md 15.13, 15.14), against today's Realtime (both arms), in a fresh store.  Registration: results-r8.md.

    CONFIRM_OUT=<new store> python confirm_r8.py [--workers N] [--only PART]

Parts, in order (each writes DONER8-<part>; a stop writes STOPR8 and ends the process):

    IDENT    B'' at OV-long-c, T = 0.4, 6 seeds: the stored row of results-rev6 (CTRL), reproduced column for column (not scored; also the timing rows)
    CTRL     today's Realtime at delta 0.05, both arms, 3 seeds; B'' (IDENT's runs) against them must read 14.8 (stop 1)
    C05      R7' and R8 at OV-long-c, T = 0.4, 6 seeds, against CTRL's baselines
    EDGE     OV-long-e (delta 0.022, R8's band edge, 15.14.4): B'', R7', R8 6 seeds; the no-queue arm at 0.022, 3 seeds
    OVEND6   OVEND6-c (15.10.4): 12 000/s for 6 s, then 8 000/s to 40 s; B'', R7', R8, both Realtime arms, 3 seeds
    OVEND10  the same with the end at E = 10 s (15.13.5, 15.14.4)
    FALSEC   FALSE-c (15.10.4): CL-long's drain at delta 0.05, T = 0.4, dhat_bias 0.02, each law with and without the bias, 3 seeds
    FALSE50  FALSE at delta 50 (15.7.5, 15.13.5): CL-long, T = 2, dhat_bias 0.02, each law with and without the bias, 3 seeds

Results are appended to results-r8.md (R8_RESULTS overrides).
"""
import argparse
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import batch3e as B  # noqa: E402
import confirm13 as K  # noqa: E402
import confirm13q as KQ  # noqa: E402
import confirm3e as C  # noqa: E402
import confirm_read as CR  # noqa: E402
import confirm_rev5 as R5  # noqa: E402
import confirm_rev6 as R6  # noqa: E402

INF = math.inf
RESULTS = os.environ.get("R8_RESULTS", os.path.join(HERE, "results-r8.md"))
LAW_KW = {"B''": R5.BPP_KW,
          "R7'": dict(K.A_KW, wait_limit=True, wait_limit_form="rev7p", clamp_net=True),
          "R8": dict(K.A_KW, wait_limit=True, wait_limit_form="rev8", clamp_net=True)}
TAG = {"B''": "Bpp", "R7'": "R7p", "R8": "R8"}
LOW, D05 = R5.LOW, R5.LOW_DELTA
T04, T2 = ("lt", 0.4, 0.0), ("lt", 2.0, 0.0)


def _cell(name, src, delta):
    if name not in B.CELLS:
        B.CELLS[name] = B._copy(B.CELLS, src)
        B.SWEEP[name] = B.SWEEP[src]
        prev = B.delta_of
        B.delta_of = lambda cell, prev=prev: delta if cell == name else prev(cell)


OVEND6, OVEND10, FALSEC, EDGE, D_EDGE = "OVEND6-c", "OVEND10-c", "CL-long-c", "OV-long-e", 0.022
END_KW = {OVEND6: dict(rate2=8000.0, rate2_t=6.0, n_total=344000), OVEND10: dict(rate2=8000.0, rate2_t=10.0, n_total=360000)}     # 40 s of hand-over each
_cell(OVEND6, "OV-long", D05)
_cell(OVEND10, "OV-long", D05)
_cell(FALSEC, "CL-long", D05)
_cell(EDGE, "OV-long", D_EDGE)        # R8's band edge (15.14.4), registered in review
DELTA = {EDGE: D_EDGE, LOW: D05, OVEND6: D05, OVEND10: D05, FALSEC: D05, "CL-long": 50.0}
PARTS = ("IDENT", "CTRL", "C05", "EDGE", "OVEND6", "OVEND10", "FALSEC", "FALSE50")
CTRL_BAND = R6.CTRL_BAND
WITNESS_BINS = (11,)                    # OVEND6-c's witness: the units handed over in [5.5, 6.0] s (0.5 s windows)


# ---- the registry -------------------------------------------------------------------------------------------------------------------------
def bjob(cell, key, law, nseeds, extra=None, tag=None):
    kw = dict(LAW_KW[law], **(extra or {}))
    return C.CJob("%s | %s | %s" % (cell, tag or TAG[law], B.row_name(key)), cell, "B", key, nseeds, C.mk(cell, key, kw))


def rt_rows(cell, extra=None, n=C.SEEDS_END):
    d = ("rt", DELTA[cell])
    ex = extra or {}
    return [C.CJob("%s | rt | %s" % (cell, B.row_name(d)), cell, "rt", d, n, C.mk(cell, d, dict(ex), rt_cwnd=True)),
            C.CJob("%s | rteq | %s (engine queue)" % (cell, B.row_name(d)), cell, "rteq", d, n, C.mk(cell, d, dict(ex, eq=True), rt_cwnd=True))]


def false_jobs(cell, key):
    out = []
    for law in ("B''", "R7'", "R8"):
        out.append(bjob(cell, key, law, 3, dict(dhat_bias=0.02), TAG[law] + "-bias"))
        out.append(bjob(cell, key, law, 3))
    return out


def part_jobs():
    ident = [bjob(LOW, T04, "B''", 6)]
    return {"IDENT": ident, "CTRL": rt_rows(LOW),
            "C05": [bjob(LOW, T04, law, 6) for law in ("R7'", "R8")],
            "EDGE": [bjob(EDGE, T04, law, 6) for law in LAW_KW] + rt_rows(EDGE)[:1],
            "OVEND6": [bjob(OVEND6, T04, law, 3, END_KW[OVEND6]) for law in LAW_KW] + rt_rows(OVEND6, END_KW[OVEND6]),
            "OVEND10": [bjob(OVEND10, T04, law, 3, END_KW[OVEND10]) for law in LAW_KW] + rt_rows(OVEND10, END_KW[OVEND10]),
            "FALSEC": false_jobs(FALSEC, T04), "FALSE50": false_jobs("CL-long", T2)}


def all_jobs8():
    return [j for js in part_jobs().values() for j in js]


def init_worker8(reg):
    R6.init_worker6(reg)
    for j in all_jobs8():
        C.JOBS_BY_FP[j.fp] = j


def load_nf8():
    nf = R6.load_nf6()
    for cell in (OVEND6, OVEND10):
        nf[cell] = nf[KQ.Q]                 # 15.10.4: OV-long-q's floor (the same link, load and T)
    nf[FALSEC] = nf["CL-long"]
    nf[EDGE] = nf[KQ.Q]
    return nf


# ---- reading ------------------------------------------------------------------------------------------------------------------------------
def law_of(j):
    return {"Bpp": "B''", "R7p": "R7'", "R8": "R8"}.get(j.name.split(" | ")[1].split("-")[0])


def g4(rs, k):
    return R5.mean_of(rs, lambda r: (r.get("rev4") or {}).get(k))


def law_onset(r):
    """The start of the first cap_series window holding a tick with y > 1 (window start minus the first overload's start), or None."""
    t0 = (r.get("rev4") or {}).get("ov_t0")
    for t, n, w, age, x, tov, cp, n_on in (r.get("rev4") or {}).get("cap_series") or []:
        if n_on < n and t0 is not None:
            return t - t0
    return None


def gauge_rows8(jobs):
    """Every clamp's bind fraction per row (CLAUDE.md): onset_bind, age_bind, net_bind / first sends, the secant-floor ticks; and the onset witness."""
    L = ["| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for j in jobs:
        rs = C.recs(j)
        if not rs:
            continue
        ot = R5.mean_of(rs, lambda r: sum(r["series"]["ot"][CR.tkey(r["tau"])]) / max(sum(r["series"]["handed"]), 1))
        nb = R5.mean_of(rs, lambda r: (R5.net_of(r).get("bind") or 0) / max(R5.net_of(r).get("n") or 1, 1)) if j.design == "B" else None
        L.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            C.cell_label(j), len(rs), R5.fmt(R5.mean_of(rs, lambda r: r["share_any"])), R5.fmt(ot), R5.fmt(R5.mean_of(rs, lambda r: r["gauges"]["rep_sent"]), 0),
            R5.fmt(R5.mean_of(rs, lambda r: r["gauges"]["dec_units"]), 0), R5.fmt(g4(rs, "onset_tov"), 3), R5.fmt(g4(rs, "onset_bind"), 3), R5.fmt(g4(rs, "age_bind"), 4),
            R5.fmt(g4(rs, "y_max"), 3), R5.fmt(g4(rs, "tov_max"), 3), R5.fmt(g4(rs, "yfloor_ov_n"), 0), R5.fmt(nb, 3), R5.fmt(g4(rs, "w_min_over_c"), 4), R5.fmt(R5.mean_of(rs, law_onset), 1)))
    return L


def read_dom8(cell, builds, base, nf):
    L = ["\n### %s (delta = %g)\n" % (cell, DELTA[cell])]
    L += gauge_rows8([j for _, js in builds for j in js] + base)
    dl, _, best = K.dominance13(cell, builds, base, nf, frozenset())
    L += ["\nDominance (12.3), paired steady window, n = paired seeds:\n"] + dl
    L.append("\n| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |")
    L.append("|---|---|---|---|---|---|---|")
    for (b, bn), v in sorted(best.items()):
        L.append("| %s | %s | %d | %.4g | %.4g | %.4f / %.4f | %.4f / %.4f |" % (b, bn.split(" | ", 1)[1].replace(" | ", "; "), v["n"], v["bar"]["share"], v["bar"]["p50"], float(np.mean(v["xs"]["share"])),
                                                                     float(np.mean(v["ys"]["share"])), float(np.nanmean(np.where(np.isfinite(v["xs"]["p50"]), v["xs"]["p50"], np.nan))),
                                                                     float(np.nanmean(v["ys"]["p50"]))))
    return L, best


def witness_lines(jobs):
    L = ["\nWitness (15.10.4): delivered share of the units handed over in [5.5, 6.0] s, per seed:\n"]
    for j in jobs:
        vals = []
        for r in C.recs(j):
            H = sum(r["series"]["handed"][w] for w in WITNESS_BINS)
            D = sum(r["series"]["deliv"][w] for w in WITNESS_BINS)
            vals.append(D / H if H else float("nan"))
        L.append("- %s: %s (mean %.4f)" % (C.cell_label(j), ", ".join("%.4f" % v for v in vals), float(np.mean(vals)) if vals else float("nan")))
    return L


def whole_lines(jobs, base):
    """Whole-run delivered, build minus the no-queue arm, per seed (15.10.4's last readout)."""
    L = ["\nWhole-run delivered share, build minus the no-queue arm (seed-paired):\n"]
    rb = C.recs(base)
    for j in jobs:
        rs = C.recs(j)
        n = min(len(rs), len(rb))
        d = [rs[s]["share_any"] - rb[s]["share_any"] for s in range(n)]
        L.append("- %s: %s" % (C.cell_label(j), ", ".join("%+.4f" % v for v in d)))
    return L


def read_false(jobs):
    """FALSE cells: per law, biased minus unbiased per seed: whole-run delivered and on time, recovery; and the overload gauges of the biased row."""
    L = gauge_rows8(jobs)
    L += ["\n| law | seed | delivered (bias - none) | on time (bias - none) | recovery (bias - none, s) | ov_frac (bias) | y_max (bias) | tov_max (bias, s) |",
          "|---|---|---|---|---|---|---|---|"]
    for k in range(0, len(jobs), 2):
        a, b = jobs[k], jobs[k + 1]
        ra, rb = C.recs(a), C.recs(b)
        for s in range(min(len(ra), len(rb))):
            wa, wb = CR.whole(ra[s]["series"], ra[s]["tau"]), CR.whole(rb[s]["series"], rb[s]["tau"])
            L.append("| %s | %d | %+.5f | %+.5f | %+.3f | %.4g | %.3f | %.4f |" % (law_of(a), s, wa[0] - wb[0], wa[1] - wb[1], C.rec_of(ra[s]) - C.rec_of(rb[s]),
                                                                  ra[s]["rev4"]["ov_frac"], ra[s]["rev4"].get("y_max") or 0.0, ra[s]["rev4"].get("tov_max") or 0.0))
    return L


IDENT_PRINTED = dict(delivered=0.8094, ontime=0.8094, rep=198, dec=147, resends=9586, net_bind=355353, removed=3600.3, onset_t=9.53, y_max=4.81, wmin=0.1730)


def read_ident(jobs):
    """The stored B'' row of results-rev6.md (CTRL), column for column at its printed precision."""
    L = ["\n## IDENT: B'' at OV-long-c, T = 0.4, against the row printed in results-rev6.md (not scored)\n"] + R5.gauge_rows(LOW, jobs) + gauge_rows8(jobs)
    rs = C.recs(jobs[0])
    ot = R5.mean_of(rs, lambda r: sum(r["series"]["ot"][CR.tkey(r["tau"])]) / max(sum(r["series"]["handed"]), 1))
    got = dict(delivered=round(R5.mean_of(rs, lambda r: r["share_any"]), 4), ontime=round(ot, 4), rep=round(R5.mean_of(rs, lambda r: r["gauges"]["rep_sent"])),
               dec=round(R5.mean_of(rs, lambda r: r["gauges"]["dec_units"])), resends=round(R5.mean_of(rs, lambda r: r["gauges"].get("repair_sends", 0))),
               net_bind=round(R5.mean_of(rs, lambda r: R5.net_of(r).get("bind"))), removed=round(R5.mean_of(rs, lambda r: R5.net_of(r).get("removed")), 1),
               onset_t=round(g4(rs, "onset_t"), 2), y_max=round(g4(rs, "y_max"), 2), wmin=round(g4(rs, "w_min_over_c"), 4))
    bad = [k for k in IDENT_PRINTED if got[k] != IDENT_PRINTED[k]]
    L.append("\nColumn for column against the printed row: %s\n" % ("identical (%d columns)" % len(got) if not bad else "DIFFERENT: %s" % {k: (got[k], IDENT_PRINTED[k]) for k in bad}))
    L.append("Wall time per run (s): %s\n" % ", ".join("%.0f" % r.get("wall_s", 0) for r in rs))
    return L, bad


# ---- the chain ----------------------------------------------------------------------------------------------------------------------------
def run_chain(workers, only=None, upto=None):
    os.makedirs(C.OUT, exist_ok=True)
    reg = dict(smoke={}, out=C.OUT)
    for j in all_jobs8():
        C.JOBS_BY_FP[j.fp] = j
    if os.path.exists(os.path.join(C.OUT, "STOPR8")):
        print("STOPR8 present", flush=True)
        return 1
    nf = load_nf8()
    pj = part_jobs()
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers, initializer=init_worker8, initargs=(reg,)) as pool:
        for part in PARTS:
            if only and part != only:
                continue
            if C.done("DONER8-" + part):
                continue
            jobs = pj[part]
            t0 = time.time()
            C.run_pool(pool, C.tasks_of(jobs), part)
            bad = K.absolutes([j for j in jobs if j.design == "B"])
            lines = []
            if part == "IDENT":
                lines, diff = read_ident(jobs)
                bad += ["IDENT: %s differs from results-rev6" % k for k in diff]
            elif part == "CTRL":
                lines, best = read_dom8(LOW, [("B''", pj["IDENT"])], jobs, nf)
                v = best[("B''", jobs[0].name)]["rds"]
                for k, (c0, b) in CTRL_BAND.items():
                    if abs(v[k]["mean"] - c0) > b:
                        bad.append("CTRL: B'' %s %.4f outside %.4f +- %.4f" % (k, v[k]["mean"], c0, b))
            elif part == "C05":
                lines, _ = read_dom8(LOW, [("B''", pj["IDENT"])] + [(law_of(j), [j]) for j in jobs], pj["CTRL"], nf)
            elif part == "EDGE":
                lines, _ = read_dom8(EDGE, [(law_of(j), [j]) for j in jobs if j.design == "B"], [j for j in jobs if j.design != "B"], nf)
            elif part in ("OVEND6", "OVEND10"):
                cell = OVEND6 if part == "OVEND6" else OVEND10
                bj = [j for j in jobs if j.design == "B"]
                lines, _ = read_dom8(cell, [(law_of(j), [j]) for j in bj], [j for j in jobs if j.design != "B"], nf)
                lines += witness_lines(jobs) + whole_lines(bj, [j for j in jobs if j.design == "rt"][0])
            elif part in ("FALSEC", "FALSE50"):
                lines = ["\n### %s\n" % part] + read_false(jobs)
            lines.append("\n(%s: %d runs, %.0f s wall at %d workers)\n" % (part, sum(j.nseeds for j in jobs), time.time() - t0, workers))
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            if bad:
                with open(os.path.join(C.OUT, "STOPR8"), "w") as f:
                    f.write("%s: %s\n" % (part, bad[:10]))
                print("STOP: %s %s" % (part, bad[:10]), flush=True)
                return 1
            C.marker("DONER8-" + part)
            print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
            if upto and part == upto:
                return 0
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default=None, choices=PARTS)
    ap.add_argument("--upto", default=None, choices=PARTS, help="stop after this part")
    a = ap.parse_args(argv)
    return run_chain(a.workers, a.only, a.upto)


if __name__ == "__main__":
    sys.exit(main())
