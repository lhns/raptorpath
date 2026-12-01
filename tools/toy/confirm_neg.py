"""The negative-result cells and a false reading that happens (three-knobs-revision4.md 15.15), in a fresh store.  Registration: results-neg.md.

    CONFIRM_OUT=<new store> python confirm_neg.py [--workers N] [--only PART]

Parts, in order (each writes DONENEG-<part>; a stop writes STOPNEG and ends the process):

    CAL      not scored: B'' unbiased in the three CL-long drains (delta 0.05 at T = 0.4 and 2, delta 50 at T = 2), 3 seeds; prints the raw-reading series
             and, by 15.15.2's rule, each build's least crossing bias b*.  These are the unbiased rows the FALSE parts reuse.
    IDENT    B'' at OV-long-c, T = 0.4, 6 seeds: results-rev6's printed row, column for column (stop 1)
    CTRL     today's Realtime at delta 0.05 (no-queue arm), 3 seeds; B'' against it must read 15.13.5's band (stop 2)
    NEGF     OV-long-f (delta 0.015, sustained, T = 0.4): B'', R7', R8 and the no-queue arm, 3 seeds each
    NEGG     OV-long-g (delta 0.01): the same
    FALSE1   the edge bias b1 (15.15.3) in the CAL drain it was derived for: each build with and without the bias, 3 seeds
    FALSE2   the bias b2 (15.15.3): the same

Results are appended to results-neg.md (NEG_RESULTS overrides).
"""
import argparse
import math
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import batch3e as B  # noqa: E402
import confirm3e as C  # noqa: E402
import confirm_r8 as R8  # noqa: E402
import confirm_rev5 as R5  # noqa: E402
import toy2  # noqa: E402

RESULTS = os.environ.get("NEG_RESULTS", os.path.join(HERE, "results-neg.md"))
LOW, D05, FALSEC, LAW_KW, TAG = R8.LOW, R8.D05, R8.FALSEC, R8.LAW_KW, R8.TAG
FORM = {"B''": "rev5", "R7'": "rev7p", "R8": "rev8"}
T04, T2 = R8.T04, R8.T2
NEGF, NEGG = "OV-long-f", "OV-long-g"
R8._cell(NEGF, "OV-long", 0.015)
R8._cell(NEGG, "OV-long", 0.01)
DELTA = dict(R8.DELTA, **{NEGF: 0.015, NEGG: 0.01})
R8.DELTA.update(DELTA)                    # confirm_r8's readers key on its DELTA
PARTS = ("CAL", "IDENT", "CTRL", "NEGF", "NEGG", "FALSE1", "FALSE2", "EQ", "RT50", "FRESH1", "FRESH2", "FALSE3")
# The follow-up (15.15.4), registered before these parts run.  FRESH1 / FRESH2 rerun FALSE1 / FALSE2's registered biases unchanged on seeds FRESH_SEEDS, which
# neither CAL nor a scored row used; FALSE3 is the reading-and-cost cell at delta 0.05, T = 2 (b3 = max over CAL seeds of the least bias at which the rule
# sheds a head: 0.335, 0.335, 0.26), on the same fresh seeds.
FRESH_SEEDS = (3, 4, 5)
FALSE3_SET = (FALSEC, T2, 0.335)
DRAINS = (("FALSE-c", FALSEC, T04), ("FALSE-cT2", FALSEC, T2), ("FALSE-50", "CL-long", T2))     # (label, cell, key): the three CL-long drains of CAL
# 15.15.3, fixed after CAL and before any FALSE row: the drain and the bias of each FALSE part
# FALSE1: the delta 0.05, T = 2 drain at b1 = max over seeds of R8's b* (0.178, 0.180, 0.183); FALSE2: the delta 50, T = 2 drain at b2 = max over seeds and builds
# of b* (B'' 0.108, 0.097, 0.107; R7' the same; R8 0.078, 0.097, 0.107).  The delta 0.05, T = 0.4 drain (FALSE-c) has no b* below 0.6 for any build.
FALSE_SET = {"FALSE1": (FALSEC, T2, 0.183), "FALSE2": ("CL-long", T2, 0.108)}


def unbiased(cell, key, law, n=3):
    return R8.bjob(cell, key, law, n)


def biased(cell, key, law, b, n=3):
    return R8.bjob(cell, key, law, n, dict(dhat_bias=b), "%s-bias%g" % (TAG[law], b))


