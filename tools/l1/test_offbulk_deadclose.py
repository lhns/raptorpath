#!/usr/bin/env python3
"""The DEAD-CLOSE row witness (rec-liveness-oneway-gap, docs/derivations/reg-rel-oneway-gap.md): s_offbulk.dead_closes reads the release-visible `[RJ]` fields dead_tx / dead_rx (last line of each end, summed over
legs, 0 without them), the registration word `dead-close` parses, and offbulk_family turns ONE candidate row with a DEAD close into DEFECT-DIAGNOSE (zero on every row reads ZERO)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_offbulk as po  # noqa: E402
import s_offbulk as so  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


RJ0 = "[RJ] t=9.0s leg0=gen:0,deaths:0,attempts:0,abandoned:0,rj_bytes:0,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0,cands:0,displaced:0,hs_rtt0:0,hs_us:0,hs_max_us:0,rtt0_lo:0,rtt0_hi:0,rtt0_cold:0,hs_tx:0,dead_tx:0,dead_rx:0 refused=0"
RJ1 = RJ0.replace("dead_tx:0,dead_rx:0", "dead_tx:1,dead_rx:0")
RJ2 = "[RJ] t=9.0s leg0=gen:1,deaths:1,hs_tx:0,dead_tx:0,dead_rx:1 leg1=gen:0,deaths:0,hs_tx:0,dead_tx:0,dead_rx:2 refused=0"
OLD = "[RJ] t=9.0s leg0=gen:1,deaths:1,hs_tx:0 refused=0"
check("a build that prints the fields at 0 on both ends reads 0", so.dead_closes("[DIAG] x\n" + RJ0, RJ0)["total"] == 0)
check("the acceptor's dead_tx and the dialler's dead_rx (summed over legs, last line of each end) are read", so.dead_closes("\x1b[2m" + RJ2 + "\n[DIAG] y", RJ1) == {"tx": 1, "rx": 3, "deaths": 1, "total": 4}, so.dead_closes(RJ2, RJ1))
check("the last [RJ] line decides (an earlier nonzero line is superseded by the cumulative last one only if it is last)", so.dead_closes(RJ1 + "\n" + RJ0, "")["total"] == 0)
check("the baseline build (no fields) reads 0, deaths still counted; a row with NO log at all reads None (UNREAD), never 0", so.dead_closes(OLD, "")["total"] == 0 and so.dead_closes(OLD, "")["deaths"] == 1 and so.dead_closes("", None) is None and so.dead_closes([], [])
      is None)
check("the ANSI escapes between key and value of a coloured [RJ] line are stripped (a real escape byte, not the text)", so.dead_closes("\x1b[2m[\x1b[0mRJ] leg0=gen:1,deaths:1,dead_tx:\x1b[0m1,dead_rx:0", "") == {"tx": 1, "rx": 0, "deaths": 1, "total": 1})
reg = po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "cleanup_a_reg.md"), encoding="utf-8").read().replace("\n- Seeds", "\n- Row witnesses: dead-close\n- Seeds", 1))
check("`Row witnesses: dead-close` parses", reg["witnesses"] == ("dead-close",), reg["witnesses"])

# ---- the family clause on stored rows relabelled as A / c2-100 (B reads no DEAD close; C reads zero, then one row with a DEAD close) ----
import copy  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import truth_check as tc  # noqa: E402
rows_ = []
for r_ in rw.load_rows(os.path.join(HERE, "fixtures", "offbulk", "hoff_rt.rows")):
    if r_["arm"] not in ("B", "Z"):
        continue
    r_ = copy.deepcopy(r_)
    r_.update(arm="C" if r_["arm"] == "Z" else "B", stage="A", cell="c2-100", dead_closes={"tx": 0, "rx": 0, "deaths": 0, "total": 0})
    r_["law"] = {}
    rows_.append(r_)
reg2 = dict(reg, witnesses=("dead-close",))
res0 = fam.score_guard(reg2, {"A": rows_}, owed=tc.load_owed(os.path.join(HERE, "truth_owed.txt")), n_perm=200)
d0 = [a for a in res0.abs_lines if a["clause"] == "DEAD-CLOSE"]
check("zero DEAD closes on every candidate row: the clause reads ZERO", len(d0) == 1 and d0[0]["verdict"] == "ZERO", d0)
bad = copy.deepcopy(rows_)
next(r for r in bad if r["arm"] == "C")["dead_closes"] = {"tx": 1, "rx": 0, "total": 1}
res1 = fam.score_guard(reg2, {"A": bad}, owed=tc.load_owed(os.path.join(HERE, "truth_owed.txt")), n_perm=200)
d1 = [a for a in res1.abs_lines if a["clause"] == "DEAD-CLOSE"]
check("one candidate row with a DEAD close: DEFECT-DIAGNOSE, and the guard's verdict is not a pass", len(d1) == 1 and d1[0]["verdict"] == "DEFECT-DIAGNOSE" and "DEFECT-DIAGNOSE" in str(res1.verdict), (d1, res1.verdict))
voidrow = copy.deepcopy(rows_)
c0 = next(r for r in voidrow if r["arm"] == "C")
rep_ = copy.deepcopy(c0)
c0["status"], c0["dead_closes"] = "VOID-SHA", {"tx": 1, "rx": 0, "deaths": 1, "total": 1}      # a replaced void row that had a DEAD close; the replacement (same slot, later) reads 0
rep_["dead_closes"] = {"tx": 0, "rx": 0, "deaths": 0, "total": 0}
voidrow.insert(voidrow.index(c0) + 1, rep_)
d2 = [a for a in fam.score_guard(reg2, {"A": voidrow}, owed=tc.load_owed(os.path.join(HERE, "truth_owed.txt")), n_perm=200).abs_lines if a["clause"] == "DEAD-CLOSE"]
check("a DEAD close on a void row that was then replaced still counts (DEFECT-DIAGNOSE)", len(d2) == 1 and d2[0]["verdict"] == "DEFECT-DIAGNOSE", d2)
nolog = copy.deepcopy(rows_)
next(r for r in nolog if r["arm"] == "C")["dead_closes"] = None
d3 = [a for a in fam.score_guard(reg2, {"A": nolog}, owed=tc.load_owed(os.path.join(HERE, "truth_owed.txt")), n_perm=200).abs_lines if a["clause"] == "DEAD-CLOSE"]
check("a final candidate row with no log reads UNREAD, never ZERO", len(d3) == 1 and d3[0]["verdict"] == "UNREAD", d3)
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
