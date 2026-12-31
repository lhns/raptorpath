#!/usr/bin/env python3
"""Clause scorer of the whole-design proof (registration reg-triangle-proof, section 5; roadmap meas-triangle-proof).

  proof_score.py score    ROOT --reading R|N [--config FILE] [--stage1-n N]   per-cell clause verdicts, then the overall criterion 2
  proof_score.py addendum ROOT --reading R|N [--config FILE] [--stage1-n N]   the stage-1 -> final-n re-estimate and R per arm/cell

ROOT/pass<N>/ARM (first word A or B), optional ROOT/pass<N>/SESSION (a block name; default s1), rows in
ROOT/pass<N>/<cell>/<row>/ with content.txt, iperf.json, ping.txt, witness.txt (row_witness.py). A row without a witness
line starting WITNESS is VOID: counted, not scored. Cells are the registered names (CELLS below).

Readings (registration section 0, the owner's answer, ONE flag): R scores the Realtime clauses on the rate cells (RT-H-r,
RT-S-r) and reports the rest of Realtime; N scores every Realtime cell. Auto and Bulk cells are the same under both.

Per cell, B - A on arm means, per session block: no contrast compares arms across sessions. The cell contrast is the
row-weighted mean of the per-session B - A differences; its band95 uses the pooled within-(arm, session) sd at
df = rows - 2 x blocks, and is the wider of the session's own and the registered one (CONFIG "sources": sd_src, at
t(2n-2) * sd_src * sqrt(2/n)). Rails read on the point estimate (broken = TRADE) and count as held only when resolved,
band95 <= the rail's margin; otherwise UNRESOLVED (not a pass).

Score (registration section 5): U = ln g - delta ln d + lambda ln sigma at the preset's delta (Realtime 50, Auto 0.5,
Bulk 0.005). Realtime: the content flow (g = its delivered rate, d = its mean one-way delay, lambda = CONFIG lambda_rt).
Auto, Bulk: g = the download, d = the content flow's mean delay, no sigma term (lambda = inf; sigma is clause C5).
Rails: goodput ln(1/0.95); delay ln d_max(delta) with d_max = 1.25 * 0.95^(1/0.5 - 1/delta); ping: the Realtime delay rail.
Verdicts: LOSES (U below A beyond band, or sigma below A beyond band), else TRADE (a rail broken), else UNRESOLVED (a
rail not resolved), else WINS / SAME by U; DOMINATES is WINS with the goodput up and the delay down, each beyond its band.
Exit 0; the overall line says whether criterion 2 holds. Needs content_stream.py (same directory)."""
import argparse
import json
import math
import os
import sys
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import content_stream as cs  # noqa: E402

DELTA = {"realtime": 50.0, "auto": 0.5, "bulk": 0.005}
GP_RAIL = math.log(1 / 0.95)  # owner: goodput >= 0.95 x
MIN_N = 6                      # the 6-vs-6 of direction.md's null bands
N_CAP = 1000
ALPHA = 0.05                   # the registration's declared level, read family-wise (Holm step-down over FAMILY, section 5)


def delay_rail(delta):
    """ln d_max(delta), d_max = 1.25 * 0.95^(1/0.5 - 1/delta) (common brief): Realtime 0.1215, Auto 0.2231, Bulk 10.4."""
    return math.log(1.25) + (1 / 0.5 - 1 / delta) * math.log(0.95)


# cell -> (preset, scored under reading R, scored under N, clause set). AU-H-n: C4 and C5 only (owner 2026-12-27: delay trade reported).
def _c(preset, r, n, clauses=None):
    return {"preset": preset, "R": r, "N": n, "clauses": clauses}