def false_jobs(part):
    s = FALSE_SET[part]
    if s is None:
        return []
    cell, key, b = s
    out = []
    for law in LAW_KW:
        out += [biased(cell, key, law, b), unbiased(cell, key, law)]
    return out


def part_jobs():
    return {"CAL": [unbiased(c, k, "B''") for _, c, k in DRAINS],
            "IDENT": [R8.bjob(LOW, T04, "B''", 6)], "CTRL": R8.rt_rows(LOW)[:1],
            "NEGF": [R8.bjob(NEGF, T04, law, 3) for law in LAW_KW] + R8.rt_rows(NEGF)[:1],
            "NEGG": [R8.bjob(NEGG, T04, law, 3) for law in LAW_KW] + R8.rt_rows(NEGG)[:1],
            "FALSE1": false_jobs("FALSE1"), "FALSE2": false_jobs("FALSE2"),
            "EQ": [rteq(c) for c in (R8.EDGE, NEGF, NEGG)] + [R8.bjob(R8.EDGE, T04, law, 3) for law in LAW_KW],
            "RT50": R8.rt_rows("CL-long") + [unbiased("CL-long", T04, law) for law in LAW_KW],
            "FRESH1": fresh_jobs(FALSE_SET["FALSE1"]), "FRESH2": fresh_jobs(FALSE_SET["FALSE2"]), "FALSE3": fresh_jobs(FALSE3_SET)}


def rteq(cell):
    return R8.rt_rows(cell)[1]


def fresh_jobs(st):
    """Each build with and without the bias, 6 seeds registered; only FRESH_SEEDS run and are read."""
    cell, key, b = st
    out = []
    for law in LAW_KW:
        out += [biased(cell, key, law, b, n=6), unbiased(cell, key, law, n=6)]
    return out


def recs_at(job, seeds):
    out = []
    for s_ in seeds:
        r = C.load(job.fp, s_)
        if r is None:
            break
        r["tau"] = C.tau_of_cell(job.cell)
        out.append(r)
    return out


def read_fresh(jobs, st):
    """Per law and fresh seed: biased minus unbiased (delivered, on time, recovery), the biased row's false clock and y, and the biased recovery."""
    import confirm_read as CR
    cell, key, b = st
    f = lambda v: "-" if v is None else "%.3f" % v          # noqa: E731
    L = ["\n| law | seed | delivered (bias - none) | on time (bias - none) | recovery biased / none (s) | ov_t0 (s) | onset_t (s) | tov_max (s) | y_max (bias) |",
         "|---|---|---|---|---|---|---|---|---|"]
    for k in range(0, len(jobs), 2):
        a, u = jobs[k], jobs[k + 1]
        ra, ru = recs_at(a, FRESH_SEEDS), recs_at(u, FRESH_SEEDS)
        for s_, x, y in zip(FRESH_SEEDS, ra, ru):
            wa, wu = CR.whole(x["series"], x["tau"]), CR.whole(y["series"], y["tau"])
            g = x["rev4"]
            L.append("| %s | %d | %+.5f | %+.5f | %.2f / %.2f | %s | %s | %s | %.3f |" % (R8.law_of(a), s_, wa[0] - wu[0], wa[1] - wu[1], C.rec_of(x), C.rec_of(y),
                                                                                f(g.get("ov_t0")), f(g.get("onset_t")), f(g.get("tov_max")), g.get("y_max") or 0.0))
    return L


def all_jobs_neg():
    return [j for js in part_jobs().values() for j in js]


def init_worker_neg(reg):
    R8.init_worker8(reg)
    for j in all_jobs_neg():
        C.JOBS_BY_FP[j.fp] = j


