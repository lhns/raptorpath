#!/usr/bin/env python3
"""The off-Bulk guard's scorer (offbulk_stats, offbulk_gauge, offbulk_family, offbulk_guard; guard-offbulk.md sections 3-5, 8): the statistics against the existing scorers and the stored numbers
the form quotes, each verdict of the 4.4 precedence table with a case that fires it, and the guard.txt lines. Synthetic rows are deterministic; the stored rows are fixtures/offbulk."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard_stages as gs  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import offbulk_guard as gd  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402
import place41b_score as pb  # noqa: E402
import s67_score as s67  # noqa: E402
import truth_check as tc  # noqa: E402

FX = os.path.join(HERE, "fixtures", "offbulk")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
sa = rw.load_rows(os.path.join(FX, "sa.rows"))
ha = rw.load_rows(os.path.join(FX, "hoff_a.rows"))
hrt = rw.load_rows(os.path.join(FX, "hoff_rt.rows"))

# ---- statistics ---------------------------------------------------------------------------------------------------------------------------------
rnd = random.Random(5)
ok = True
for _ in range(6):
    a = [rnd.choice(range(1, 8)) for _ in range(7)]
    b = [rnd.choice(range(1, 9)) for _ in range(6)]
    ok &= abs(st.exact_rank_sum_p(a, b) - s67.exact_mw_p(a, b)[0]) < 1e-12
check("exact_rank_sum_p equals s67_score.exact_mw_p (midranks, ties) and finishes 12 v 12", ok and st.exact_rank_sum_p(list(range(12)), list(range(5, 17))) < 0.2)
check("the two-sided exact p is min(1, 2 min(one-sided, other side))", abs(st.exact_rank_sum_p([1, 2, 3, 4], [5, 6, 7, 8], two_sided=True) - 2 / 70) < 1e-12 and st.exact_rank_sum_p([1, 2, 3, 4], [5, 6, 7, 8], worse=-1) == 1.0)

rows41 = [dict(r, store="def") for r in sa]
ref = pb.statistic_rank(rows41, "S1", "S2", n_perm=1500, cells=[("c2-100", "def"), ("c8-100", "def")], exclude=("lag_E_cli", "lag_E_srv"), clause_set={"floor": (), "inorder": ()})
pools = [st.Pool(c, rw.live(sa, "S1", c) + rw.crashed(sa, "S1", c), rw.live(sa, "S2", c) + rw.crashed(sa, "S2", c), [("goodput", -1, "one"), ("cpu_cli/GB", 1, "one"), ("cpu_srv/GB", 1, "one")], rw.clause_value, rw.is_bad)
         for c in ("c2-100", "c8-100")]
mine = st.rank_minp(pools, n_perm=1500)
check("rank_minp equals place41b_score.statistic_rank on VM batch 1's sa rows (p, true min-p, every clause p)", mine["p"] == ref["p"] and mine["T_true"] == ref["T_true"]
      and all(abs(mine["p_true"][(c, n)] - ref["p_true"][(c, n)]) < 1e-12 for (c, n) in ref["p_true"]), (mine["p"], ref["p"]))
check("sa AS (S2 against S1, goodput at c2 and c8) reads p = 1.0000 as the VM score does", st.rank_minp([st.Pool(c, rw.live(sa, "S1", c), rw.live(sa, "S2", c), [("goodput", -1, "one")], rw.clause_value, rw.is_bad) for c in ("c2-100", "c8-100")], 1000)["p"] > 0.99)
check("d80 on S1's half-splits: c2 goodput 0.0013, c8 0.0114 (sa/score.txt)", abs(st.d80(rw.live(sa, "S1", "c2-100"), "goodput", rw.clause_value, -1) - 0.0013) < 6e-5 and abs(st.d80(rw.live(sa, "S1", "c8-100"), "goodput", rw.clause_value, -1) - 0.0114) < 6e-5)


def mkpool(rows, stage_cell, clauses, base="B", cand="Z", sided="one"):
    return st.Pool(stage_cell, rw.live(rows, base, stage_cell[1]), rw.live(rows, cand, stage_cell[1]), [(n, sg, sided) for n, sg in clauses], rw.clause_value, rw.is_bad)


C4 = [("goodput", -1), ("cpu_cli/GB", 1), ("cpu_srv/GB", 1), ("inorder_delay_mean", 1)]
r_rt, a2, a8 = mkpool(hrt, ("R", "c2-100"), C4), mkpool(ha, ("A", "c2-100"), C4), mkpool(ha, ("A", "c8-100"), C4)
for label, pl, want, tol in (("R c2 (4 clauses)", [r_rt], 0.0002, 0.0012), ("A c2 + R c2 (8)", [a2, r_rt], 0.0003, 0.0012), ("A c2 + A c8 + R c2 (12)", [a2, a8, r_rt], 0.0003, 0.0012), ("A c8 alone (4); section 9.3's 8-clause `A c2 + A c8` row reads 0.0706 and is NOT reproduced by two pools: 0.15, see the report", [a8], 0.0706, 0.008)):
    p = st.rank_minp(pl, 10000)["p"]
    check(f"section 9.3: plan 69's Z against B, {label}, one-sided: p = {want} (Monte Carlo, N = 10 000)", abs(p - want) <= tol, p)
two = st.rank_minp([mkpool(hrt, ("R", "c2-100"), C4 + [("coded_share", 1)], sided="two")], 10000)
check("identity (two-sided, with coded share) on R c2: RT cpu is the lowest clause, family p <= 0.001", two["p"] <= 0.001 and two["argmin"][1].startswith("cpu_"), (two["p"], two["argmin"]))
fw = st.rank_minp([mkpool(hrt, ("R", "c2-100"), [("cpu_cli/GB", 1)], base="Z", cand="B")], 2000)
check("a pool with a better CAND (B's client CPU below Z's) reads p near 1 one-sided and small two-sided", fw["p"] > 0.9 and st.rank_minp([mkpool(hrt, ("R", "c2-100"), [("cpu_cli/GB", 1)], base="Z", cand="B", sided="two")], 2000)["p"] < 0.01, fw["p"])

# ---- the gauge witness ---------------------------------------------------------------------------------------------------------------------------
check("ran(): present, comparisons, None never ran", og.ran(0, "present") and not og.ran(None, "present") and og.ran(3, "> 0") and not og.ran(0, "> 0") and og.ran(5, ">= 5") and og.ran(2, "< 3"))
try:
    og.ran(1, "approximately 1")
    check("a bad ran condition is refused", False)
except ValueError:
    check("a bad ran condition is refused", True)
lines = ["[DIAG] t=1.0s ifd=0 bind=0", "[DIAG] t=6.0s ifd=40 bind=0", "[DIAG] t=7.0s ifd=60 bind=1", "[DIAG] t=8.0s ifd=80 bind=1", "noise"]
check("read_token: the last [DIAG] value; None when never printed", og.read_token(lines, "ifd=") == 80 and og.read_token(lines, "nope=") is None)
check("bind_fraction: the post-boot share of ticks with the bind gauge > 0", abs(og.bind_fraction(lines, "bind=") - 2 / 3) < 1e-9 and og.bind_fraction(lines, "nope=") is None)
check("bind_class: PIN / moving / MIXED / BIND-UNREAD", og.bind_class([0.9, 0.5]) == "PIN" and og.bind_class([0.1, 0.4]) == "moving" and og.bind_class([0.9, 0.1]) == "MIXED" and og.bind_class([None, None]) == "BIND-UNREAD" and og.bind_class([0.9, None]) == "BIND-UNREAD")
LAW = {"token": "g=", "ran": "> 0", "direction": "up", "base_reading": None}
mkr = lambda arm, v, n=12: [{"arm": arm, "cell": "c2-100", "seed": "42", "rep": i, "status": "LIVE", "law": {"g": v + 0.01 * i}} for i in range(n)]      # noqa: E731
check("ACTS: executes on every row and moves up at p <= 0.05 / k", og.law_reads(mkr("B", 1), mkr("C", 5), LAW, 4)["reads"] == "ACTS")
check("INERT: executes, does not move", og.law_reads(mkr("B", 1), mkr("C", 1), LAW, 4)["reads"] == "INERT")
check("direction matters: a move down is INERT for `up`", og.law_reads(mkr("B", 5), mkr("C", 1), LAW, 4)["reads"] == "INERT" and og.law_reads(mkr("B", 5), mkr("C", 1), dict(LAW, direction="down"), 4)["reads"] == "ACTS")
check("multiplicity: p = 1/2.7M passes 0.05 / k for k = 4, a 2-in-12 overlap does not", og.law_reads(mkr("B", 1), mkr("C", 5), LAW, 4)["p"] < 0.0125 and og.law_reads(mkr("B", 1), mkr("C", 1.03), LAW, 4)["reads"] == "INERT")
check("held, blind, PIN take precedence in the order of 4.3 (held, BLIND, PIN, ACTS)", og.law_reads(mkr("B", 1), mkr("C", 5), LAW, 4, held="n1", blind=True, pinned=True)["reads"] == "HELD-n1"
      and og.law_reads(mkr("B", 1), mkr("C", 5), LAW, 4, blind=True, pinned=True)["reads"] == "BLIND" and og.law_reads(mkr("B", 1), mkr("C", 5), LAW, 4, pinned=True)["reads"] == "PIN")
check("a gauge that does not run on a CAND row is BLIND", og.law_reads(mkr("B", 1), mkr("C", 0), LAW, 4)["reads"] == "BLIND")
nob = [dict(r, law={}) for r in mkr("B", 1)]
check("ACTS-UNREAD: CAND executes, BASE prints no gauge and the registration names no BASE reading", og.law_reads(nob, mkr("C", 5), LAW, 4)["reads"] == "ACTS-UNREAD" and og.law_reads(nob, mkr("C", 5), dict(LAW, base_reading="0"), 4)["reads"] == "ACTS")


# ---- the family: synthetic stages ---------------------------------------------------------------------------------------------------------------
def synth(cell, arms, n=12, shift=None, seed=1, law=None, truth=None, extra=None):
    """Rows of `arms` at a cell: the same noise for every arm, so a zero shift ties exactly."""
    rng = random.Random(seed)
    base = [{"mbps": 80 + rng.random(), "cpu_cli": 20 + rng.random(), "cpu_srv": 25 + rng.random(), "inorder_mean": 300 + 5 * rng.random(), "coded_share": 0.2 + 0.001 * rng.random(), "src": 500000, "cod": 90000,
             "tr": 0.025 + 0.0002 * rng.random()} for _ in range(n)]
    rows = []
    for arm, _ in arms:
        for i, b in enumerate(base):
            m = (shift or {}).get(arm, {})
            tr = b["tr"]
            ratio = (truth or {}).get(arm, 1.0)
            ratio = ratio[i] if isinstance(ratio, (list, tuple)) else ratio
            r = {"arm": arm, "cell": cell, "seed": ("42", "7")[i % 2], "rep": i // 2 + 1, "status": "LIVE", "bytes": 600_000_000, "mbps": b["mbps"] * m.get("mbps", 1), "cpu_cli": b["cpu_cli"] * m.get("cpu_cli", 1),
                 "cpu_srv": b["cpu_srv"] * m.get("cpu_srv", 1), "inorder_mean": b["inorder_mean"] * m.get("inorder_mean", 1), "coded_share": b["coded_share"] * m.get("coded_share", 1), "src": b["src"],
                 "cod": b["cod"], "truth_loss_p0": tr, "plc_p0": tr * ratio, "truth_lost_p0": 15000, "truth_egress_p0": 600000, "w67": {"rr_med": 0.2}}
            if law is not None:
                r["law"] = {"g": law.get(arm, 1.0) + 0.01 * i}
            r.update((extra or {}).get(arm, {}))
            rows.append(r)
    return rows


REG = {"variant": "law", "base_arm": "B", "cand_arm": "C", "law": LAW, "trade": [], "readouts": {}, "fixes_input": None, "base_commit": "a" * 40, "cand_commit": "b" * 40, "default_off": None, "extensions": []}
NP = 1000
ARMS = (("B", None), ("C", None))
CPU30 = {"C": {"cpu_cli": 1.3, "cpu_srv": 1.3}}


def run(reg=None, stages=None, **kw):
    return fam.score_guard(dict(REG, **(reg or {})), stages, owed=kw.pop("owed", OWED), n_perm=NP, **kw)


GA = {"B": 1.0, "C": 5.0}      # the gauge moves up on CAND
res = run(stages={"A": synth("c2-100", ARMS, law=GA)})
check("PASS: nothing moves but the gauge, ACTS at A c2, family p > 0.05", res.verdict == "PASS" and res.stage_cells[("A", "c2-100")]["law_reads"] == "ACTS" and res.family["p"] > 0.05, (res.verdict, res.fired, res.family["p"]))
res = run(stages={"A": synth("c2-100", ARMS, law={"B": 1.0, "C": 1.0})})
check("GUARD-BLIND: the gauge does not move at any scored stage-cell (law variant)", res.verdict == "GUARD-BLIND", (res.verdict, res.fired))
res = run(reg={"variant": "identity"}, stages={"A": synth("c2-100", ARMS, law={"B": 1.0, "C": 1.0})})
check("identity: IDENTICAL needs no ACTS stage", res.verdict == "IDENTICAL", (res.verdict, res.fired))
res = run(reg={"variant": "identity"}, stages={"A": synth("c2-100", ARMS, law=GA)})
check("identity: a moved gauge reads NOT-IDENTICAL (its two-sided rank-sum at 0.05 / k)", res.verdict == "NOT-IDENTICAL", (res.verdict, res.fired))
for conf, want in ((None, "HOLD-CONFIRM"), ({"p": 0.001}, "FAIL"), ({"p": 0.4}, "PASS-AFTER-CONFIRMATION")):
    res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30)}, confirm=conf)
    check(f"a family p <= 0.05 reads {want} with confirmation {conf}", res.verdict == want, (res.verdict, res.fired, res.family["p"], res.family["confirm"]))
res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30)})
check("confirm=pending is printed when the run is owed", res.family["confirm"] == "pending")
rows43 = synth("c2-100", ARMS, law=GA, shift=CPU30, seed=9)
res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30)}, confirm={"rows": {"A": rows43}})
check("a fresh run of the argmin pool alone is scored with the same statistic (rows, not a number)", res.verdict == "FAIL" and res.family["confirm"] <= 0.05, (res.verdict, res.family["confirm"]))
tr = [("A", "c2-100", "cpu_cli/GB", 1.4, "S2 arm")]
res = run(reg={"trade": tr}, stages={"A": synth("c2-100", ARMS, law=GA, shift={"C": {"cpu_cli": 1.3}})})
check("TRADE: the registered clause regresses inside its band and the rest of the family reads p > 0.05", res.verdict == "TRADE" and res.family["trade"] != "none", (res.verdict, res.fired, res.family))
res = run(reg={"trade": [("A", "c2-100", "cpu_cli/GB", 1.2, "S2 arm")]}, stages={"A": synth("c2-100", ARMS, law=GA, shift={"C": {"cpu_cli": 1.3}})})
check("... outside its band the trade clause stays in the family: HOLD-CONFIRM", res.verdict == "HOLD-CONFIRM", (res.verdict, res.fired))
res = run(reg={"trade": tr}, stages={"A": synth("c2-100", ARMS, law=GA, shift={"C": {"cpu_cli": 1.3, "cpu_srv": 1.3}})})
check("... and a second regression outside the trade clause is not bought: HOLD-CONFIRM, not TRADE", res.verdict == "HOLD-CONFIRM", (res.verdict, res.fired))
SH = {"C": {"coded_share": 1.5}}
res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=SH)})
check("HOLD-UNPREDICTED: coded share moved where the registration predicted none (law variant)", res.verdict == "HOLD-UNPREDICTED", (res.verdict, res.fired, res.readouts))
res = run(reg={"readouts": {("A", "c2-100"): {"coded_share": "up"}}}, stages={"A": synth("c2-100", ARMS, law=GA, shift=SH)})
check("... and PASS when the predicted direction is the observed one", res.verdict == "PASS", (res.verdict, res.fired))
res = run(stages={"A": synth("c2-100", ARMS, n=6, law=GA)})
check("UNSCOREABLE: fewer than 10 live rows per arm in a scored pool, nothing above fires", res.verdict == "UNSCOREABLE", (res.verdict, res.fired))
res = run(stages={"A": synth("c2-100", ARMS, law=GA)}, flags={"cut": True})
check("TRUNCATED: a cut stage reads no PASS", res.verdict == "TRUNCATED", res.verdict)
res = run(stages={"A": synth("c2-100", ARMS, law=GA)}, flags={"aborted": "ABORT-SEAT"})
check("an abort token reads UNSCOREABLE", res.verdict == "UNSCOREABLE")
res = run(stages={"A": synth("c2-100", ARMS, law=GA)}, flags={"holds": ["HOLD-X"]})
check("a registration's own hold reads as a HOLD and exits only by a new registration", res.verdict == "HOLD-X")
res = run(stages={"A": synth("c2-100", ARMS, law=GA)}, flags={"r2_hold": True})
check("R2-HOLD fired: HOLD (E's test, supplied as a flag)", res.verdict == "HOLD-R2")
res = run(stages={"A": synth("c2-100", ARMS, law=GA)}, flags={"c_fail": True})
check("C fails at a preset (flag): FAIL", res.verdict == "FAIL")

# ---- the absolute clauses ----------------------------------------------------------------------------------------------------------------------
res = run(stages={"A": synth("c2-100", ARMS, law=GA, truth={"C": 1.5})})
check("T-loss: CAND out of band on every row, BASE in band: ABS-FAIL (no confirmation needed past one row)", res.verdict == "ABS-FAIL", (res.verdict, res.fired))
one = [1.0] * 11 + [1.5]
res = run(stages={"A": synth("c2-100", ARMS, law=GA, truth={"C": one})})
check("T-loss: a single CAND row out of band reads HOLD-CONFIRM first", res.verdict == "HOLD-CONFIRM" and res.family["p"] > 0.05, (res.verdict, res.fired))
res = run(stages={"A": synth("c2-100", ARMS, law=GA, truth={"C": one})}, confirm={"abs": {"A/c2-100": True}})
check("... ABS-FAIL when the confirmation run shows a CAND row out again", res.verdict == "ABS-FAIL")
res = run(stages={"A": synth("c2-100", ARMS, law=GA, truth={"C": one})}, confirm={"abs": {"A/c2-100": False}})
check("... and it clears (reported) when it does not", res.verdict == "PASS" and any("clears" in n for n in res.notes), (res.verdict, res.notes))
res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30, truth={"C": 1.5})}, confirm={"p": 0.001})
check("precedence: ABS-FAIL over a confirmed FAIL, and both are listed", res.verdict == "ABS-FAIL" and [lab for _, lab in res.fired][:2] == ["ABS-FAIL", "FAIL"], res.fired)
res = run(stages={"A": synth("c2-100", ARMS, law=GA, shift=CPU30)}, flags={"holds": ["HOLD-X"]}, confirm={"p": 0.001})
check("precedence: FAIL over a HOLD", res.verdict == "FAIL" and [lab for _, lab in res.fired] == ["FAIL", "HOLD-X"], res.fired)
res = run(stages={"A": synth("c2-100", ARMS, n=6, law=GA)}, flags={"holds": ["HOLD-X"]})
check("precedence: HOLD over UNSCOREABLE; UNSCOREABLE over GUARD-BLIND", res.verdict == "HOLD-X" and run(stages={"A": synth("c2-100", ARMS, n=6, law={"B": 1, "C": 1})}).fired[0][1] == "UNSCOREABLE")
rt = synth("c2-100", ARMS, law=GA)
rt_c = [dict(r, status="NO_DATA") if r["arm"] == "C" and r["rep"] == 1 and r["seed"] == "42" else r for r in rt]
res = run(stages={"R": rt_c, "A": synth("c2-100", ARMS, law=GA)})
check("T-complete: a CAND crash where every BASE row completes is ABS-FAIL", res.verdict == "ABS-FAIL" and any(a["clause"] == "T-complete" for a in res.abs_lines), (res.verdict, res.fired))
tc_rows = synth("c2-100", ARMS, law=GA, extra={"C": {"tcount_ratio": 0.5}, "B": {"tcount_ratio": 0.02}})
res = run(reg={"fixes_input": "T-count"}, stages={"A": tc_rows})
check("T-count is REPORTED, never banded (batch 1: no band yet): a CAND reading of 0.5 is a GUARD-ABS line with verdict REPORTED / UNBANDED and no ABS-FAIL", res.verdict != "ABS-FAIL" and any(a["clause"] == "T-count" and a["band"] is None and a["verdict"] in ("REPORTED", "UNREAD") for a in res.abs_lines), (res.verdict, res.abs_lines))
res = run(reg={"fixes_input": "T-count"}, stages={"A": synth("c2-100", ARMS, law=GA, extra={"C": {"tcount_ratio": 1.02}, "B": {"tcount_ratio": 0.02}})})
check("... in band or out, the verdict is the same", res.verdict == "PASS", (res.verdict, res.fired))

# ---- held cells --------------------------------------------------------------------------------------------------------------------------------
HELD = {"B": [1.8] * 12, "C": [1.8] * 12}


def c8(**k):
    return synth("c8-100", ARMS, law=GA, truth=HELD, seed=3, **k)


res = run(stages={"A": synth("c2-100", ARMS, law=GA) + c8()})
cc = res.stage_cells[("A", "c8-100")]
check("a held cell (both arms out of band, class owed) is a veto pool with T-loss-not-worse and supplies no ACTS", cc["role"] == "veto" and cc["law_reads"].startswith("HELD-") and [n for n, _, _ in cc["pool_clauses"]][-1] == "T-loss-not-worse" and res.verdict == "PASS", (cc["role"], cc["law_reads"], res.verdict))
res = run(stages={"A": synth("c2-100", ARMS, law={"B": 1, "C": 1}) + synth("c8-100", ARMS, law=GA, truth=HELD, seed=3)})
check("NEEDS-MORE-<node>: the law moves only at the held cell", res.verdict == "NEEDS-MORE-rate-defect-loss-feed-local-drops", (res.verdict, res.fired))
res = run(stages={"A": synth("c2-100", ARMS, law=GA) + c8(shift=CPU30)}, confirm={"p": 0.001})
check("the veto: CAND regresses at the held cell: FAIL", res.verdict == "FAIL" and res.family["argmin_label"].startswith("A/c8-100"), (res.verdict, res.family["argmin_label"]))
worse = {"B": [1.8] * 12, "C": [2.6] * 12}
res = run(stages={"A": synth("c2-100", ARMS, law=GA) + synth("c8-100", ARMS, law=GA, truth=worse, seed=3)}, confirm={"p": 0.001})
check("the veto: CAND's fed/truth worse than BASE's at the held cell fails on T-loss-not-worse, labelled ABS-FAIL", res.verdict == "ABS-FAIL" and res.family["argmin_label"] == "A/c8-100/T-loss-not-worse", (res.verdict, res.fired, res.family["argmin_label"]))
few = [r for r in c8() if r["arm"] == "B" or int(r["rep"]) <= 4]
res = run(stages={"A": synth("c2-100", ARMS, law=GA) + few})
check("a held cell with fewer than 10 live CAND rows prints its veto clauses UNREAD and leaves them out of the family", res.stage_cells[("A", "c8-100")]["unread_veto"] and all(k[0] != ("A", "c8-100") for k in res.family["p_true"]), res.stage_cells[("A", "c8-100")]["live_c"])
res = run(stages={"A": synth("c2-100", ARMS, law=GA) + synth("c8-100", ARMS, law=GA, seed=3)}, owed={}, reg={"fixes_input": "A/c8-100"})
check("the guard that fixes an owed input scores the ratio on CAND and supplies ACTS at that cell", res.stage_cells[("A", "c8-100")]["role"] == "scored" and res.stage_cells[("A", "c8-100")]["law_reads"] == "ACTS")
lowc = synth("c2-100", ARMS, law=GA)
for r in lowc:
    r["truth_lost_p0"] = 50
res = run(stages={"A": lowc})
check("UNREAD-LOWCOUNT is treated as held: veto, no ACTS (the gauge moving there reads NEEDS-MORE, naming UNREAD-LOWCOUNT)", res.stage_cells[("A", "c2-100")]["role"] == "veto" and res.stage_cells[("A", "c2-100")]["held_node"] == "UNREAD-LOWCOUNT" and res.verdict == "NEEDS-MORE-UNREAD-LOWCOUNT", (res.stage_cells[("A", "c2-100")]["role"], res.verdict))

# ---- VOID-INERT, BLIND, PIN ---------------------------------------------------------------------------------------------------------------------
inert = synth("c2-100", ARMS, law=GA)
for r in [r for r in inert if r["arm"] == "C"][:6]:
    r["law"]["g"] = 0
res = run(stages={"A": inert})
cc = res.stage_cells[("A", "c2-100")]
check("more VOID-INERT rows than the replacement cap: the stage reads BLIND, its rows stay live for the outcome clauses", cc["law_reads"] == "BLIND" and cc["live_c"] == 12 and any(k[0] == ("A", "c2-100") for k in res.family["p_true"]) and res.verdict == "GUARD-BLIND", (cc["law_reads"], cc["live_c"], res.verdict))
inert2 = synth("c2-100", ARMS, law=GA)
for r in [r for r in inert2 if r["arm"] == "C"][:2]:
    r["law"]["g"] = 0
res = run(stages={"A": inert2})
check("two VOID-INERT rows (within the cap): voids, not scored; ACTS on the live rows", res.stage_cells[("A", "c2-100")]["law_reads"] == "ACTS" and res.stage_cells[("A", "c2-100")]["live_c"] == 10, (res.stage_cells[("A", "c2-100")]["law_reads"], res.stage_cells[("A", "c2-100")]["live_c"]))
pinned = synth("c2-100", ARMS, law=GA, extra={"C": {"bind": {"bnd": 0.9}}})
res = run(stages={"A": pinned}, reg={"bounds": [("K04", "bnd="), ("K05", None)]})
check("a bound with no bind gauge is BIND-UNREAD; PIN is read before ACTS (4.3): the pinned stage-cell counts as no witness", res.stage_cells[("A", "c2-100")]["law_reads"] == "PIN" and res.verdict == "GUARD-BLIND"
      and {b["class"] for b in res.binds} == {"PIN", "BIND-UNREAD"}, (res.stage_cells[("A", "c2-100")]["law_reads"], res.binds))

# ---- the stored dry run prints its ratios and d80 ---------------------------------------------------------------------------------------------------
res = fam.score_guard({"variant": "law", "base_arm": "S1", "cand_arm": "S2", "law": {"token": "taper", "ran": "present", "direction": "down"}, "trade": [], "readouts": {}, "fixes_input": None}, {"A": sa}, owed=OWED, n_perm=2000)
cl = {(c["stage"], c["cell"], c["clause"]): c for c in res.clauses}
check("S06: c2 client CPU per GB +15.6 % and c8 +20.9 % are the lowest clauses; goodput p = 1; d80 0.0013", abs(cl[("A", "c2-100", "cpu_cli/GB")]["ratio"] - 1.156) < 0.002 and abs(cl[("A", "c8-100", "cpu_cli/GB")]["ratio"] - 1.209) < 0.002
      and cl[("A", "c2-100", "goodput")]["p"] > 0.99 and cl[("A", "c2-100", "cpu_cli/GB")]["p"] < 0.002 and abs(cl[("A", "c2-100", "goodput")]["d80"] - 0.0013) < 6e-5)

# ---- guard.txt ----------------------------------------------------------------------------------------------------------------------------------
reg06 = {"variant": "law", "base_arm": "S1", "cand_arm": "S2", "law": {"token": "taper", "ran": "present", "direction": "down"}, "trade": [], "readouts": {}, "fixes_input": None,
         "base_commit": "a" * 40, "cand_commit": "b" * 40, "engine_tree": "c" * 64, "default_off": None, "extensions": []}
res = fam.score_guard(reg06, {"A": sa}, owed=OWED, n_perm=NP)
REF = "docs/derivations/x.md@" + "d" * 40
GST = {"live": "96/96", "verdict": "PASS", "p": "0.4"}
lines = gd.guard_lines(reg06, res, {"A": sa}, registration_ref=REF, g_stage=GST)
kinds = [ln.split(" ", 1)[0] for ln in lines]
check("guard.txt: the line kinds in the form's order", kinds[:4] == ["GUARD-FORM", "GUARD-SEAT", "GUARD-SEAT", "GUARD-STAGES"] and kinds[4] == "GUARD-STAGE" and kinds[-2:] == ["GUARD-FAMILY", "GUARD-VERDICT"]
      and set(kinds) <= {"GUARD-FORM", "GUARD-SEAT", "GUARD-STAGES", "GUARD-STAGE", "GUARD-BIND", "GUARD-CLAUSE", "GUARD-U", "GUARD-RAIL", "GUARD-FLOOR", "GUARD-LADDER", "GUARD-ABS", "GUARD-READOUT", "GUARD-FAMILY", "GUARD-VERDICT"}, kinds)
want = {"GUARD-U": r"^GUARD-U stage=[A-Z] cell=c\d+-\d+ delta=[\d.e-]+ groups=\d+ read=\d+ dlng=\S+ dlnd=\S+ dU=\S+ p=\S+ dstar=\S+ boot=\S+ undef=\d+ wins=(below|above|every|never|tie|-) margin=\S+ band=\S+ signs=[-+0]/[-+0]/[-+0] p_band=\S+ "
                   r"class=(TRADE at=\S+ reads=(wins|loses|ties)|DOMINATES on=\S+|WORSE on=\S+|WINS-PARTIAL|LOSES-PARTIAL|SAME) rails=(ok|unread|BROKEN-\S+) g=\S+ d=\S+ role=(scored|veto) decides=(yes|no)$",
        "GUARD-RAIL": r"^GUARD-RAIL stage=[A-Z] cell=c\d+-\d+ g=\S+ d=\S+ rails=\S+ role=\S+ decides=(yes|no) \(paced: .*\)$",
        "GUARD-FLOOR": r"^GUARD-FLOOR stage=R cell=c\d+-\d+ floor=0.98 (bl=unread bind=unread implied_delta=unread|s_over_bl=\S+ bind=\S+ holds=(yes|no|-) d_over_bl=\S+ implied_delta=\S+)$",
        "GUARD-LADDER": r"^GUARD-LADDER state=(pending|cleared|trade|fail) argmin=\S+ p=\S+ dprime=\S+ dprime_p=\S+ rails=(kept|broken|-)$",
        "GUARD-FORM": r"^GUARD-FORM offbulk-v[23] variant=(law|identity) registration=\S+@[0-9a-f]{40}$",
        "GUARD-SEAT": r"^GUARD-SEAT (BASE commit=[0-9a-f]{40} bin_sha=[0-9a-f]{64}|CAND commit=[0-9a-f]{40} bin_sha=[0-9a-f]{64} engine_tree=[0-9a-f]{64})$",
        "GUARD-STAGES": r"^GUARD-STAGES required=[A-Z](,[A-Z])* closure=\S+ depth=2 script=[0-9a-f]{40}$",
        "GUARD-CLAUSE": r"^GUARD-CLAUSE [A-Z]/c\d+-\d+/\S+ p=[\d.]+ d80=(-|[\d.]+) cand_base=(-|[\d.]+) sided=(one|two)$",
        "GUARD-ABS": r"^GUARD-ABS (T-loss|T-loss-not-worse|T-count|T-complete) stage=[A-Z] cell=c\d+-\d+ base=\S+ cand=\S+ band=(UNBANDED|[\d.]+\.\.[\d.]+) verdict=\S+$",
        "GUARD-READOUT": r"^GUARD-READOUT (coded_share|inorder_delay|goodput) [A-Z]/c\d+-\d+ p2=[\d.]+ predicted=(up|down|none) verdict=(ok|HOLD-UNPREDICTED)$",
        "GUARD-FAMILY": r"^GUARD-FAMILY clauses=\d+ p=[\d.]+ argmin=\S+ trade=\S+ confirm=(none|pending|p=[\d.]+) calibration=(OWED|SHOWN \S+)$",
        "GUARD-VERDICT": r"^GUARD-VERDICT \S+ default_off=(yes|no) cand=[0-9a-f]{40} base=[0-9a-f]{40}$",
        "GUARD-STAGE": r"^GUARD-STAGE (G hint=bulk live=\d+/\d+ verdict=\S+ p=\S+|[A-Z] cell=c\d+-\d+ hint=(auto|realtime|bulk) delta=\S+ live=\d+/\d+\+\d+/\d+ base_repair=(ok|fail) law=\S+ law_reads=\S+ law_p=\S+ k=\d+ truth=\S+ role=(scored|veto|reported))$"}
bad = [ln for ln in lines if not re.match(want[ln.split(" ", 1)[0]], ln)] if all(k in want for k in kinds) else ["unmatched kind"]
check("guard.txt: every line has the exact grammar of section 8", not bad, bad[:3])
check("guard.txt: the verdict line, the G stage line and the engine_tree of the registration", lines[-1].startswith("GUARD-VERDICT ABS-FAIL default_off=no") and any(ln.startswith("GUARD-STAGE G hint=bulk live=96/96") for ln in lines) and "engine_tree=" + "c" * 64 in lines[2])
with tempfile.TemporaryDirectory() as d:
    p1, p2 = os.path.join(d, "g1.txt"), os.path.join(d, "g2.txt")
    res2 = fam.score_guard(reg06, {"A": sa}, owed=OWED, n_perm=NP)
    gd.write_guard(p1, lines)
    gd.write_guard(p2, gd.guard_lines(reg06, res2, {"A": sa}, registration_ref=REF, g_stage=GST))
    b1, b2 = open(p1, "rb").read(), open(p2, "rb").read()
    check("guard.txt is deterministic and byte-stable: UTF-8, LF only, one final newline", b1 == b2 and b"\r" not in b1 and b1.endswith(b"\n") and not b1.endswith(b"\n\n"))
m = {"raptorpath/": "1" * 40, "raptorpath-math/": "2" * 40, "raptorpath-core/": "3" * 40, "gf256/": "4" * 40, "Cargo.lock": "5" * 40, "Cargo.toml": "6" * 40}
text = "raptorpath/ %s\nraptorpath-math/ %s\nraptorpath-core/ %s\ngf256/ %s\nCargo.lock %s\nCargo.toml %s\n" % tuple(c * 40 for c in "123456")
check("engine_tree: sha256 of `<path> <sha>` lines in the form's order (the recipe)", gd.engine_tree_of(m) == hashlib.sha256(text.encode()).hexdigest())
check("engine_tree: a changed engine byte changes it, a docs-only change does not, a missing path reads `-`", gd.engine_tree_of(dict(m, **{"Cargo.lock": "7" * 40})) != gd.engine_tree_of(m) and gd.engine_tree_of(dict(m, **{"docs/": "9" * 40})) == gd.engine_tree_of(m)
      and gd.engine_tree_of(dict(m, **{"raptorpath-core/": None})) == hashlib.sha256(text.replace("3" * 40, "-").encode()).hexdigest())
root = os.path.abspath(os.path.join(HERE, "..", ".."))
if os.path.exists(os.path.join(root, ".git")):
    sh = gd.git_shas("HEAD", root)
    check("git_shas: the six engine paths exist at HEAD (a tree for a directory, a blob for a file)", all(sh[p] and len(sh[p]) == 40 for p in gd.ENGINE_PATHS), sh)
    h = subprocess.run(["git", "hash-object", os.path.join(HERE, "guard_stages.py")], capture_output=True, text=True, cwd=root)
    if h.returncode == 0:
        check("the GUARD-STAGES script sha is the git blob sha", h.stdout.strip() == gs.blob_sha(), (h.stdout.strip(), gs.blob_sha()))
else:
    print("skip git_shas / blob sha (no .git in this tree: the archive)")

# ---- the CLIs ------------------------------------------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as d:
    regp, led, gp = os.path.join(d, "reg.md"), os.path.join(d, "A.rows"), os.path.join(d, "guard.txt")
    with open(regp, "w", newline="\n") as f:
        f.write("## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)\n- Variant: law; change: x; fixes: n; ledger rows: -; default-off arm: no\n"
                "- BASE: main " + "a" * 40 + " (merge base); CAND: " + "b" * 40 + "; engine tree: " + "c" * 64 + "\n"
                "- Law gauge: token taper= (post-bound); \"ran\" condition present on each arm; direction CAND vs BASE down; BASE reading if the law is new -\n"
                "- Stages: core A, R, P, M; extensions none\n- Trade clauses: none\n- Absolute clauses: held cells A c8 (E06); fixes an owed input? no\n")
    with open(led, "w", newline="\n") as f:
        for r in sa:
            f.write("P67ROW " + json.dumps(dict(r, arm={"S1": "B", "S2": "C"}[r["arm"]]), sort_keys=True) + "\n")
    cmd = [sys.executable, os.path.join(HERE, "offbulk_guard.py"), "score", regp, "A=" + led]
    r1 = subprocess.run(cmd + ["--out", gp], capture_output=True, text=True)
    r2 = subprocess.run(cmd + ["--check", gp], capture_output=True, text=True)
    txt = open(gp, encoding="utf-8").read() if os.path.exists(gp) else ""
    check("offbulk_guard score writes guard.txt from a registration and a ledger; --check re-scores it byte for byte (CI)", r1.returncode == 0 and r2.returncode == 0 and "MATCH" in r2.stdout
          and "GUARD-VERDICT ABS-FAIL" in txt and "GUARD-FORM offbulk-v2 variant=law" in txt, (r1.stderr[-300:], r2.stdout, r2.stderr[-300:]))
    with open(gp, "a") as f:
        f.write("tampered\n")
    check("... and a changed guard.txt does not match", subprocess.run(cmd + ["--check", gp], capture_output=True, text=True).returncode == 1)
out = subprocess.run([sys.executable, os.path.join(HERE, "truth_check.py"), os.path.join(FX, "sa.rows")], capture_output=True, text=True)
check("truth_check.py prints the per-arm readings of a ledger", out.returncode == 0 and "TRUTH c8-100" in out.stdout and "ABS-FAIL" in out.stdout, out.stdout[-300:] + out.stderr[-300:])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
