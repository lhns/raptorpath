#!/usr/bin/env python3
"""Seat calibration, Part 1 scorer (docs/derivations/seat-calibration-registration.md section 3): host side, numpy. The K1 ledger's final rows give the 12 x 6 table (group x position) of each of the six
clauses (log for goodput, cpu_cli/GB, cpu_srv/GB, inorder_delay_mean; raw coded_share; log1p ldm[2]); each table is centred on its group means and its position means, and SS = the sum over the levels of a label of
the squared mean of the centred values with that label. Three tests, one reference set:
  copy      the 6 copies (paths), pooled over both installs
  interaction  the copy x install interaction: sum over the 6 copies of (install-1 cell mean - install-2 cell mean)^2 of the centred values (groups 0-5 install 0, groups 6-11 install 1; 6 groups a cell)
  position  the 6 positions, centred on group and COPY means instead (the table by group x copy)
Reference set = exactly the design's draw: within each group the labels reassigned by a permutation of the six (6!^12), 100 000 draws of `random.Random(4141)`, the SAME draws for the six clauses and the three tests.
One p per clause (the observed statistic is one of the B + 1 draws, as seatcal_power.py); the family p = the min-p over the six clauses calibrated on the same draws (the form's rank-minp construction).
Also reported, not tested: variance components (method of moments, in row-sd units: the residual sd of the group x copy table), the per-copy and per-(copy, install) means, the copy x position goodput table,
the wire window share per copy. `power_family_p` is seatcal_power.py's size / power logic (same statistic, same ranking), checked against that file by test_seatcal_score.py.

    seatcal_score.py part1 <K1 ld.log> [--draws N]      the report (UNSCOREABLE, rc 2, on an incomplete table or a void left standing)
    seatcal_score.py power NSIM B SEED                 seatcal_power.py's table of rejection rates (the registration's section 3 table), from this module
The report text is stable: same ledger and draws, same bytes."""
import json
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rows as rw  # noqa: E402
import plan_seatcal as pl  # noqa: E402

DRAWS = 100000
DRAW_SEED = 4141
CLAUSES = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean", "coded_share", "ldm[2]")
LOG_CLAUSES = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean")
TESTS = ("copy", "interaction", "position")
ALPHA = 0.05
TIE = 1e-12
G, K = pl.REGISTERED_GROUPS, len(pl.COPIES)

_PERMS = {}


def draws(g, k, b, seed=DRAW_SEED):
    """(b, g, k) int8: for each draw and group a permutation of range(k), `random.Random(seed)`, draws in order, groups in order, `shuffle` in place of a fresh list: the same draws for every clause and test."""
    key = (g, k, b, seed)
    if key not in _PERMS:
        rng = random.Random(seed)
        out = np.empty((b, g, k), dtype=np.int8)
        for i in range(b):
            for j in range(g):
                p = list(range(k))
                rng.shuffle(p)
                out[i, j] = p
        _PERMS[key] = out
    return _PERMS[key]


def centre(y):
    """Centre a (group, column) table on its group means then its column means."""
    y = y - y.mean(1, keepdims=True)
    return y - y.mean(0, keepdims=True)


def stat_many(yc, lp, nl, cnt, chunk=20000, inter=False):
    """yc (g, k) centred values, lp (b, g, k) integer labels of each cell, cnt (nl,) the cells per label -> (b,) the sum over labels of the squared label means.
    inter: the labels are copy + K * install (nl = 2K) and the statistic is the sum over copies of (install-0 cell mean - install-1 cell mean)^2."""
    out = np.empty(lp.shape[0])
    for a in range(0, lp.shape[0], chunk):
        c = lp[a:a + chunk].astype(np.int64)
        n = c.shape[0]
        idx = (c + nl * np.arange(n)[:, None, None]).ravel()
        w = np.broadcast_to(yc, c.shape).ravel()
        tot = np.bincount(idx, weights=w, minlength=n * nl).reshape(n, nl)
        m = tot / cnt
        out[a:a + n] = ((m[:, :K] - m[:, K:]) ** 2).sum(1) if inter else (m ** 2).sum(1)
    return out