# ---- 15.15.2: the false-episode rule on the raw-reading series ----------------------------------------------------------------------------
def episode_y(series, form, delta, T, b):
    """15.15.2's three inequalities on one unbiased series at bias b.  Reading: an episode is a run of consecutive bins whose minimum raw reading exceeds
    1 - b.  Duration: in each bin of it t_ov is at least (bin start - episode start); x_bar is the bin's mean x_raw / (1 - b), o_hat and R its means; y is the
    build's own (toy2.ONSET_Y).  Cost: the build's cap w = law(T, R, o_hat, delta, x_bar, t_ov) against the head's largest age a in the bin; a head is shed
    where a >= w, which can happen before y = 1 (w = c / x_bar there).  Returns a dict: y_max, onset (the first bin start with y >= 1), shed_t (the first bin
    start with a >= w), excess (the largest a - w, s; the shed is about lambda * excess units), and eps [(start, end)] of the episodes at least 0.1 s long.
    The series is the unbiased run's, so every readout after shed_t is a prediction from a trace the biased run has left."""
    th = 1.0 - b
    yf = toy2.ONSET_Y.get(form, toy2.onset_y5)
    law = toy2.WAIT_LIMIT_LAWS[form]
    out = dict(y_max=0.0, onset=None, shed_t=None, excess=0.0, eps=[])
    start, last = None, None
    for t, m, n, xm, o, R, a in series:
        if m > th:
            start = t if start is None else start
            last = t + toy2.XRAW_BIN
            xb = max(1.0, xm / th)
            y, _ = yf(max(T - R, 0.0), xb, o, delta, t - start, R)
            w = law(T, R, o, delta, xb, t - start)
            out["y_max"] = max(out["y_max"], y)
            if out["onset"] is None and y >= 1.0:
                out["onset"] = t
            if a >= w:
                out["excess"] = max(out["excess"], a - w)
                if out["shed_t"] is None:
                    out["shed_t"] = t
        else:
            if start is not None and last - start >= 0.1:
                out["eps"].append((start, last))
            start = None
    if start is not None and last - start >= 0.1:
        out["eps"].append((start, last))
    return out


def b_star(series, form, delta, T, step=0.001, hi=0.6):
    """The least bias on a 0.001 grid at which episode_y reaches y = 1 (15.15.2), or None below hi."""
    k = 1
    while k * step < hi:
        if episode_y(series, form, delta, T, k * step)["onset"] is not None:
            return round(k * step, 3)
        k += 1
    return None


def read_cal(jobs):
    L = ["\n### CAL (not scored): the raw reading in the three drains, and each build's least crossing bias b* (15.15.2)\n",
         "| drain | seed | ticks with finite D_hat | x_raw max of bin minima (s from start) | b* B'' | b* R7' | b* R8 | episode at b* R8 (s) |", "|---|---|---|---|---|---|---|---|"]
    for (lab, cell, key), j in zip(DRAINS, jobs):
        d, T = DELTA[cell], key[1]
        for s, r in enumerate(C.recs(j)):
            ser = r["rev4"]["xraw_series"]
            fin = sum(e[2] for e in ser if e[1] > 0.0) / max(sum(e[2] for e in ser), 1)
            top = max(ser, key=lambda e: e[1])
            bs = {law: b_star(ser, FORM[law], d, T) for law in LAW_KW}
            ep = episode_y(ser, "rev8", d, T, bs["R8"])["eps"] if bs["R8"] else []
            L.append("| %s | %d | %.3f | %.4f (%.2f) | %s | %s | %s | %s |" % (lab, s, fin, top[1], top[0], bs["B''"], bs["R7'"], bs["R8"],
                                                                         ", ".join("%.2f-%.2f" % e for e in ep)))
    return L


