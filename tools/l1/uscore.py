#!/usr/bin/env python3
"""Copa's utility at the stage's delta, the break-even price and the GUARD-U line (paper section 9.1, "Scoring a change on the goodput/delay trade"; form offbulk-v3).
The shared module: every scorer adapts its own rows to (group, g, d) triples and calls score(). Nothing here reads a row field or a hint name; the price comes from the caller's stage table.

    u           = ln g - delta * ln d                                per row
    dU_j(ds)    = dln g_j - ds * dln d_j                             per paired group j
    dstar       = median_j dln g_j / median_j dln d_j                printed, never scored
    band(delta) = [delta / K, delta * K]
    rails       : med g_C / med g_B >= F_G, med d_C / med d_B <= d_max(delta) = F_D_AUTO * F_G ** (1/DELTA_A - 1/delta)

An entry is (group, g, d): g <= 0 is a DNF or crash (the worst row), g or d None is unread (dropped). A sign at a price is + or - only at an exact two-sided Wilcoxon signed-rank p <= P_SIGN over
the groups' dU_j, in the direction of the signed-rank sum.

    uscore.py rescore <base-arm> <cand-arm> <delta> <ledger>...   GUARD-U lines per (stage, cell) of offbulk ledgers (P69ROW / P67ROW / P38ROW) or rejoin ledgers (RJROW): the re-score of a stored session"""
import json
import math
import random
import sys

NAMED = {"realtime": 50.0, "auto": 0.5, "bulk": 0.005}      # the dial's named points, paper section 1.2
K = 10.0                                                    # band factor: half the log spacing of the named points (owner 2026-12-09)
F_G = 0.95                                                  # goodput rail, every delta (owner 2026-12-09; the 2026-12-04 Realtime line)
F_D_AUTO, DELTA_A = 1.25, NAMED["auto"]                        # the owner's Auto delay rail 1.25 at the Auto point 0.5: carried along delta at the goodput rail's utility price (owner 2026-12-23)
P_SIGN = 0.05
RT_FLOOR = 0.98                                             # the Realtime goodput floor against the old engine (BL): printed with its bind and implied delta, outside U
N_BOOT, BOOT_SEED = 2000, 4141
EPS = 1e-12


def u(g, d, delta):
    """One row's U, None when it has no readable g or d (g <= 0 is a bad row: the caller ranks it worst)."""
    if g is None or d is None or g <= 0 or d <= 0:
        return None
    return math.log(g) - delta * math.log(d)


def band(delta, k=K):
    return (delta / k, delta * k)


def median(v):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def _bad(g):
    return g is not None and g <= 0


def pairs(base, cand):
    """[(group, (g_b, d_b), (g_c, d_c))] for the groups both arms hold (first entry per group and arm), in sorted group order."""
    b, c = {}, {}
    for grp, g, d in base:
        b.setdefault(grp, (g, d))
    for grp, g, d in cand:
        c.setdefault(grp, (g, d))
    return [(k, b[k], c[k]) for k in sorted(set(b) & set(c), key=str)]


def du(pr, delta):
    """dU_j at price delta for one pair; -inf when only CAND is bad, +inf when only BASE is, None when both are bad or either is unread."""
    (gb, db), (gc, dc) = pr[1], pr[2]
    bb, cb = _bad(gb), _bad(gc)
    if bb and cb:
        return None
    if cb:
        return -math.inf if gb is not None and db is not None else None
    if bb:
        return math.inf if gc is not None and dc is not None else None
    ub, uc = u(gb, db, delta), u(gc, dc, delta)
    return None if ub is None or uc is None else uc - ub