def family_from_perms(ycs, lab, nl, perms, inter=False):
    """ycs: list of centred (g, k) tables sharing the observed labelling `lab` (g, k); perms (b, g, k) the within-group permutations. -> (family p, per-clause p, per-clause observed SS).
    Index 0 of each statistic vector is the observed labelling, 1..b the draws (seatcal_power.family_p's layout); p[c, b] = the share of the b + 1 draws at least as large as draw b; the family p = the share of draws
    whose min over clauses is at most the observed min."""
    lp = np.take_along_axis(np.broadcast_to(lab, perms.shape), perms.astype(np.int64), 2)
    cnt = np.array([(lab == i).sum() for i in range(nl)], dtype=float)
    s = np.stack([np.concatenate([[stat_many(y, lab[None], nl, cnt, inter=inter)[0]], stat_many(y, lp, nl, cnt, inter=inter)]) for y in ycs])      # (nc, b + 1)
    n = s.shape[1]
    p = np.empty_like(s)
    for c in range(s.shape[0]):
        srt = np.sort(s[c])
        p[c] = (n - np.searchsorted(srt, s[c] - TIE, side="left")) / float(n)
    mn = p.min(0)
    return float((mn <= mn[0] + TIE).mean()), p[:, 0], s[:, 0]


def power_family_p(ycs, lab, nl, rng, b, inter=False):
    """seatcal_power.family_p: the permutations come from numpy's `np.argsort(rng.random((b, g, k)), axis=2)` (rng a numpy Generator). -> (family p, per-clause p)."""
    g, k = lab.shape
    perms = np.argsort(rng.random((b, g, k)), axis=2)
    fp, pc, _ = family_from_perms(ycs, lab, nl, perms, inter)
    return fp, pc


def power_one(rng, b, copy_sd, nclauses, kind="copy", pos_sd=0.0, reinstall=True, test="copy", nc=6):
    """seatcal_power.one: one simulation; kind copy | inst (install-bound), test copy | interaction | position. -> the family p."""
    lab = np.array([rng.permutation(K) for _ in range(G)])
    half = (np.arange(G) >= 6).astype(int) if reinstall else np.zeros(G, int)
    ycs, yps = [], []
    for c in range(nc):
        act = c < nclauses
        e = rng.normal(0, copy_sd if act else 0, (2, K))
        ee = e[0] if kind == "copy" else e[half[:, None], lab]
        eff = ee[lab] if kind == "copy" else ee
        se = np.linspace(-1, 1, K) * pos_sd / 0.7071 if pos_sd else np.zeros(K)
        y = rng.normal(0, 1, (G, K)) + rng.normal(0, 1, (G, 1)) + eff + se[None, :]
        ycs.append(centre(y))
        yps.append(centre(np.take_along_axis(y, np.argsort(lab, axis=1), 1)))
    if test == "copy":
        return power_family_p(ycs, lab, K, rng, b)[0]
    if test == "interaction":
        return power_family_p(ycs, lab + K * half[:, None], 2 * K, rng, b, inter=True)[0]
    return power_family_p(yps, np.argsort(lab, axis=1), K, rng, b)[0]


# ── the ledger -> the tables ──
def load(path):
    rows = []
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for ln in f:
            if ln.startswith("P69ROW "):
                rows.append(json.loads(ln[7:].rstrip("\r\n")))
    return rows


