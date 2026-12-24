#!/usr/bin/env python3
"""uscore.py (paper 9.1): absolute values on the design note's two examples, the no-dstar dominance case, the rails, every class boundary, the paired test's grain, the Realtime floor line and the
envelope. Exit code = number of failures."""
import hermetic  # noqa: F401
import itertools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uscore as us  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)))
    if not cond:
        FAILS.append(name)


def near(a, b, tol=5e-4):
    return a is not None and b is not None and abs(a - b) <= tol


def arms(gb, db, gc, dc, n=12, jitter=0.0):
    """n groups (two seeds, six reps), every BASE row (gb, db) and CAND row (gc, dc); jitter spreads CAND by a group-dependent relative step (no ties)."""
    keys = [(s, str(r)) for s in ("42", "7") for r in range(1, n // 2 + 1)]
    base = [(k, gb, db) for k in keys]
    cand = [(k, gc * (1 + jitter * i), dc * (1 + jitter * i)) for i, k in enumerate(keys)]
    return base, cand


# ---- the named points (paper 1.2) and the band --------------------------------------------------------------------------------------------------------
check("named points: Realtime 50, Auto 0.5, Bulk 0.005 (paper 1.2)", us.NAMED == {"realtime": 50.0, "auto": 0.5, "bulk": 0.005}, us.NAMED)
check("band k = 10 at Auto: 0.05 .. 5", us.band(0.5) == (0.05, 5.0), us.band(0.5))
check("band at Realtime: 5 .. 500", us.band(50.0) == (5.0, 500.0))
check("band at Bulk: 0.0005 .. 0.05", near(us.band(0.005)[0], 0.0005, 1e-12) and near(us.band(0.005)[1], 0.05, 1e-12))
check("rails: f_g 0.95, Auto delay rail 1.25 at delta 0.5", (us.F_G, us.F_D_AUTO, us.DELTA_A) == (0.95, 1.25, 0.5))
check("u = ln g - delta ln d", near(us.u(100.0, 34.4, 50.0), math.log(100.0) - 50 * math.log(34.4), 1e-12))
check("u of a bad row (g <= 0) or an unread d is None", us.u(0.0, 30.0, 0.5) is None and us.u(90.0, None, 0.5) is None)

# ---- example 1: Realtime, +12 % goodput for +2.6 ms on 34.4 ms -----------------------------------------------------------------------------------------
b, c = arms(100.0, 34.4, 112.0, 37.0)
r1 = us.score(b, c, 50.0)
check("ex1: dln g = ln 1.12 = 0.1133", near(r1["dlng"], 0.11333), r1["dlng"])
check("ex1: dln d = ln(37.0/34.4) = 0.0729", near(r1["dlnd"], 0.07286), r1["dlnd"])
check("ex1: dstar = 1.555 (~1.6)", near(r1["dstar"], 1.5554), r1["dstar"])
check("ex1: dU at 50 = -3.530 (computed from the stated inputs; the note's -3.3 is a measured value)", near(r1["dU"], -3.5297), r1["dU"])
check("ex1: wins below dstar, margin x32.1", r1["wins"] == "below" and near(r1["margin"], 32.146, 5e-3), (r1["wins"], r1["margin"]))
check("ex1: signs -/-/- over 5..500, class WORSE (dstar 1.6 is below the band)", r1["signs"] == (-1, -1, -1) and r1["class"] == "WORSE", (r1["signs"], r1["class"]))
check("ex1: p = 2/4096 (12 groups, all one sign)", near(r1["p"], 2 / 4096, 1e-12), r1["p"])
check("ex1: noiseless bootstrap range is dstar itself", near(r1["boot"][0], 1.5554) and near(r1["boot"][1], 1.5554) and r1["boot"][2] == 0, r1["boot"])
check("ex1: rails broken? no: g 1.12, d 1.0756", r1["rails"]["ok"] and near(r1["rails"]["g"], 1.12, 1e-9) and near(r1["rails"]["d"], 37.0 / 34.4, 1e-9), r1["rails"])

# ---- example 2: Auto, -7 % goodput for -28 % delay ----------------------------------------------------------------------------------------------------
b, c = arms(90.0, 47.0, 90.0 * 0.93, 47.0 * 0.72)
r2 = us.score(b, c, 0.5)
check("ex2: dln g = ln 0.93 = -0.0726", near(r2["dlng"], -0.07257), r2["dlng"])
check("ex2: dln d = ln 0.72 = -0.3285", near(r2["dlnd"], -0.32850), r2["dlnd"])
check("ex2: dstar = 0.221 (~0.22)", near(r2["dstar"], 0.22091), r2["dstar"])
check("ex2: dU at 0.5 = +0.0917", near(r2["dU"], 0.09168), r2["dU"])
check("ex2: wins above dstar, margin x2.26", r2["wins"] == "above" and near(r2["margin"], 2.2633, 5e-4), (r2["wins"], r2["margin"]))
check("ex2: signs -/+/+ over 0.05..5 (dU(0.05) = -0.056, dU(5) = +1.570)", r2["signs"] == (-1, 1, 1), r2["signs"])
check("ex2: class TRADE, reads wins at the stage's delta", (r2["class"], r2["reads"]) == ("TRADE", "wins"), (r2["class"], r2["reads"]))
check("ex2: the delay rail holds (0.72), the goodput rail holds (0.93 < 0.95: broken)", r2["rails"]["broken"] == ["goodput"] and not r2["rails"]["ok"], r2["rails"])
ln2 = us.line("A", "c2-100", r2)
want2 = ("GUARD-U stage=A cell=c2-100 delta=0.5 groups=12 read=12 dlng=-0.0726 dlnd=-0.3285 dU=+0.0917 p=0.0005 dstar=0.221 boot=0.221..0.221 undef=0 wins=above margin=x2.26 band=0.05..5 "
         "signs=-/+/+ p_band=0.0005/0.0005 class=TRADE at=0.221 reads=wins rails=BROKEN-goodput g=0.9300 d=0.7200")
check("ex2: the GUARD-U line, byte for byte", ln2 == want2, ln2)

# ---- no dstar: dominance and its mirror ----------------------------------------------------------------------------------------------------------------
b, c = arms(90.0, 47.0, 94.5, 42.3)
rd = us.score(b, c, 0.5)
check("dominance: dstar none, wins every price", rd["dstar"] is None and rd["wins"] == "every" and rd["margin"] is None, (rd["dstar"], rd["wins"]))
check("dominance: signs +/+/+, class DOMINATES on 0.05..5", rd["signs"] == (1, 1, 1) and rd["class"] == "DOMINATES", (rd["signs"], rd["class"]))
check("dominance line: dstar=none class=DOMINATES on=0.05..5", "dstar=none" in us.line("A", "c2", rd) and "class=DOMINATES on=0.05..5" in us.line("A", "c2", rd), us.line("A", "c2", rd))
b, c = arms(90.0, 47.0, 85.5, 51.7)
rw_ = us.score(b, c, 0.5)
check("worse at every price: dstar none, wins never, WORSE", rw_["dstar"] is None and rw_["wins"] == "never" and rw_["class"] == "WORSE", (rw_["dstar"], rw_["wins"], rw_["class"]))
check("dstar: undefined when the axes agree or one does not move", us.dstar(0.1, -0.2) is None and us.dstar(-0.1, 0.2) is None and us.dstar(0.1, 0.0) is None and us.dstar(0.0, 0.1) is None and us.dstar(None, 0.1) is None)
b, c = arms(90.0, 47.0, 90.0, 47.0)
rs = us.score(b, c, 0.5)
check("no move: SAME, wins tie, dU 0", rs["class"] == "SAME" and rs["wins"] == "tie" and rs["dU"] == 0, (rs["class"], rs["wins"], rs["dU"]))

# ---- the classes: every combination of three signs, and the boundaries --------------------------------------------------------------------------------
table = {(1, 1, 1): ("DOMINATES", None), (1, 0, 1): ("DOMINATES", None), (-1, -1, -1): ("WORSE", None), (-1, 0, -1): ("WORSE", None),
         (-1, 1, 1): ("TRADE", "wins"), (1, -1, -1): ("TRADE", "loses"), (1, 0, -1): ("TRADE", "ties"), (-1, 0, 1): ("TRADE", "ties"), (1, -1, 1): ("TRADE", "loses"), (-1, 1, -1): ("TRADE", "wins"),
         (0, 1, 0): ("WINS-PARTIAL", None), (1, 1, 0): ("WINS-PARTIAL", None), (0, 0, 1): ("WINS-PARTIAL", None), (0, -1, 0): ("LOSES-PARTIAL", None), (-1, -1, 0): ("LOSES-PARTIAL", None),
         (0, 0, -1): ("LOSES-PARTIAL", None), (0, 0, 0): ("SAME", None)}
for sg, want in table.items():
    check("class %s -> %s" % ("/".join({1: "+", -1: "-", 0: "0"}[x] for x in sg), want), us.classify(sg) == want, us.classify(sg))
allc = {us.classify(sg)[0] for sg in itertools.product((-1, 0, 1), repeat=3)}
check("classify is total over the 27 sign triples and reaches every class", allc == {"DOMINATES", "WORSE", "TRADE", "WINS-PARTIAL", "LOSES-PARTIAL", "SAME"}, allc)
check("mixed signs are TRADE before DOMINATES (+/-/+)", us.classify((1, -1, 1))[0] == "TRADE")

# ---- the paired test's grain: p <= 0.05 at n = 6 all one sign, not at n = 5 -----------------------------------------------------------------------------
check("signed rank: 6 positives -> p = 2/64", near(us.signed_rank_p([1, 2, 3, 4, 5, 6])[0], 2 / 64, 1e-12))
check("signed rank: 5 positives -> p = 2/32 = 0.0625", near(us.signed_rank_p([1, 2, 3, 4, 5])[0], 0.0625, 1e-12))
check("signed rank: one small negative of 6 -> p = 6/64 (complements of sum <= 2: three)", near(us.signed_rank_p([1, -2, 3, 4, 5, 6])[0], 6 / 64, 1e-12))
check("signed rank: zeros dropped; none left -> p 1", us.signed_rank_p([0, 0])[0] == 1.0)
pr6 = [((str(i), "1"), (100.0, 30.0), (100.0 + i, 30.0)) for i in range(1, 7)]
pr5 = pr6[:5]
check("sign at n = 6 groups all better: +", us.sign_at(pr6, 0.5)[0] == 1)
check("sign at n = 5 groups all better: 0 (p 0.0625 > 0.05)", us.sign_at(pr5, 0.5)[0] == 0)

# ---- bad rows: a CAND DNF is the worst group, a BASE DNF the best; unread groups drop ---------------------------------------------------------------------
check("du: CAND DNF -> -inf", us.du((("42", "1"), (90.0, 40.0), (0.0, None)), 0.5) == -math.inf)
check("du: BASE DNF -> +inf", us.du((("42", "1"), (0.0, None), (90.0, 40.0)), 0.5) == math.inf)
check("du: both DNF -> dropped", us.du((("42", "1"), (0.0, None), (0.0, None)), 0.5) is None)
check("du: unread delay -> dropped", us.du((("42", "1"), (90.0, None), (90.0, 40.0)), 0.5) is None)
b, c = arms(90.0, 47.0, 90.0, 47.0)
c = [(k, 0.0, None) if i < 6 else (k, g, d) for i, (k, g, d) in enumerate(c)]
rb = us.score(b, c, 0.5)
check("six CAND DNF groups: sign - at every price, logs read only the live six", rb["signs"] == (-1, -1, -1) and rb["read"] == 6, (rb["signs"], rb["read"]))

# ---- rails at their boundaries ---------------------------------------------------------------------------------------------------------------------------
def rail(gc, dc, delta=0.5):
    return us.rails([(("42", "1"), 100.0, 40.0)], [(("42", "1"), gc, dc)], delta)


check("rail: goodput exactly 0.95 holds", rail(95.0, 40.0)["ok"], rail(95.0, 40.0))
check("rail: goodput 0.9499 breaks", rail(94.99, 40.0)["broken"] == ["goodput"])
check("rail: delay exactly 1.25 holds", rail(100.0, 50.0)["ok"], rail(100.0, 50.0))
check("rail: delay 1.2501 breaks", rail(100.0, 50.004)["broken"] == ["delay"])
check("rail: both broken", rail(90.0, 60.0)["broken"] == ["goodput", "delay"])
check("rail: no readable delay -> not ok, nothing broken (unread)", (lambda x: not x["ok"] and not x["broken"])(rail(100.0, None)))

# ---- the delay rail follows delta: d_max(delta) = 1.25 * 0.95^(1/0.5 - 1/delta) (owner 2026-12-23) -----------------------------------------------------
def closed(delta):
    return 1.25 * math.exp(math.log(0.95) * (1 / 0.5 - 1 / delta))


check("d_max at Auto 0.5 is 1.25 (1e-3)", abs(us.d_max(0.5) - 1.25) < 1e-3, us.d_max(0.5))
check("d_max at Realtime 50 is the closed form, 1.129", abs(us.d_max(50.0) - closed(50.0)) < 1e-9 and abs(us.d_max(50.0) - 1.129) < 1e-3, us.d_max(50.0))
check("d_max at Bulk 0.005 is the closed form, about 3.2e4", abs(us.d_max(0.005) / closed(0.005) - 1) < 1e-9 and 3.0e4 < us.d_max(0.005) < 3.4e4, us.d_max(0.005))
check("d_max tends to 1.25 * 0.95^2 as delta grows and is finite-or-inf, never an error, as delta -> 0", abs(us.d_max(1e6) - 1.25 * 0.95 ** 2) < 1e-6 and us.d_max(1e-6) == math.inf)
_grid = [10 ** (e / 10.0) for e in range(-30, 31)]
check("d_max strictly decreasing in delta over 1e-3 .. 1e3", all(us.d_max(a) > us.d_max(b) for a, b in zip(_grid, _grid[1:])))
for _name, _d in us.NAMED.items():
    _lo, _hi = us.d_max(_d * 0.98), us.d_max(_d * 1.02)
    check("d_max continuous through %s (delta %g, +-2 %%): within the log-slope bound, no step" % (_name, _d),
          _hi < us.d_max(_d) < _lo and abs(math.log(_lo) - math.log(_hi)) <= 0.0513 / _d * (1 / 0.98 - 1 / 1.02) * 1.01 + 1e-12, (_lo, _hi))
check("rail at Auto: delay 1.25 holds, 1.26 breaks", rail(100.0, 50.0, 0.5)["ok"] and rail(100.0, 50.4, 0.5)["broken"] == ["delay"])
check("rail at Realtime: delay 1.13 breaks where 1.25 held before", rail(100.0, 40.0 * 1.13, 50.0)["broken"] == ["delay"] and rail(100.0, 40.0 * 1.12, 50.0)["ok"])
check("rail at Bulk: delay x1000 holds, goodput rail still 0.95", rail(100.0, 40000.0, 0.005)["ok"] and rail(94.0, 40.0, 0.005)["broken"] == ["goodput"])
check("goodput rail is the same at every delta", all(rail(94.99, 40.0, dd)["broken"] == ["goodput"] and rail(95.0, 40.0, dd)["ok"] for dd in (50.0, 0.5, 0.005)))

# ---- the Realtime floor (outside U) ----------------------------------------------------------------------------------------------------------------------
bl = [(("42", "1"), 100.0, 100.0)]
s_ = [(("42", "1"), 97.0, 30.0)]
fl = us.floor_line("R", "c2-100", s_, bl)
check("floor: S/BL 0.97, bind -0.0100, implied delta ln 0.97 / ln 0.30 = 0.0253", fl == "GUARD-FLOOR stage=R cell=c2-100 floor=0.98 s_over_bl=0.9700 bind=-0.0100 holds=no d_over_bl=0.3000 implied_delta=0.025", fl)
check("floor without BL: unread", us.floor_line("R", "c2-100", s_, []).endswith("bl=unread bind=unread implied_delta=unread"))

# ---- the envelope: the max over the ladder at the price, per build ------------------------------------------------------------------------------------------
g12 = [(s, str(r)) for s in ("42", "7") for r in range(1, 7)]
bp = {"0.5": [(k, 90.0, 47.0) for k in g12], "5": [(k, 90.0, 47.0) for k in g12]}
cp = {"0.5": [(k, 90.0, 47.0) for k in g12], "5": [(k, 88.2, 39.0) for k in g12]}
ev = us.envelope(bp, cp, 0.5)
want = (math.log(88.2) - 0.5 * math.log(39.0)) - (math.log(90.0) - 0.5 * math.log(47.0))
check("envelope at 0.5: CAND's best point is its delta-5 point, dU* = +0.0731 (sim reg-brake-dial 4: +0.07)", near(ev["d"], want, 1e-9) and near(ev["d"], 0.07311), ev)
check("envelope: noiseless bootstrap is the point itself", near(ev["lo"], want, 1e-9) and near(ev["hi"], want, 1e-9))

ga = [("42", str(r)) for r in range(1, 7)]
gb = [("7", str(r)) for r in range(1, 7)]
rng_ = __import__("random").Random(3)
bp2 = {"ia": [(k, 90.0 + rng_.random(), 47.0 + rng_.random()) for k in ga], "ma": [(k, 90.0 + rng_.random(), 47.0 + rng_.random()) for k in gb]}
cp2 = {"ia": [(k, g, d) for k, g, d in bp2["ia"]], "ma": [(k, g * 0.98, d * 0.83) for k, g, d in bp2["ma"]]}
ev2 = us.envelope(bp2, cp2, 0.5)
check("envelope with disjoint groups per point (each stage its own seeds): every draw reads both points, the range brackets the point and excludes 0 for a clear gain",
      ev2["lo"] is not None and ev2["lo"] <= ev2["d"] <= ev2["hi"] and ev2["lo"] > 0, ev2)

# ---- linearity in the price (one formula at every delta) ----------------------------------------------------------------------------------------------------
b, c = arms(90.0, 47.0, 90.0 * 0.93, 47.0 * 0.72, jitter=0.001)
for ds in (0.005, 0.05, 0.5, 5.0, 50.0):
    r_ = us.score(b, c, ds)
    check("dU is linear in delta at %g" % ds, near(r_["dU"], r_["dlng"] - ds * r_["dlnd"], 1e-12))

print("uscore: %d failed" % len(FAILS))
sys.exit(len(FAILS))