CELLS = {
    "RT-H-n": _c("realtime", False, True), "RT-H-r": _c("realtime", True, True),
    "RT-S-n": _c("realtime", False, True), "RT-S-r": _c("realtime", True, True),
    "RT-1p": _c("realtime", False, True),
    "AU-H-n": _c("auto", True, True, ("C4", "C5")), "AU-H-r": _c("auto", True, True),
    "AU-S-n": _c("auto", True, True), "AU-S-r": _c("auto", True, True),
    "BU-H-n": _c("bulk", True, True), "BU-H-r": _c("bulk", True, True),
    "BU-S-n": _c("bulk", True, True), "BU-S-r": _c("bulk", True, True),
}
CLAUSES = {"realtime": ("C1", "C2", "C3"), "auto": ("C1", "C2", "C4", "C5"), "bulk": ("C1", "C2", "C4", "C5")}


# ---- statistics (no scipy) -------------------------------------------------------------

def _betacf(a, b, x):
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c; c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c; c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return h


def betainc(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbeta) * _betacf(a, b, x) / a
    return 1 - math.exp(lbeta) * _betacf(b, a, 1 - x) / b


def t_cdf(t, df):
    p = 0.5 * betainc(df / 2, 0.5, df / (df + t * t))
    return 1 - p if t > 0 else p


def _bisect(f, lo, hi):
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def t975(df):
    """Two-sided 95 % t quantile (the 0.975 point), exact."""
    return _bisect(lambda t: t_cdf(t, df) - 0.975, 0.0, 1e3)


def _t975_reg(df):
    """The registered n rule's t (Cornish-Fisher series, as the registration's nsize_proof.py); the bands use the exact t975."""
    z = 1.959964
    return z + (z ** 3 + z) / 4 / df + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 / df ** 2 + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / 384 / df ** 3


def tq(p, df):
    """The p-quantile of Student t (p > 0.5), exact."""
    return _bisect(lambda t: t_cdf(t, df) - p, 0.0, 1e4)


def chi2_lower(p, df):
    """The p-quantile of chi-square(df), Wilson-Hilferty (as the registration's nsize_proof.py)."""
    z = NormalDist().inv_cdf(p)
    return df * (1 - 2 / (9 * df) + z * math.sqrt(2 / (9 * df))) ** 3


def sd_upper(sd, df):
    """Upper limit of the 95 % two-sided confidence interval of a sd at df degrees of freedom (chi-square 0.025 point): the
    registration's sd_up."""
    return sd * math.sqrt(df / chi2_lower(0.025, df))


def family_size(reading):
    """Number of tests in the family (section 5): one per scored cell x clause that can stop the proof (C1 C2 C3 C4 C5)."""
    return sum(len(sp["clauses"] or CLAUSES[sp["preset"]]) for sp in CELLS.values() if sp[reading])


def n_for(sd, df, margin, m=1):
    """n rule (registration section 4): the smallest n per arm, not below 6, with t(2n-2) * sd_up * sqrt(2/n) <= margin; None if
    none up to N_CAP (not resolvable)."""
    if not margin or margin <= 0 or sd is None or math.isnan(sd) or df < 1:
        return None
    up = sd_upper(sd, df)
    for n in range(MIN_N, N_CAP + 1):
        t = _t975_reg(2 * n - 2) if m <= 1 else tq(1 - ALPHA / (2 * m), 2 * n - 2)  # m > 1: the family's Bonferroni level, the same one the bands are read at
        if t * up * math.sqrt(2 / n) <= margin:
            return n
    return None


# ---- rows -> cells -------------------------------------------------------------------------------------------------------

def load(root, lam_rt):
    """-> rows[(cell)] = list of {arm, block, pass, row, m}, void list. A row is VOID without a WITNESS witness.txt."""
    rows, void = {}, []
    for pd in sorted(os.listdir(root)):
        pdir = os.path.join(root, pd)
        if not (pd.startswith("pass") and os.path.isdir(pdir)):
            continue
        try:
            arm = open(os.path.join(pdir, "ARM")).read().split()[0]
        except (OSError, IndexError):
            continue
        try:
            block = open(os.path.join(pdir, "SESSION")).read().split()[0]
        except (OSError, IndexError):
            block = "s1"
        for cell in sorted(os.listdir(pdir)):
            cdir = os.path.join(pdir, cell)
            if not os.path.isdir(cdir):
                continue
            for row in sorted(os.listdir(cdir)):
                rd = os.path.join(cdir, row)
                if not os.path.isdir(rd):
                    continue
                try:
                    ok = open(os.path.join(rd, "witness.txt")).read().startswith("WITNESS")
                except OSError:
                    ok = False
                m = cs.row_metrics(rd) if ok else None
                if not m or cell not in CELLS:
                    void.append(rd)
                    continue
                rows.setdefault(cell, []).append({"arm": arm, "block": block, "pass": pd, "row": row, "m": add_u(cell, m, lam_rt)})
    return rows, void