def transform(clause, v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        raise pl.Unscoreable(f"a final row has no {clause} value")
    if clause in LOG_CLAUSES:
        if v <= 0:
            raise pl.Unscoreable(f"{clause} = {v}: no logarithm")
        return math.log(v)
    if clause == "ldm[2]":
        return math.log1p(v)
    return float(v)


def raw_value(row, clause):
    return (row.get("law") or {}).get("ldm[2]") if clause == "ldm[2]" else rw.clause_value(row, clause)


def tables(final, ngroups=None):
    """final: the scored rows (plan_seatcal.final_rows). -> dict: y (nc, g, k) transformed values by (group, position), raw (nc, g, k), lab (g, k) copy index of each cell, half (g,) the install index,
    rows (g, k) the row objects."""
    ng = ngroups or pl.N_GROUPS
    lab = np.full((ng, K), -1)
    rows = [[None] * K for _ in range(ng)]
    for r in final:
        g, pos = pl.row_group("K1", r), r.get("sc_position")
        if pos is None:
            raise pl.Unscoreable(f"row {r.get('arm')} of group {g} has no position")
        lab[g, pos] = pl.COPIES.index(r["arm"])
        rows[g][pos] = r
    if (lab < 0).any() or any(sorted(lab[g]) != list(range(K)) for g in range(ng)):
        raise pl.Unscoreable("the table is not 12 groups of six copies in six positions")
    y = np.array([[[transform(c, raw_value(rows[g][p], c)) for p in range(K)] for g in range(ng)] for c in CLAUSES])
    raw = np.array([[[raw_value(rows[g][p], c) for p in range(K)] for g in range(ng)] for c in CLAUSES], dtype=float)
    half = np.array([pl.install_of(g) for g in range(ng)])
    return {"y": y, "raw": raw, "lab": lab, "half": half, "rows": rows}


def three_tests(t, perms):
    """-> {test: (family p, per-clause p array, observed SS array)} on the three tests."""
    y, lab, half = t["y"], t["lab"], t["half"]
    ng = lab.shape[0]
    ycs = [centre(y[c]) for c in range(y.shape[0])]
    out = {"copy": family_from_perms(ycs, lab, K, perms), "interaction": family_from_perms(ycs, lab + K * half[:, None], 2 * K, perms, inter=True)}
    order = np.argsort(lab, axis=1)      # order[g, copy] = the position of the copy
    yps = [centre(np.take_along_axis(y[c], order, 1)) for c in range(y.shape[0])]
    out["position"] = family_from_perms(yps, order, K, perms)
    return out


def variance_components(y, lab, half):
    """Method of moments on the (group, copy) table of one clause: -> dict of sds in the units of the residual sd (the row sd): group, copy, copy x install, with the residual sd itself.
    MS terms of the balanced two-way table; the residual holds the copy x install term, which is read from the (copy, install) cell means (n groups a cell: E[MS_ci] = resid / n + var_ci)."""
    ng = lab.shape[0]
    z = np.take_along_axis(y, np.argsort(lab, axis=1), 1)      # (g, copy)
    gm, cm, m = z.mean(1), z.mean(0), z.mean()
    ms_g = K * ((gm - m) ** 2).sum() / (ng - 1)
    ms_c = ng * ((cm - m) ** 2).sum() / (K - 1)
    res = z - gm[:, None] - cm[None, :] + m
    ms_r = (res ** 2).sum() / ((ng - 1) * (K - 1))
    ni = [(half == i).sum() for i in (0, 1)]
    out = {"resid": math.sqrt(ms_r)}
    if min(ni) < 1 or ms_r <= 0:
        return {**out, "group": float("nan"), "copy": float("nan"), "copy_x_install": float("nan")}
    cell = np.array([[z[half == i, c].mean() for c in range(K)] for i in (0, 1)])      # (install, copy)
    n = float(np.mean(ni))
    inter = cell - cell.mean(1, keepdims=True) - cell.mean(0, keepdims=True) + cell.mean()
    ms_ci = (inter ** 2).sum() / (K - 1)      # the copy x install interaction of the cell means (K - 1 d.f.), in cell-mean units
    var_g = max(0.0, (ms_g - ms_r) / K)
    var_c = max(0.0, (ms_c - ms_r) / ng)
    var_ci = max(0.0, ms_ci - ms_r / n)
    s = out["resid"]
    return {**out, "group": math.sqrt(var_g) / s, "copy": math.sqrt(var_c) / s, "copy_x_install": math.sqrt(var_ci) / s}


def readings(p):
    """The section-6 readings of the three family p: copy and position are the two findings; an interaction without copy is a note, never a finding."""
    hit = {n: p[n] <= ALPHA for n in TESTS}
    out = []
    if hit["copy"] and hit["interaction"]:
        out.append("SEATCAL-READING changed-at-reinstall: copy-bound effect that changed at the re-install (aliased with first vs second half of the session)")
    elif hit["copy"]:
        out.append("SEATCAL-READING copy-bound: persisted or not separable from the re-install")
    if hit["position"]:
        out.append("SEATCAL-READING position")
    if not hit["copy"] and not hit["position"]:
        out.append("SEATCAL-READING none: not detected at the stated power (section 6); Part 2 still decides")
    if hit["interaction"] and not hit["copy"]:
        out.append("SEATCAL-NOTE interaction alone: reported, not a finding")
    return out


def fmt(x, nd=4):
    return "nan" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def report(final, b=DRAWS, out=print):
    """The Part 1 report for the final rows of K1: -> {test: family p} (or raises Unscoreable)."""
    t = tables(final)
    perms = draws(t["lab"].shape[0], K, b)
    res = three_tests(t, perms)
    ng = t["lab"].shape[0]
    import platform
    out(f"SEATCAL-ENV python={platform.python_version()} numpy={np.__version__}")
    out(f"SEATCAL-PART1 groups={ng} rows={ng * K} draws={b} seed={DRAW_SEED} clauses={' '.join(CLAUSES)}")
    out("SEATCAL-PART1 values: log goodput, cpu_cli/GB, cpu_srv/GB, inorder_delay_mean; raw coded_share; log1p ldm[2]; centred on group and position means (position test: group and copy means)")
    for name in TESTS:
        fp, pc, ss = res[name]
        out(f"SEATCAL-FAMILY {name} p={fmt(fp)} {'<= ' + str(ALPHA) + ' HIT' if fp <= ALPHA else '> ' + str(ALPHA)}")
        out(f"SEATCAL-CLAUSE {name} " + " ".join(f"{c}:p={fmt(p)},SS={ss_:.6g}" for c, p, ss_ in zip(CLAUSES, pc, ss)))
    for line in readings({n: res[n][0] for n in TESTS}):
        out(line)
    y, lab, half = t["y"], t["lab"], t["half"]
    for c, name in enumerate(CLAUSES):
        vc = variance_components(y[c], lab, half)
        out(f"SEATCAL-VARCOMP {name} resid_sd={vc['resid']:.6g} group={fmt(vc['group'], 3)} copy={fmt(vc['copy'], 3)} copy_x_install={fmt(vc['copy_x_install'], 3)} (sd in residual-sd units, method of moments)")
    for c, name in enumerate(CLAUSES):
        z = np.take_along_axis(y[c] - y[c].mean(1, keepdims=True), np.argsort(lab, axis=1), 1)      # (g, copy), group-centred
        out(f"SEATCAL-COPYMEANS {name} " + " ".join(f"{pl.COPIES[i]}={z[:, i].mean():+.4f}" for i in range(K)))
        out(f"SEATCAL-CELLMEANS {name} " + " ".join(f"{pl.COPIES[i]}/i{h}={z[half == h, i].mean():+.4f}" for i in range(K) for h in (0, 1) if (half == h).any()))
    raw_g = t["raw"][0]
    gc = raw_g - raw_g.mean(1, keepdims=True)      # group-centred goodput by (group, position)
    out("SEATCAL-GOODPUT copy x position (group-centred Mbit/s, mean of the cells; '.' no cell)")
    for i in range(K):
        cells = []
        for p in range(K):
            v = [gc[g, p] for g in range(ng) if lab[g, p] == i]
            cells.append(f"{np.mean(v):+8.3f}" if v else "       .")
        out(f"SEATCAL-GOODPUT {pl.COPIES[i]} " + " ".join(cells))
    shares = {}
    for g in range(ng):
        for p in range(K):
            shares.setdefault(pl.COPIES[lab[g, p]], []).append(t["rows"][g][p].get("twin_share"))
    out("SEATCAL-WIRE-SHARE (median windowed share per copy; None = unread) " + " ".join(f"{c}={_med(shares.get(c, []))}" for c in pl.COPIES))
    return {n: res[n][0] for n in TESTS}


def _med(v):
    v = sorted(x for x in v if isinstance(x, (int, float)))
    if not v:
        return "None"
    return f"{(v[len(v) // 2] if len(v) % 2 else 0.5 * (v[len(v) // 2 - 1] + v[len(v) // 2])):.4f}"


def score_ledger(path, b=DRAWS, out=print):
    try:
        final = pl.final_rows("K1", load(path))
        return report(final, b, out)
    except pl.Unscoreable as e:
        out(f"SEATCAL-PART1 UNSCOREABLE {e}")
        return None


def power_table(nsim, b, seed, out=print):
    """seatcal_power.py's main loop through this module (the same rows, the same rng use)."""
    rng = np.random.default_rng(seed)
    out("seatcal_power.py nsim=%d B=%d seed=%d; rejection rate of family p <= 0.05 (se <= %.3f)" % (nsim, b, seed, 0.5 / nsim ** 0.5))
    rows = [("null", "copy", 0.0, 0, 0.0), ("copy-bound 0.5, 1 clause", "copy", 0.5, 1, 0.0), ("copy-bound 0.5, 3 clauses", "copy", 0.5, 3, 0.0),
            ("copy-bound 0.9, 1 clause", "copy", 0.9, 1, 0.0), ("copy-bound 0.9, 3 clauses", "copy", 0.9, 3, 0.0),
            ("install-bound 0.5, 3 clauses", "inst", 0.5, 3, 0.0), ("install-bound 0.9, 3 clauses", "inst", 0.9, 3, 0.0),
            ("null + position effect sd 0.5", "copy", 0.0, 0, 0.5), ("copy-bound 0.5, 3 clauses + position sd 0.5", "copy", 0.5, 3, 0.5)]
    for name, kind, sd, nc, ps in rows:
        r = {t: np.mean([power_one(rng, b, sd, nc, kind, ps, True, t) <= 0.05 for _ in range(nsim)]) for t in ("copy", "interaction", "position")}
        out("%-46s copy6 %.2f  interaction %.2f  position %.2f" % (name, r["copy"], r["interaction"], r["position"]))


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "part1" and len(argv) >= 2:
        b = int(argv[argv.index("--draws") + 1]) if "--draws" in argv else DRAWS
        return 0 if score_ledger(argv[1], b) else 2
    if argv[0] == "power" and len(argv) >= 4:
        power_table(int(argv[1]), int(argv[2]), int(argv[3]))
        return 0
    print(f"unknown command {argv[0]}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