def signed_rank_p(x):
    """Exact two-sided Wilcoxon signed-rank over the nonzero values (midranks of |x|; an infinity ranks largest) -> (p, w_plus - n(n+1)/4). p = 1 for no values."""
    x = [v for v in x if v is not None and v != 0]
    n = len(x)
    if not n:
        return 1.0, 0.0
    order = sorted(range(n), key=lambda i: abs(x[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(x[order[j + 1]]) == abs(x[order[i]]):
            j += 1
        for t in range(i, j + 1):
            ranks[order[t]] = (i + j) / 2 + 1
        i = j + 1
    r2 = [int(round(2 * r)) for r in ranks]
    obs = sum(r for r, v in zip(r2, x) if v > 0)
    dist = {0: 1}
    for r in r2:
        nd = dict(dist)
        for s, c in dist.items():
            nd[s + r] = nd.get(s + r, 0) + c
        dist = nd
    tot = 2 ** n
    ge = sum(c for s, c in dist.items() if s >= obs) / tot
    le = sum(c for s, c in dist.items() if s <= obs) / tot
    return min(1.0, 2 * min(ge, le)), obs / 2 - n * (n + 1) / 4


def sign_at(prs, delta, p_sign=P_SIGN):
    """(sign, p) of the paired dU at price delta: +1 / -1 at p <= p_sign in the signed-rank sum's direction, else 0."""
    p, dev = signed_rank_p([du(pr, delta) for pr in prs])
    if p > p_sign + EPS or dev == 0:
        return 0, p
    return (1 if dev > 0 else -1), p


def logs(prs):
    """The groups' (dln g, dln d) where both rows are readable and live."""
    out = []
    for _, (gb, db), (gc, dc) in prs:
        if None in (gb, db, gc, dc) or min(gb, db, gc, dc) <= 0:
            continue
        out.append((math.log(gc / gb), math.log(dc / db)))
    return out


def dstar(dlng, dlnd):
    """The break-even price dlng / dlnd, None where it does not exist (the axes agree, or one does not move): then the change wins or loses at every price."""
    if dlng is None or dlnd is None or dlnd == 0 or dlng == 0 or (dlng > 0) != (dlnd > 0):
        return None
    return dlng / dlnd


def winning_side(dlng, dlnd):
    """Where CAND wins on the price axis: below | above dstar, every (dominance), never (worse at every price), tie (no move), None (unread)."""
    if dlng is None or dlnd is None:
        return None
    if dstar(dlng, dlnd) is not None:
        return "below" if dlng > 0 else "above"
    if dlng == 0 and dlnd == 0:
        return "tie"
    return "every" if dlng >= 0 and dlnd <= 0 else "never"


def dstar_boot(lg, n_boot=N_BOOT, seed=BOOT_SEED):
    """Whole-group bootstrap of the ratio of medians -> (lo, hi, undefined draws): the 2.5 / 97.5 % points over the draws where dstar exists."""
    if not lg:
        return None, None, 0
    rng = random.Random(seed)
    vals, undef = [], 0
    n = len(lg)
    for _ in range(n_boot):
        s = [lg[rng.randrange(n)] for _ in range(n)]
        d = dstar(median([a for a, _ in s]), median([b for _, b in s]))
        if d is None:
            undef += 1
        else:
            vals.append(d)
    if not vals:
        return None, None, undef
    vals.sort()
    return vals[int(0.025 * (len(vals) - 1))], vals[int(round(0.975 * (len(vals) - 1)))], undef


def classify(signs):
    """The class of the signs at (band low, the stage's delta, band high), mixed signs first (paper 9.1) -> (class, reads) where reads is wins | loses | ties for TRADE, else None."""
    lo, mid, hi = signs
    s = set(signs)
    if 1 in s and -1 in s:
        return "TRADE", {1: "wins", -1: "loses", 0: "ties"}[mid]
    if lo == 1 and hi == 1:
        return "DOMINATES", None
    if lo == -1 and hi == -1:
        return "WORSE", None
    if 1 in s:
        return "WINS-PARTIAL", None
    if -1 in s:
        return "LOSES-PARTIAL", None
    return "SAME", None


def d_max(delta):
    """The delay rail at the price delta: ln d_max = ln F_D_AUTO + ln(1/F_G) * (1/delta - 1/DELTA_A) (paper 9.1). One formula, continuous and decreasing in delta, no clamp."""
    x = math.log(F_D_AUTO) - math.log(F_G) * (1.0 / delta - 1.0 / DELTA_A)
    try:
        return math.exp(x)
    except OverflowError:   # beyond the largest double: the rail is unbounded at that delta
        return math.inf


def rails(base, cand, delta, f_g=F_G):
    """Ratio of medians over the readable live rows (g > 0, d read): {g, d, ok, broken}. The delay rail is d_max(delta)."""
    f_d = d_max(delta)
    gb = median([g for _, g, _ in base if g is not None and g > 0])
    gc = median([g for _, g, _ in cand if g is not None and g > 0])
    db = median([d for _, g, d in base if d is not None and not _bad(g)])
    dc = median([d for _, g, d in cand if d is not None and not _bad(g)])
    rg = None if not gb or gc is None else gc / gb
    rd = None if not db or dc is None else dc / db
    broken = []
    if rg is not None and rg < f_g - EPS:
        broken.append("goodput")
    if rd is not None and rd > f_d + EPS:
        broken.append("delay")
    return {"g": rg, "d": rd, "broken": broken, "ok": not broken and rg is not None and rd is not None}


def score(base, cand, delta, k=K, p_sign=P_SIGN, n_boot=N_BOOT):
    """Everything the GUARD-U line prints, for one stage-cell at the stage's price delta."""
    prs = pairs(base, cand)
    lg = logs(prs)
    dlng = median([a for a, _ in lg])
    dlnd = median([b for _, b in lg])
    lo, hi = band(delta, k)
    sg = [sign_at(prs, x, p_sign) for x in (lo, delta, hi)]
    cls, reads = classify(tuple(s for s, _ in sg))
    ds = dstar(dlng, dlnd)
    blo, bhi, undef = dstar_boot(lg, n_boot) if ds is not None else (None, None, 0)
    wins = winning_side(dlng, dlnd)
    return {"delta": delta, "groups": len(prs), "read": len(lg), "dlng": dlng, "dlnd": dlnd, "dU": None if dlng is None else dlng - delta * dlnd, "p": sg[1][1], "p_lo": sg[0][1], "p_hi": sg[2][1],
            "dstar": ds, "boot": (blo, bhi, undef), "wins": wins, "margin": None if ds is None else max(delta / ds, ds / delta), "band": (lo, hi), "signs": tuple(s for s, _ in sg),
            "class": cls, "reads": reads, "rails": rails(base, cand, delta)}


def _g(x, nd=4, plus=False):
    if x is None:
        return "-"
    if math.isinf(x):
        return "+inf" if x > 0 else "-inf"
    return ("%+.*f" if plus else "%.*f") % (nd, x)


def _num(x):
    """A price for the line: shortest of %g."""
    return "%g" % x


def line(stage, cell, r, extra=""):
    """`GUARD-U stage=.. cell=.. delta=.. ...` (one fact line; deterministic formats)."""
    sym = {1: "+", -1: "-", 0: "0"}
    blo, bhi, undef = r["boot"]
    cls = r["class"]
    if cls == "TRADE":
        cls_s = "TRADE at=%s reads=%s" % (_g(r["dstar"], 3) if r["dstar"] is not None else "none", r["reads"])
    elif cls in ("DOMINATES", "WORSE"):
        cls_s = "%s on=%s..%s" % (cls, _num(r["band"][0]), _num(r["band"][1]))
    else:
        cls_s = cls
    ra = r["rails"]
    rails_s = "ok" if ra["ok"] else ("unread" if not ra["broken"] else "BROKEN-" + "+".join(ra["broken"]))
    return ("GUARD-U stage=%s cell=%s delta=%s groups=%d read=%d dlng=%s dlnd=%s dU=%s p=%s dstar=%s boot=%s..%s undef=%d wins=%s margin=%s band=%s..%s signs=%s p_band=%s/%s class=%s rails=%s g=%s d=%s%s" % (
        stage, cell, _num(r["delta"]), r["groups"], r["read"], _g(r["dlng"], 4, True), _g(r["dlnd"], 4, True), _g(r["dU"], 4, True), _g(r["p"]),
        _g(r["dstar"], 3) if r["dstar"] is not None else "none", _g(blo, 3), _g(bhi, 3), undef, r["wins"] or "-",
        "x%.2f" % r["margin"] if r["margin"] is not None else "-", _num(r["band"][0]), _num(r["band"][1]), "/".join(sym[s] for s in r["signs"]), _g(r["p_lo"]), _g(r["p_hi"]),
        cls_s, rails_s, _g(ra["g"]), _g(ra["d"]), (" " + extra) if extra else ""))


def floor_line(stage, cell, cand, bl, floor=RT_FLOOR):
    """`GUARD-FLOOR` the Realtime goodput floor against the old engine (BL): bind = med g_S / med g_BL - floor, implied delta = ln(g_S/g_BL) / ln(d_S/d_BL) (the price at which CAND and BL tie). unread without BL."""
    if not bl:
        return "GUARD-FLOOR stage=%s cell=%s floor=%.2f bl=unread bind=unread implied_delta=unread" % (stage, cell, floor)
    ra = rails(bl, cand, NAMED["realtime"])   # only the ratios are read here, not the rail verdict
    rg, rd = ra["g"], ra["d"]
    imp = None if rg is None or rd is None else dstar(math.log(rg), math.log(rd))
    return "GUARD-FLOOR stage=%s cell=%s floor=%.2f s_over_bl=%s bind=%s holds=%s d_over_bl=%s implied_delta=%s" % (
        stage, cell, floor, _g(rg), _g(None if rg is None else rg - floor, 4, True), "-" if rg is None else ("yes" if rg >= floor - EPS else "no"), _g(rd), _g(imp, 3) if imp is not None else "none")


def envelope(base_pts, cand_pts, ds, n_boot=N_BOOT, seed=BOOT_SEED):
    """U*(ds) per build: the max over ladder points of the median U at price ds; points {label: [(group, g, d)]} per build, the same labels on both.
    -> {base, cand, d, lo, hi} with a whole-group bootstrap of d = U*_cand - U*_base: each point's own groups are drawn with replacement, one draw per point shared by both builds, and the max is taken inside the draw."""
    def ubyg(ent):
        out = {}
        for grp, g, d in ent:
            out.setdefault(grp, u(g, d, ds))
        return out
    labels = sorted(set(base_pts) | set(cand_pts))
    ub = {lab: ubyg(base_pts.get(lab, [])) for lab in labels}
    uc = {lab: ubyg(cand_pts.get(lab, [])) for lab in labels}
    groups = {lab: sorted(set(ub[lab]) | set(uc[lab]), key=str) for lab in labels}

    def ustar(us_, pick):
        best = None
        for lab in labels:
            m = median([us_[lab].get(x) for x in pick[lab]])
            if m is not None and (best is None or m > best):
                best = m
        return best
    b, c = ustar(ub, groups), ustar(uc, groups)
    rng = random.Random(seed)
    draws = []
    for _ in range(n_boot if any(groups.values()) else 0):
        pick = {lab: [groups[lab][rng.randrange(len(groups[lab]))] for _ in groups[lab]] for lab in labels}
        bb, cc = ustar(ub, pick), ustar(uc, pick)
        if bb is not None and cc is not None:
            draws.append(cc - bb)
    draws.sort()
    lo = draws[int(0.025 * (len(draws) - 1))] if draws else None
    hi = draws[int(round(0.975 * (len(draws) - 1)))] if draws else None
    return {"base": b, "cand": c, "d": None if b is None or c is None else c - b, "lo": lo, "hi": hi}


# ---- the stored-session re-score: generic row adapters (offbulk and rejoin-style ledgers) ------------------------------------------------------------
def _rows(path):
    out = []
    for ln in open(path, encoding="utf-8", errors="replace"):
        for p in ("P69ROW ", "P67ROW ", "P38ROW ", "RJROW "):
            if ln.startswith(p):
                out.append(json.loads(ln[len(p):]))
    return out


def entry(r):
    """(group, g, d) of a stored row: offbulk rows (mbps, w69 inorder_mean_ms / inorder_mean) or rejoin-style rows (goodput, inorder_ms / inorder_mean)."""
    w = r.get("w69") or r.get("w67") or {}
    live = r.get("status", "LIVE") in ("LIVE", "VALID")
    if not live and r.get("status") not in ("VOID-RC", "NO_DATA"):
        return None
    if r.get("dnf") or r.get("status") in ("VOID-RC", "NO_DATA"):
        g = 0.0
    else:
        g = r.get("mbps", r.get("goodput"))
    d = w.get("inorder_mean_ms")
    for k in ("inorder_mean", "inorder_ms", "inorder_delay_mean"):
        if d is None:
            d = r.get(k)
    if isinstance(d, dict):
        d = d.get("mean")
    return ((str(r.get("seed")), str(r.get("rep"))), g, d)


def rescore(paths, base_arm, cand_arm, delta, out=print):
    rows = [r for p in paths for r in _rows(p)]
    final = {}
    for r in rows:      # the last row of a slot (a replacement supersedes its void)
        final[(r.get("stage"), r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep")))] = r
    keys = sorted({(r.get("stage") or "-", r.get("cell") or "-") for r in final.values()})
    for s, c in keys:
        arm = lambda a: [e for r in final.values() if (r.get("stage") or "-", r.get("cell") or "-", r.get("arm")) == (s, c, a) for e in [entry(r)] if e is not None]      # noqa: E731
        b, cd = arm(base_arm), arm(cand_arm)
        if b and cd:
            out(line(s, c, score(b, cd, delta)))
    return 0


def main(argv):
    if len(argv) < 5 or argv[0] != "rescore":
        print(__doc__)
        return 2
    return rescore(argv[4:], argv[1], argv[2], float(argv[3]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