def add_u(cell, m, lam_rt):
    preset = CELLS[cell]["preset"]
    d = DELTA[preset]
    m = dict(m)
    if "d_mean" not in m:
        return m
    if preset == "realtime":
        if "g_kBps" in m or "g_kbps" in m:
            g = m.get("g_kBps", m.get("g_kbps"))
        else:
            g = None
        if g and lam_rt is not None and m.get("sigma", 0) > 0:
            m["u"] = math.log(g) - d * math.log(m["d_mean"]) + lam_rt * math.log(m["sigma"])
            m["ln_g_content"] = math.log(g)
    elif "ln_gp" in m:
        m["u"] = m["ln_gp"] - d * math.log(m["d_mean"])
    return m


def contrast(rs, key, src_sd=None):
    """B - A of metric key over rows rs, by session block. -> dict(diff, band, df, nA, nB, sd, blocks) or None.
    Blocks missing an arm are left out of the contrast (and counted in 'dropped')."""
    by = {}
    for r in rs:
        if key in r["m"]:
            by.setdefault(r["block"], {"A": [], "B": []})[r["arm"]].append(r["m"][key])
    use = {b: v for b, v in by.items() if v["A"] and v["B"]}
    if not use:
        return None
    nA = sum(len(v["A"]) for v in use.values())
    nB = sum(len(v["B"]) for v in use.values())
    groups = [g for v in use.values() for g in (v["A"], v["B"])]
    df = nA + nB - len(groups)
    if df < 1:
        return None
    sse = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups)
    sd = math.sqrt(sse / df)
    w = {b: len(v["A"]) + len(v["B"]) for b, v in use.items()}
    tw = sum(w.values())
    diff = sum(w[b] * (sum(v["B"]) / len(v["B"]) - sum(v["A"]) / len(v["A"])) for b, v in use.items()) / tw
    var = sum(w[b] ** 2 * (1 / len(v["A"]) + 1 / len(v["B"])) for b, v in use.items()) / tw ** 2
    band = t975(df) * sd * math.sqrt(var)
    if src_sd is not None:
        n = min(nA, nB)
        band = max(band, t975(2 * n - 2) * src_sd * math.sqrt(2 / n))
    mean_a = sum(sum(v["A"]) for v in use.values()) / nA
    mean_b = sum(sum(v["B"]) for v in use.values()) / nB
    se = band / t975(df)  # the band's own standard error (the registered sd_src widens it: conservative)
    return {"diff": diff, "band": band, "se": se, "df": df, "nA": nA, "nB": nB, "sd": sd, "blocks": len(use), "dropped": len(by) - len(use), "mean_A": mean_a, "mean_B": mean_b}


def p_below(x, se, df):
    """One-sided p of t = x/se in the lower tail (x = the signed distance from the null edge)."""
    if se <= 0:
        return 0.0 if x < 0 else 1.0
    return t_cdf(x / se, df)


