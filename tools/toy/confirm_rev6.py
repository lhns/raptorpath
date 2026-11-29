"""Build B''' (three-knobs-revision4.md 15): R6 in place of R5, against today's Realtime (both arms), in a fresh store.

    CONFIRM_OUT=<new store> python confirm_rev6.py [--workers 2] [--only PART]

The stage store is not on this host, so every row runs fresh (15.5); the A/A floors are rebuilt from the JSON printed in results-confirm3e.md, results-confirm13.md and
results-confirm13q.md.  Parts, in order (each writes DONE6-<part>; a stop writes STOP6 and ends the process):

    CTRL   B'' at delta 0.05, T = 0.4, 6 seeds; today's Realtime at 0.05, both arms, 3 seeds.  Must reproduce 14.8's reading (stop 1)
    C05    B''' at delta 0.05, T = 0.4, 6 seeds, against CTRL's baselines
    C03    B''' at delta 0.03 (a new row, OV-long-d), T = 0.4, 6 seeds; both Realtime arms at 0.03, 3 seeds
    MID    B''' in OV-long-m (0.1) and OV-long-q (0.118) at T = 0.4, 1, 2, 6 seeds; both Realtime arms, 3 seeds
    OVL    B''' in OV-long (delta 50) at T = 0.4, 6 seeds; both Realtime arms at 50, 3 seeds
    K-OV   B''' and B'' at T = 0.4, 6 seeds (reported only)
    WIT    CL at T = 2, seed 2: B''' and B'' traced, identical (stop 2)
    OVEND  15.7.5: the overload ends mid-run (12 000/s for 20 s, then 8 000/s), delta 0.05, T = 0.4; B''', B'' and both Realtime arms, 3 seeds (reported)
    FALSE  15.7.5: CL-long T = 2 with dhat_bias 0.02 (x_hat reads 2 % high); B''', B'' and unbiased B'', 3 seeds (reported)
    GE     15.7.5: CL-long T = 2 with repair RB (r at R_MAX until 3 s after the outage: the burst-estimate proxy); B''' and B'', 3 seeds (reported)

Results go to results-rev6.md.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import re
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

INF = math.inf
RESULTS = os.environ.get("REV6_RESULTS", os.path.join(HERE, "results-rev6.md"))
B6_KW = dict(K.A_KW, wait_limit=True, wait_limit_form="rev6", clamp_net=True)
B5_KW = R5.BPP_KW
LOW = R5.LOW                                    # OV-long-c, delta 0.05 (14.8)
D03, D03_DELTA = "OV-long-d", 0.03              # 15.5: a row inside the predicted remainder
if D03 not in B.CELLS:
    B.CELLS[D03] = B._copy(B.CELLS, "OV-long")
    B.SWEEP[D03] = B.SWEEP["OV-long"]
    _delta_of6 = B.delta_of
    B.delta_of = lambda cell: D03_DELTA if cell == D03 else _delta_of6(cell)
OVEND, OVEND_KW = "OV-end-c", dict(rate2=8000.0, rate2_t=20.0, n_total=400000)      # 15.7.5
if OVEND not in B.CELLS:
    B.CELLS[OVEND] = B._copy(B.CELLS, "OV-long")
    B.SWEEP[OVEND] = B.SWEEP["OV-long"]
    _delta_of7 = B.delta_of
    B.delta_of = lambda cell: R5.LOW_DELTA if cell == OVEND else _delta_of7(cell)
DELTA = {LOW: R5.LOW_DELTA, D03: D03_DELTA, K.M: K.M_DELTA, KQ.Q: KQ.Q_DELTA, "OV-long": 50.0, OVEND: R5.LOW_DELTA}
PARTS = ("CTRL", "C05", "C03", "MID", "OVL", "K-OV", "WIT", "OVEND", "FALSE", "GE")
T04 = ("lt", 0.4, 0.0)
CTRL_BAND = dict(share=(-0.0055, 0.0005), p50=(-0.053, 0.003))       # 15.5 stop 1: 14.8's stored reading of B'' against the stored arm


# ---- the registry -------------------------------------------------------------------------------------------------------------------------
def bjob(cell, key, kw, tag, nseeds=6, trace_seeds=0):
    return C.CJob("%s | %s | %s" % (cell, tag, B.row_name(key)), cell, "B", key, nseeds, C.mk(cell, key, kw), trace_seeds=trace_seeds)


def rt_rows(cell):
    d = ("rt", DELTA[cell])
    return [C.CJob("%s | rt | %s" % (cell, B.row_name(d)), cell, "rt", d, C.SEEDS_END, C.mk(cell, d, {}, rt_cwnd=True)),
            C.CJob("%s | rteq | %s (engine queue)" % (cell, B.row_name(d)), cell, "rteq", d, C.SEEDS_END, C.mk(cell, d, dict(eq=True), rt_cwnd=True))]


def wit_jobs():
    """CL at T = 2, seed 2 (13.8's live overload tick), traced: B'' and B'''."""
    cell, key = "CL", ("lt", 2.0, 0.0)
    out = []
    for kw, tag in ((B5_KW, "Bpp"), (B6_KW, "Bppp")):
        base = C.mk(cell, key, kw)
        j = C.CJob("%s | %s | %s (traced, seed 2)" % (cell, tag, B.row_name(key)), cell, "B", key, 1, (lambda s, base=base: base(2)), trace_seeds=1)
        j.fp = j.fp + "t2"
        out.append(j)
    return out


MID_T = (0.4, 1.0, 2.0)
T2 = ("lt", 2.0, 0.0)


def ovend_jobs():
    d = ("rt", R5.LOW_DELTA)
    return [bjob(OVEND, T04, dict(B6_KW, **OVEND_KW), "Bppp", 3), bjob(OVEND, T04, dict(B5_KW, **OVEND_KW), "Bpp", 3),
            C.CJob("%s | rt | %s" % (OVEND, B.row_name(d)), OVEND, "rt", d, 3, C.mk(OVEND, d, dict(OVEND_KW), rt_cwnd=True)),
            C.CJob("%s | rteq | %s (engine queue)" % (OVEND, B.row_name(d)), OVEND, "rteq", d, 3, C.mk(OVEND, d, dict(OVEND_KW, eq=True), rt_cwnd=True))]


def false_jobs():
    return [bjob("CL-long", T2, dict(B6_KW, dhat_bias=0.02), "Bppp-bias", 3), bjob("CL-long", T2, dict(B5_KW, dhat_bias=0.02), "Bpp-bias", 3),
            bjob("CL-long", T2, B5_KW, "Bpp", 3)]


def ge_jobs():
    out = []
    for kw, tag in ((B6_KW, "Bppp-RB"), (B5_KW, "Bpp-RB")):
        rb = B.row_builder("CL-long", T2, "RB", **dict(C.common(), **kw))
        out.append(C.CJob("CL-long | %s | %s" % (tag, B.row_name(T2)), "CL-long", "B", T2, 3, (lambda s, rb=rb: C.smoke_fix(rb(s)))))
    return out


def part_jobs():
    return {"CTRL": [bjob(LOW, T04, B5_KW, "Bpp")] + rt_rows(LOW),
            "C05": [bjob(LOW, T04, B6_KW, "Bppp")],
            "C03": [bjob(D03, T04, B6_KW, "Bppp")] + rt_rows(D03),
            "MID": [bjob(c, ("lt", t, 0.0), B6_KW, "Bppp") for c in (K.M, KQ.Q) for t in MID_T] + rt_rows(K.M) + rt_rows(KQ.Q),
            "OVL": [bjob("OV-long", T04, B6_KW, "Bppp")] + rt_rows("OV-long"),
            "K-OV": [bjob("K-OV", T04, B6_KW, "Bppp"), bjob("K-OV", T04, B5_KW, "Bpp")],
            "WIT": wit_jobs(), "OVEND": ovend_jobs(), "FALSE": false_jobs(), "GE": ge_jobs()}


def all_jobs6():
    return [j for js in part_jobs().values() for j in js]


def init_worker6(reg):
    R5.init_worker5(reg)
    for j in all_jobs6():
        C.JOBS_BY_FP[j.fp] = j


# ---- floors -----------------------------------------------------------------------------------------------------------------------------
def json_block(path, after):
    """The first ``` JSON block after the line containing `after` in a results file."""
    txt = open(os.path.join(HERE, path), encoding="utf-8").read()
    i = txt.index(after)
    m = re.search(r"```\s*\n(.*?)\n```", txt[i:], re.S)
    return json.loads(m.group(1))


def load_nf6():
    nf = dict(json_block("results-confirm3e.md", "the A/A floors under build A"))
    nf[K.M] = json_block("results-confirm13.md", "the A/A floors")
    nf[KQ.Q] = json_block("results-confirm13q.md", "the A/A floor")
    nf[LOW] = nf[KQ.Q]                       # 14.8 / 15.5: OV-long-q's floor (the same link, load and T)
    nf[D03] = nf[KQ.Q]
    with open(os.path.join(C.OUT, "nf6.json"), "w") as f:
        json.dump(nf, f, indent=1)
    return nf


# ---- helpers ----------------------------------------------------------------------------------------------------------------------------
def append(lines):
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def stop6(text):
    with open(os.path.join(C.OUT, "STOP6"), "w") as f:
        f.write(text + "\n")
    print("STOP: " + text, flush=True)


def rows_of(jobs, tag):
    return [j for j in jobs if (" | %s | " % tag) in j.name]


def tail6(jobs, delta):
    """15.5: past 1.05 s_b, |w (delta t_ov - c) / (c o) - 1| per cap_series window, with o recovered at the onset as (delta onset_tov - c) / x."""
    errs = []
    for j in jobs:
        for r in C.recs(j):
            sb = r["rev4"].get("onset_tov")
            for t, n, w, age, x, tov, cp, n_on in r["rev4"].get("cap_series") or []:
                if w is None or cp is None or not sb or tov < 1.05 * sb or n_on:
                    continue
                o = (delta * sb - cp) / max(1.0, x)
                errs.append(abs(w * (delta * tov - cp) / (cp * o) - 1.0))
    return errs


def levels(cell, job, base, nf):
    """B''' steady share and p50 against a baseline's paired window (seed means), as 14.5's level readouts."""
    n = min(len(C.recs(job)), len(C.recs(base)))
    xs, ys = C.steady_arrays(cell, C.recs(job, n), C.recs(base, n), n)
    return float(np.mean(xs["share"])), float(np.mean(np.where(np.isfinite(xs["p50"]), xs["p50"], np.nan))), float(np.mean(ys["share"])), float(np.mean(ys["p50"]))


def read_dom6(cell, builds, base, nf):
    L = ["\n## %s (delta = %g; three-knobs-revision4.md 15.5)\n" % (cell, DELTA[cell])]
    L += R5.gauge_rows(cell, [j for _, js in builds for j in js] + base)
    dl, _, best = K.dominance13(cell, builds, base, nf, frozenset())
    L += ["\nDominance (12.3), best finite-T point per build, paired steady window:\n"] + dl
    L.append("\nLevels against the stored-type arm's paired window (seed means):\n")
    L.append("| build | row | steady share | steady p50 | rt share | rt p50 |")
    L.append("|---|---|---|---|---|---|")
    rt = [b for b in base if b.design == "rt"][0]
    for name, js in builds:
        for j in js:
            s, p, rs, rp = levels(cell, j, rt, nf)
            L.append("| %s | %s | %.4f | %.4f | %.4f | %.4f |" % (name, C.cell_label(j), s, p, rs, rp))
    e = tail6([j for name, js in builds if name == "B'''" for j in js if j.key[1] != INF], DELTA[cell])
    if e:
        L.append("\nR6's tail (15.3): |w (delta t_ov - c) / (c o) - 1| per window past 1.05 s_b: %d windows, median %.4f, max %.4f\n" % (len(e), float(np.median(e)), float(np.max(e))))
    return L, best


def read_kov6(jobs):
    L = ["\n## K-OV (reported only, 15.5; whole-run readouts)\n",
         "| build | seeds | delivered | on time within 0.4 s | p50 (whole run) | repairs sent | decoded | net_bind |", "|---|---|---|---|---|---|---|---|"]
    for j in jobs:
        rs = C.recs(j)
        ro = [CR.readouts(r["series"], list(range(len(r["series"]["handed"]))), r["tau"]) for r in rs]
        L.append("| %s | %d | %.4f | %.4f | %.3f | %.1f | %.1f | %s |" % (j.name.split(" | ")[1], len(rs), np.mean([r["share_any"] for r in rs]), np.mean([o["ot"] for o in ro]),
                                                                   np.mean([o["p50"] for o in ro]), np.mean([r["gauges"]["rep_sent"] for r in rs]),
                                                                   np.mean([r["gauges"]["dec_units"] for r in rs]), R5.fmt(R5.mean_of(rs, lambda r: R5.net_of(r).get("bind")), 0)))
    return L


def read_reported(part, jobs):
    """15.7.5: whole-run delivered and on time, recovery, the dequeue sheds and the overload gauges per row; for OVEND also the units handed over in [10, 20] s."""
    L = ["\n## %s (15.7.5, reported only)\n" % part,
         "| row | seeds | whole-run delivered | whole-run on time | [10, 20] s delivered | [10, 20] s p50 | recovery | dequeue sheds | ov_frac | y_max |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for j in jobs:
        rs = C.recs(j)
        wh = [CR.whole(r["series"], r["tau"]) for r in rs]
        mid = [CR.readouts(r["series"], list(range(20, 40)), r["tau"]) for r in rs] if part == "OVEND" else []
        g4 = lambda k: R5.mean_of(rs, lambda r: (r.get("rev4") or {}).get(k))         # noqa: E731
        L.append("| %s | %d | %.4f | %.4f | %s | %s | %s | %s | %s | %s |" % (
            C.cell_label(j), len(rs), np.mean([w[0] for w in wh]), np.mean([w[1] for w in wh]),
            R5.fmt(float(np.mean([m["share"] for m in mid]))) if mid else "-", R5.fmt(float(np.mean([m["p50"] for m in mid])), 3) if mid else "-",
            R5.fmt(R5.mean_of(rs, C.rec_of), 2) if part != "OVEND" else "-", R5.fmt(R5.mean_of(rs, lambda r: r.get("intake_expired_deq")), 0),
            R5.fmt(g4("ov_frac")), R5.fmt(g4("y_max"), 3)))
    if part in ("FALSE", "GE"):
        a, b = jobs[0], jobs[1]
        L.append("\nPer seed, the first row minus the second (whole-run delivered units; dequeue sheds):\n")
        for s in range(min(len(C.recs(a)), len(C.recs(b)))):
            ra, rb = C.recs(a)[s], C.recs(b)[s]
            L.append("- seed %d: delivered %+d, sheds %+d, identical: %s" % (s, ra["delivered"] - rb["delivered"], (ra.get("intake_expired_deq") or 0) - (rb.get("intake_expired_deq") or 0),
                                                                     "yes" if not [x for x in C.ident_diff(rb, ra) if x != "trace"] else "no"))
    return L


# ---- the chain --------------------------------------------------------------------------------------------------------------------------
def run_chain(workers, only=None):
    os.makedirs(C.OUT, exist_ok=True)
    reg = dict(smoke={}, out=C.OUT)
    for j in all_jobs6():
        C.JOBS_BY_FP[j.fp] = j
    if os.path.exists(os.path.join(C.OUT, "STOP6")):
        print("STOP6 present", flush=True)
        return 1
    nf = load_nf6()
    pj = part_jobs()
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers, initializer=init_worker6, initargs=(reg,)) as pool:
        for part in PARTS:
            if only and part != only:
                continue
            if C.done("DONE6-" + part):
                continue
            jobs = pj[part]
            if part == "C05":
                C.run_pool(pool, C.tasks_of(pj["CTRL"]), "CTRL (baselines for C05)")
            t0 = time.time()
            C.run_pool(pool, C.tasks_of(jobs), part)
            bad = K.absolutes([j for j in jobs if j.design == "B"])
            lines = []
            if part == "CTRL":
                lines, best = read_dom6(LOW, [("B''", rows_of(jobs, "Bpp"))], rt_rows(LOW), nf)
                v = best[("B''", rt_rows(LOW)[0].name)]["rds"]
                for k, (c0, b) in CTRL_BAND.items():
                    if abs(v[k]["mean"] - c0) > b:
                        bad.append("CTRL: B'' %s against the stored arm %.4f, outside %.4f +- %.4f: the fresh store does not reproduce 14.8" % (k, v[k]["mean"], c0, b))
            elif part == "C05":
                lines, _ = read_dom6(LOW, [("B''", rows_of(pj["CTRL"], "Bpp")), ("B'''", jobs)], rt_rows(LOW), nf)
            elif part == "C03":
                lines, _ = read_dom6(D03, [("B'''", rows_of(jobs, "Bppp"))], rt_rows(D03), nf)
            elif part == "MID":
                for cell in (K.M, KQ.Q):
                    b6 = [j for j in jobs if j.cell == cell and j.design == "B"]
                    ls, _ = read_dom6(cell, [("B'''", b6)], rt_rows(cell), nf)
                    lines += ls
            elif part == "OVL":
                lines, _ = read_dom6("OV-long", [("B'''", rows_of(jobs, "Bppp"))], rt_rows("OV-long"), nf)
            elif part == "K-OV":
                lines = read_kov6(jobs)
            elif part == "WIT":
                a, b = C.load(jobs[0].fp, 0), C.load(jobs[1].fp, 0)
                d = C.ident_diff(a, b)
                lines = ["\n## WIT (15.5 stop 2): CL at T = 2, seed 2, B'' against B''', traced\n",
                         "identical on every id3e key and the trace: %s; y_max %.4f / %.4f; n_cap_lt_c %s / %s\n" % (
                             "yes" if not d else "NO: %s" % d, a["rev4"].get("y_max") or 0.0, b["rev4"].get("y_max") or 0.0, a["rev4"].get("n_cap_lt_c"), b["rev4"].get("n_cap_lt_c"))]
                if d:
                    bad.append("WIT: B''' differs from B'' where y <= 1: %s" % d)
            elif part in ("OVEND", "FALSE", "GE"):
                lines = read_reported(part, jobs)
            lines.append("\n(%s: %d runs in the part, %.0f s wall at %d workers)\n" % (part, sum(j.nseeds for j in jobs), time.time() - t0, workers))
            append(lines)
            if bad:
                stop6("%s: %s" % (part, bad[:10]))
                return 1
            C.marker("DONE6-" + part)
            print("[%s] %s done" % (time.strftime("%H:%M:%S"), part), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--only", default=None, choices=PARTS)
    a = ap.parse_args(argv)
    return run_chain(a.workers, a.only)


if __name__ == "__main__":
    sys.exit(main())
