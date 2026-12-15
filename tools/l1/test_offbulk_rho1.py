#!/usr/bin/env python3
"""The rel-realtime-rho1 guard (docs/derivations/reg-rel-realtime-rho1.md, fixture fixtures/offbulk/realtime_rho1_reg.md): the registration parse (core override R, Q, Arm env on both arms, the `rho-default` witness, seat
strings), the fixture equal to the registration block, and the arm-specific rho witness (B false and C true at both ends, else VOID-RHO)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


txt = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-rel-realtime-rho1.md"), encoding="utf-8").read()
reg = po.parse_registration(txt)
check("core R Q (override), one session R Q, witness rho-default, no law gauge, order seed 3517, exact null",
      po.core_of(reg) == ("R", "Q") and reg["sessions"] == {"offbulk-1": ["R", "Q"]} and reg["witnesses"] == ("rho-default",) and reg["law"] is None and reg["order_seed"] == 3517 and reg["null"] == "exact", reg)
check("both arms carry RWM_C_RELIABLE=0 (no rho flag: the default decides) at R and Q", po.armspec(reg, "R", "c2-100", "B")[3] == ["RWM_C_RELIABLE=0"] and po.armspec(reg, "Q", "c8-100", "C")[3] == ["RWM_C_RELIABLE=0"])
check("seat strings: BASE forbids `partial delivery`, CAND needs it", po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("forbid", "partial delivery")] and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("need", "partial delivery")], (po.strings(reg, "BASE"), po.strings(reg, "CAND")))
fx = open(os.path.join(HERE, "fixtures", "offbulk", "realtime_rho1_reg.md"), encoding="utf-8").read()
check("the fixture is the registration block", fx.strip() == ("## Off-Bulk guard (form:" + txt.split("## Off-Bulk guard (form:", 1)[1]).strip())
w = {"cod": 5, "rr_med": 1, "fill_coded": 5}
vr = lambda arm, c, s: [p[0] for p in po.witness_problems("R", "c2-100", arm, dict(w, wr_cli=c, wr_srv=s), reg, "new") if p[0] == "VOID-RHO"]  # noqa: E731
check("the witness: B false/false and C true/true pass; the swapped side, one end wrong or a missing echo voids the row (VOID-RHO)",
      vr("B", False, False) == [] and vr("C", True, True) == [] and vr("B", True, True) == ["VOID-RHO"] and vr("C", False, False) == ["VOID-RHO"] and vr("C", True, False) == ["VOID-RHO"] and vr("C", None, None) == ["VOID-RHO"])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