def family_tests(rows, reading, cfg):
    """The tests that can stop the proof, one-sided, per scored cell and clause (the family; registration section 5):
    C1 U below A (LOSES), C5 sigma below A (LOSES), and each rail's breaking: C2 delay above +rail, C3 ping above +rail,
    C4 goodput below -rail. Returns [((cell, clause), p)]."""
    out = []
    for cell, rs in sorted(rows.items()):
        spec = CELLS[cell]
        if not spec[reading]:
            continue
        src = cfg.get("sources", {}).get(cell, {})
        drail = delay_rail(DELTA[spec["preset"]])
        want = spec["clauses"] or CLAUSES[spec["preset"]]
        for cl, key, margin, lower in (("C1", "u", None, None), ("C2", "ln_d_mean", drail, False), ("C3", "ln_ping_p50", drail, False),
                                       ("C4", "ln_gp", GP_RAIL, True), ("C5", "sigma", None, None)):
            if cl not in want:
                continue
            c = contrast(rs, key, src.get(key))
            if c is None:
                continue
            if margin is None:
                p = p_below(c["diff"], c["se"], c["df"])
            elif lower:
                p = p_below(c["diff"] + margin, c["se"], c["df"])
            else:
                p = 1 - p_below(c["diff"] - margin, c["se"], c["df"])
            out.append(((cell, cl), p))
    return out


def holm(tests, alpha=ALPHA):
    """Holm-Bonferroni step-down: -> {"rejected": set of keys, "m": m, "alpha": alpha}. Intervals read at the Bonferroni
    level alpha/m (two-sided alpha/m), the conservative interval matching the step-down's smallest threshold."""
    order = sorted(tests, key=lambda t: t[1])
    m = len(order)
    rej = set()
    for i, (k, p) in enumerate(order):
        if p <= alpha / (m - i):
            rej.add(k)
        else:
            break
    return {"rejected": rej, "m": m, "alpha": alpha}


def adj_band(c, fam):
    """band at the family level: tq(1 - alpha/(2m), df) * se (the plain band without a family)."""
    if fam is None or c is None:
        return None if c is None else c["band"]
    return tq(1 - fam["alpha"] / (2 * fam["m"]), c["df"]) * c["se"]


def rail_clause(c, margin, lower, fam=None, key=None):
    """A rail on a contrast: lower=True means held when diff > -margin (goodput), else held when diff < +margin.
    -> (state, text); state held | broken | unresolved | nodata."""
    if c is None:
        return "nodata", "no rows in both arms"
    held = c["diff"] > -margin if lower else c["diff"] < margin
    band = adj_band(c, fam)
    resolved = band <= margin
    if fam is not None:  # broken = the family's Holm test rejects "within the rail"; a point estimate beyond the rail that the test does not reject is UNRESOLVED
        brk = key in fam["rejected"]
        st = "broken" if brk else ("held" if held and resolved else "unresolved")
    else:
        st = "broken" if not held else ("held" if resolved else "unresolved")
    return st, f"{c['diff']:+.4f} band {band:.4f} rail {'-' if lower else '+'}{margin:.4f} -> {st}"


