#!/usr/bin/env python3
"""The retire-dup-send guard (docs/derivations/reg-retire-dup-send.md, fixture fixtures/offbulk/retire_dup_send_reg.md): the registration parse (core override R, Q, Arm env on both arms, no row-witness token, seat
strings: BASE has the deleted send's message, CAND does not), the fixture equal to the registration block, and the stage rho rule (window_reliable true at both ends on both arms, else VOID-RHO)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_offbulk as po  # noqa: E402

fails = 0
MSG = "failed to send redundant source symbol"


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


txt = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-retire-dup-send.md"), encoding="utf-8").read()
reg = po.parse_registration(txt)
check("core R Q (override), one session R Q, no row witness, no law gauge, order seed 2961, exact null",
      po.core_of(reg) == ("R", "Q") and reg["sessions"] == {"offbulk-1": ["R", "Q"]} and reg["witnesses"] == () and reg["law"] is None and reg["order_seed"] == 2961 and reg["null"] == "exact", reg)
check("both arms carry RWM_C_RELIABLE=0 (no rho flag: the default decides) at R and Q", po.armspec(reg, "R", "c2-100", "B")[3] == ["RWM_C_RELIABLE=0"] and po.armspec(reg, "Q", "c8-100", "C")[3] == ["RWM_C_RELIABLE=0"])
check("seat strings: BASE needs the redundant-send message, CAND forbids it",
      po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("need", MSG)] and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("forbid", MSG)], (po.strings(reg, "BASE"), po.strings(reg, "CAND")))
fx = open(os.path.join(HERE, "fixtures", "offbulk", "retire_dup_send_reg.md"), encoding="utf-8").read()
check("the fixture is the registration block", fx.strip() == ("## Off-Bulk guard (form:" + txt.split("## Off-Bulk guard (form:", 1)[1]).strip())
w = {"cod": 5, "rr_med": 1, "fill_coded": 5}
vr = lambda arm, c, s: [p[0] for p in po.witness_problems("Q", "c8-100", arm, dict(w, wr_cli=c, wr_srv=s), reg, "new") if p[0] == "VOID-RHO"]  # noqa: E731
check("rho = 1 on both arms: true/true passes on B and C; a false or missing echo voids the row (VOID-RHO)",
      vr("B", True, True) == [] and vr("C", True, True) == [] and vr("B", False, False) == ["VOID-RHO"] and vr("C", True, False) == ["VOID-RHO"] and vr("C", None, None) == ["VOID-RHO"])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