# ---- the chain ----------------------------------------------------------------------------------------------------------------------------
def run_chain(workers, only=None):
    os.makedirs(C.OUT, exist_ok=True)
    reg = dict(smoke={}, out=C.OUT)
    for j in all_jobs_neg():
        C.JOBS_BY_FP[j.fp] = j
    if os.path.exists(os.path.join(C.OUT, "STOPNEG")):
        print("STOPNEG present", flush=True)
        return 1
    nf = R8.load_nf8()
    for cell in (NEGF, NEGG):
        nf[cell] = nf[R8.KQ.Q]                  # results-r8's reading: OV-long-q's A/A floor (the same link, load and T)
    pj = part_jobs()
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers, initializer=init_worker_neg, initargs=(reg,)) as pool:
        for part in PARTS:
            if only and part != only:
                continue
            if C.done("DONENEG-" + part):
                continue
            jobs = pj[part]
            if not jobs:
                print("%s: not registered yet (FALSE_SET)" % part, flush=True)
                return 1
            t0 = time.time()
            fresh = part in ("FRESH1", "FRESH2", "FALSE3")
            C.run_pool(pool, [(j.fp, s_) for j in jobs for s_ in FRESH_SEEDS] if fresh else C.tasks_of(jobs), part)
            bad = [] if fresh else R8.K.absolutes([j for j in jobs if j.design == "B"])
            lines = []
            if part == "CAL":
                lines = read_cal(jobs)
            elif part == "IDENT":
                lines, diff = R8.read_ident(jobs)
                bad += ["IDENT: %s differs from results-rev6" % k for k in diff]
            elif part == "CTRL":
                lines, best = R8.read_dom8(LOW, [("B''", pj["IDENT"])], jobs, nf)
                v = best[("B''", jobs[0].name)]["rds"]
                for k, (c0, bnd) in R8.CTRL_BAND.items():
                    if abs(v[k]["mean"] - c0) > bnd:
                        bad.append("CTRL: B'' %s %.4f outside %.4f +- %.4f" % (k, v[k]["mean"], c0, bnd))
            elif part in ("NEGF", "NEGG"):
                cell = NEGF if part == "NEGF" else NEGG
                lines, _ = R8.read_dom8(cell, [(R8.law_of(j), [j]) for j in jobs if j.design == "B"], [j for j in jobs if j.design != "B"], nf)
            elif part == "EQ":
                lines = []
                for j in [x for x in jobs if x.design != "B"]:
                    src = [x for x in jobs if x.design == "B"] if j.cell == R8.EDGE else pj["NEGF" if j.cell == NEGF else "NEGG"]
                    bl = [(R8.law_of(x), [x]) for x in src if x.design == "B"]
                    lines += R8.read_dom8(j.cell, bl, [j], nf)[0]
            elif part == "RT50":
                lines = ["\n### RT50: the no-queue and engine-queue arms in the delta 50 drain (CL-long), against the builds' unbiased rows at T = 2 and T = 0.4\n"]
                rows = jobs[:2] + [unbiased("CL-long", key_, law) for key_ in (T2, T04) for law in LAW_KW]
                lines += R8.gauge_rows8(rows)
                lines += ["\n| row | seed | delivered | on time | recovery (s) |", "|---|---|---|---|---|"]
                import confirm_read as CR
                for j in rows:
                    for s_, r in enumerate(C.recs(j)):
                        w = CR.whole(r["series"], r["tau"])
                        lines.append("| %s | %d | %.4f | %.4f | %.2f |" % (C.cell_label(j), s_, w[0], w[1], C.rec_of(r)))
            elif fresh:
                st = FALSE_SET["FALSE1"] if part == "FRESH1" else FALSE_SET["FALSE2"] if part == "FRESH2" else FALSE3_SET
                lines = ["\n### %s (%s, delta %g, T = %g, dhat_bias %g, seeds %s)\n" % (part, st[0], DELTA[st[0]], st[1][1], st[2], FRESH_SEEDS)] + read_fresh(jobs, st)
            else:
                cell, key, b = FALSE_SET[part]
                lines = ["\n### %s (%s, delta %g, T = %g, dhat_bias %g)\n" % (part, cell, DELTA[cell], key[1], b)]
                lines += R8.read_false(jobs) + false_detail(jobs, cell, key, b)
            lines.append("\n(%s: %d runs, %.0f s wall at %d workers)\n" % (part, sum(j.nseeds for j in jobs), time.time() - t0, workers))
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            if bad:
                with open(os.path.join(C.OUT, "STOPNEG"), "w") as f:
                    f.write("%s: %s\n" % (part, bad[:10]))
                print("STOP: %s %s" % (part, bad[:10]), flush=True)
                return 1
            C.marker("DONENEG-" + part)
            print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
    return 0


def false_detail(jobs, cell, key, b):
    """Per biased row and seed: the first overload instant, the false onset (onset_t and its t_ov), the longest clock, y_max, and the witness: the onset bin
    that 15.15.2's rule predicts from the same seed's unbiased series."""
    f = lambda v: "-" if v is None else "%.3f" % v          # noqa: E731
    L = ["\n| law | seed | first false tick ov_t0 (s) | onset_t (s) | onset_tov (s) | tov_max (s) | y_max | predicted onset bin, unbiased series (s) |",
         "|---|---|---|---|---|---|---|---|"]
    for k in range(0, len(jobs), 2):
        a, u = jobs[k], jobs[k + 1]
        law = R8.law_of(a)
        ra, ru = C.recs(a), C.recs(u)
        for s in range(min(len(ra), len(ru))):
            g = ra[s]["rev4"]
            pred = episode_y(ru[s]["rev4"]["xraw_series"], FORM[law], DELTA[cell], key[1], b)["onset"]
            L.append("| %s | %d | %s | %s | %s | %s | %.3f | %s |" % (law, s, f(g.get("ov_t0")), f(g.get("onset_t")), f(g.get("onset_tov")), f(g.get("tov_max")),
                                                                g.get("y_max") or 0.0, f(pred)))
    return L


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default=None, choices=PARTS)
    a = ap.parse_args(argv)
    return run_chain(a.workers, a.only)


if __name__ == "__main__":
    sys.exit(main())