def score_cell(cell, rs, reading, cfg, fam=None):
    """-> dict(cell, scored, clauses: {name: (state, text)}, verdict, text)"""
    spec = CELLS[cell]
    preset = spec["preset"]
    delta = DELTA[preset]
    scored = spec[reading]
    src = cfg.get("sources", {}).get(cell, {})
    cl = {}
    cU = contrast(rs, "u", src.get("u"))
    cD = contrast(rs, "ln_d_mean", src.get("ln_d_mean"))
    cG = contrast(rs, "ln_gp", src.get("ln_gp"))
    cP = contrast(rs, "ln_ping_p50", src.get("ln_ping_p50"))
    cS = contrast(rs, "sigma", src.get("sigma"))
    drail = delay_rail(delta)
    want = spec["clauses"] or CLAUSES[preset]
    if "C1" in want:
        if cU is None:
            cl["C1"] = ("nodata", "no U (needs content g/sigma and lambda_rt at Realtime, iperf at Auto/Bulk)")
        else:
            bU = adj_band(cU, fam)
            win = cU["diff"] > bU
            lose = (cU["diff"] < -bU) if fam is None else ((cell, "C1") in fam["rejected"])
            cl["C1"] = ("win" if win else "lose" if lose else "same", f"dU {cU['diff']:+.4f} band {bU:.4f} -> {'WIN' if win else 'LOSE' if lose else 'SAME'}")
    if "C2" in want:
        cl["C2"] = rail_clause(cD, drail, lower=False, fam=fam, key=(cell, "C2"))
    if "C3" in want:
        cl["C3"] = rail_clause(cP, drail, lower=False, fam=fam, key=(cell, "C3"))
    if "C4" in want:
        cl["C4"] = rail_clause(cG, GP_RAIL, lower=True, fam=fam, key=(cell, "C4"))
    if "C5" in want:
        if cS is None:
            cl["C5"] = ("nodata", "no sigma rows in both arms")
        else:
            bS = adj_band(cS, fam)
            low = (cS["diff"] < -bS) if fam is None else ((cell, "C5") in fam["rejected"])
            cl["C5"] = ("lose" if low else "ok", f"dsigma {cS['diff']:+.5f} band {bS:.5f} -> {'BELOW A' if low else 'not below'}")
    verdict = None
    if scored:
        states = {k: v[0] for k, v in cl.items()}
        if any(s == "nodata" for s in states.values()):
            verdict = "NODATA"
        elif states.get("C1") == "lose" or states.get("C5") == "lose":
            verdict = "LOSES"
        elif "broken" in states.values():
            verdict = "TRADE"
        elif "unresolved" in states.values():
            verdict = "UNRESOLVED"
        elif states.get("C1") == "win":
            both = cG and cD and cG["diff"] > adj_band(cG, fam) and cD["diff"] < -adj_band(cD, fam)
            verdict = "DOMINATES" if both else "WINS"
        else:
            verdict = "SAME"
    return {"cell": cell, "scored": scored, "clauses": cl, "verdict": verdict,
            "reported": {k: (c and round(c["diff"], 6)) for k, c in (("ln_gp", cG), ("ln_d_mean", cD), ("ln_ping_p50", cP), ("sigma", cS), ("u", cU))}}


def overall(results):
    """Criterion 2 (registration section 5): every scored Realtime cell WINS (or DOMINATES), every scored Auto and Bulk cell
    SAME, WINS or DOMINATES; nothing LOSES, TRADEs, is UNRESOLVED or has no data."""
    bad = []
    for r in results:
        if not r["scored"]:
            continue
        ok = ("WINS", "DOMINATES") if CELLS[r["cell"]]["preset"] == "realtime" else ("SAME", "WINS", "DOMINATES")
        if r["verdict"] not in ok:
            bad.append(f"{r['cell']}={r['verdict']}")
    return not bad, bad


# ---- addendum: stage-1 -> final n, and R -----------------------------------------------------------------------------------

def stage1_rows(rs, n):
    """The first n rows per arm in pass order (the stage-1 rows)."""
    out, seen = [], {"A": 0, "B": 0}
    for r in sorted(rs, key=lambda r: (r["pass"], r["row"])):
        if seen[r["arm"]] < n:
            seen[r["arm"]] += 1
            out.append(r)
    return out


def margins(cell, rs1, cfg):
    """Clause margins per metric for the n rule: rails, and a predicted WIN's low end where it is below the delay rail
    (CONFIG delay_win: {cell: {"gain_ms": g}} -> ln(d_A / (d_A - g)) from stage 1's d_A, or {"ln": x})."""
    preset = CELLS[cell]["preset"]
    d = DELTA[preset]
    out = {}
    want = CELLS[cell]["clauses"] or CLAUSES[preset]
    if "C2" in want:
        out["ln_d_mean"] = delay_rail(d)
    if "C3" in want:
        out["ln_ping_p50"] = delay_rail(d)
    if "C4" in want:
        out["ln_gp"] = GP_RAIL
    w = cfg.get("delay_win", {}).get(cell)
    if w and "C1" in want:
        if "gain_ms" in w:
            a = [r["m"]["d_mean"] for r in rs1 if r["arm"] == "A" and "d_mean" in r["m"]]
            if a:
                dA = sum(a) / len(a)
                if dA > w["gain_ms"]:
                    out["ln_d_mean"] = min(out.get("ln_d_mean", math.inf), math.log(dA / (dA - w["gain_ms"])))
        elif "ln" in w:
            out["ln_d_mean"] = min(out.get("ln_d_mean", math.inf), w["ln"])
    return out


