#!/usr/bin/env python3
"""The off-Bulk guard's three dry runs (docs/derivations/guard-offbulk.md section 9), read from compact extracts of the stored rows
(fixtures/offbulk/, PROVENANCE.txt): S06 (VM batch 1 guard 2) must read ABS-FAIL, plan 69's Z against B (identity variant) must read
NOT-IDENTICAL, and the E15 closure must require stages A, M, C and E (guard_stages.py)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FX = os.path.join(HERE, "fixtures", "offbulk")

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


import offbulk_family as fam  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import truth_check as tc  # noqa: E402
import guard_stages as gs  # noqa: E402

N_PERM = 10000
OWED = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))

# ---- S06: VM batch 1 guard 2 (S1 = BASE with copies, S2 = the no-copy CAND), law variant -------------------------------------------------------
sa = rw.load_rows(os.path.join(FX, "sa.rows"))
reg06 = {"variant": "law", "base_arm": "S1", "cand_arm": "S2", "law": {"token": "taper", "ran": "present", "direction": "down", "base_reading": "taper > 0"},
         "trade": [], "readouts": {}, "fixes_input": None}
res = fam.score_guard(reg06, {"A": sa}, owed=OWED, n_perm=N_PERM)
check("S06: the verdict is ABS-FAIL (c8 T-loss out of band on S2, in band on S1)", res.verdict == "ABS-FAIL", (res.verdict, res.fired))
tl = [a for a in res.abs_lines if a["clause"] == "T-loss" and a["cell"] == "c8-100"]
check("S06: the T-loss reading names c8, BASE in band and CAND out", tl and tl[0]["verdict"] == "ABS-FAIL" and tl[0]["base"][0] >= 0.90 and tl[0]["base"][1] <= 1.10 and tl[0]["cand"][1] > 2.0 and tl[0]["n_out_cand"] >= 12, tl)
check("S06: A c2 reads ACTS (taper moves down)", res.stage_cells[("A", "c2-100")]["law_reads"] == "ACTS", res.stage_cells[("A", "c2-100")])
check("S06: the family flags too (CPU), so without the truth clause it would read FAIL or HOLD-CONFIRM", res.family["p"] <= 0.05, res.family["p"])

# ---- plan 69 Z against B (identity variant): NOT-IDENTICAL ------------------------------------------------------------------------------------
ha = rw.load_rows(os.path.join(FX, "hoff_a.rows"))
hrt = rw.load_rows(os.path.join(FX, "hoff_rt.rows"))
reg69 = {"variant": "identity", "base_arm": "B", "cand_arm": "Z", "law": None, "trade": [], "readouts": {}, "fixes_input": None}
res = fam.score_guard(reg69, {"A": ha, "R": hrt}, owed=OWED, n_perm=N_PERM, confirm={"p": 0.0003})
check("plan 69 Z/B: NOT-IDENTICAL (RT cpu +8 / +14 %, rank p 0.0001)", res.verdict == "NOT-IDENTICAL", (res.verdict, res.fired, res.family))
check("plan 69 Z/B: A c8 is held (both arms out of band, class on the owed list), not scored", res.stage_cells[("A", "c8-100")]["role"] == "veto", res.stage_cells[("A", "c8-100")])
res2 = fam.score_guard(reg69, {"A": ha, "R": hrt}, owed=OWED, n_perm=N_PERM)
check("plan 69 Z/B without a confirmation run reads HOLD-CONFIRM with confirm=pending", res2.verdict == "HOLD-CONFIRM" and res2.family["confirm"] == "pending", (res2.verdict, res2.family))

# ---- the E15 closure ---------------------------------------------------------------------------------------------------------------------------
st = gs.stage_rule(os.path.join(FX, "ledger_e15.yaml"), os.path.join(HERE, "guard_reads.yaml"), start=["E15"])
check("E15: closure K04 K05 K08 K06 K07 G01 at depth 2", sorted(st["closure"]) == sorted(["E15", "K04", "K05", "K08", "K06", "K07", "G01"]), st["closure"])
check("E15: stages A, M (core) and C, E (extensions) are required", set("AMCE") <= set(st["required"]) and st["required"] == ["A", "R", "P", "M", "E", "C"], st["required"])
check("E15: C also runs at c8 (K05 reads multipath)", st["cells"]["C"] == ["c2-100", "c8-100"], st["cells"])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