def addendum(rows, reading, cfg, stage1, fam_m=1):
    """-> {cell: {n_have, n_final, topup_per_arm, R: {A, B}}}. n_final = max over the cell's scored clauses of max(n_src, n_own),
    not below 6; a reported cell stays at the floor. None = not resolvable. R per arm = 0.95 x that arm's mean stage-1 iperf
    goodput (Mbit/s) of the same preset and link without a rate (cell X-n for X-r)."""
    out = {}
    for cell, rs in rows.items():
        s1 = stage1_rows(rs, stage1)
        e = {"n_have": {a: sum(1 for r in rs if r["arm"] == a) for a in "AB"}}
        scored = CELLS[cell][reading]
        ns, why = [MIN_N], {}
        if scored:
            mg = margins(cell, s1, cfg)
            src = cfg.get("sources", {}).get(cell, {})
            for k, m in mg.items():
                c = contrast(s1, k)
                n_own = n_for(c["sd"], c["df"], m, fam_m) if c else None
                s = src.get(k)
                n_src = n_for(s, cfg.get("source_df", {}).get(cell, {}).get(k, 10), m, fam_m) if s is not None else MIN_N
                why[k] = {"margin": m, "n_own": n_own, "n_src": n_src}
                if n_own is None or n_src is None:
                    ns = None
                    break
                ns.append(max(n_own, n_src))
        e["n_final"] = max(ns) if ns else None
        e["why"] = why
        e["topup_per_arm"] = None if e["n_final"] is None else max(0, e["n_final"] - min(e["n_have"].values()))
        if cell.endswith("-n"):
            mate = cell[:-2] + "-r"
            if mate in CELLS:
                e["R"] = {a: 0.95 * sum(r["m"]["gp_mbit"] for r in s1 if r["arm"] == a and "gp_mbit" in r["m"]) / max(1, sum(1 for r in s1 if r["arm"] == a and "gp_mbit" in r["m"])) for a in "AB"}
                e["R_for"] = mate
        out[cell] = e
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("score", "addendum"))
    ap.add_argument("root")
    ap.add_argument("--reading", required=True, choices=("R", "N"))
    ap.add_argument("--config", help="JSON: lambda_rt, sources {cell: {metric: sd}}, source_df, delay_win")
    ap.add_argument("--family-alpha", type=float, default=ALPHA, help="family-wise level of the Holm step-down over every LOSES/rail test of the proof (0 = off: each test at 95 %% alone)")
    ap.add_argument("--stage1-n", type=int, default=MIN_N)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.load(open(a.config)) if a.config else {}
    rows, void = load(a.root, cfg.get("lambda_rt"))
    if a.cmd == "addendum":
        res = addendum(rows, a.reading, cfg, a.stage1_n, family_size(a.reading) if a.family_alpha else 1)
        print(json.dumps(res, indent=1, sort_keys=True))
        return 0
    fam = None
    if a.family_alpha:
        fam = holm(family_tests(rows, a.reading, cfg), a.family_alpha)
    results = [score_cell(c, rows[c], a.reading, cfg, fam) for c in CELLS if c in rows]
    ok, bad = overall(results)
    if a.json:
        print(json.dumps({"reading": a.reading, "void": len(void), "cells": results, "criterion2": ok, "failing": bad, "family": fam and {"m": fam["m"], "alpha": fam["alpha"], "rejected": sorted(map(list, fam["rejected"]))}}, indent=1, default=str))
        return 0
    print(f"reading {a.reading}; VOID or unwitnessed rows skipped: {len(void)}; " + (f"family: Holm over {fam['m']} tests at {fam['alpha']}, {len(fam['rejected'])} rejected" if fam else "no family correction"))
    for r in results:
        print(f"{r['cell']:7s} {'scored  ' if r['scored'] else 'reported'} {r['verdict'] or '-'}")
        for k, (st, tx) in sorted(r["clauses"].items()):
            print(f"    {k} {tx}")
    print(f"criterion 2 under reading {a.reading}: {'HOLDS' if ok else 'FAILS ' + ', '.join(bad)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
