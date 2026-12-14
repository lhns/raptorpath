#!/usr/bin/env python3
"""The hint-symbol-size guard (docs/derivations/reg-hint-symbol-size.md, fixture fixtures/offbulk/hints_reg.md): the registration parse (Realtime-only core R, Q; extensions L, E; no law gauge; the
`symbol-size` row witness), the fixture equal to the registration block, the core override (a core list without A, P, M), and the witness void (the echo must read 512 on B and 1200 on C)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


txt = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-hint-symbol-size.md"), encoding="utf-8").read()
reg = po.parse_registration(txt)
check("offbulk-v3, no law gauge, witness symbol-size, core R Q (override), extensions L E, one session R Q E L, exact null, order seed 4416",
      reg.get("form") == "offbulk-v3" and reg["law"] is None and reg["witnesses"] == ("symbol-size",) and po.core_of(reg) == ("R", "Q") and po.stages_of(reg) == ["R", "Q", "L", "E"]
      and reg["sessions"] == {"offbulk-1": ["R", "Q", "E", "L"]} and reg["null"] == "exact" and reg["order_seed"] == 4416, reg)
check("budget: worst 6 860 s, LD_HARD launch + 9 000 s, within the cap", [(w, h) for _, w, h in po.budget(reg)["sessions"]] == [(6860, 9000)] and not po.budget(reg)["over_cap"])
fx = open(os.path.join(HERE, "fixtures", "offbulk", "hints_reg.md"), encoding="utf-8").read()
check("the fixture is the registration block", fx.strip() == ("## Off-Bulk guard (form:" + txt.split("## Off-Bulk guard (form:", 1)[1]).strip())
check("a registration listing the full core keeps today's core (no override)", po.core_of(po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "inflight_main_reg.md"), encoding="utf-8").read())) == po.CORE)
w = {"cod": 5, "rr_med": 1, "fill_coded": 5, "wr_cli": True, "wr_srv": True}
vs = lambda arm, n: [p[0] for p in po.witness_problems("R", "c2-100", arm, dict(w, symbol_size=n), reg, "new") if p[0] == "VOID-SEAT"]  # noqa: E731
check("the witness: B 512 and C 1200 pass; the swapped or missing echo voids the row (VOID-SEAT)", vs("B", 512) == [] and vs("C", 1200) == [] and vs("C", 512) == ["VOID-SEAT"] and vs("B", 1200) == ["VOID-SEAT"] and vs("C", None) == ["VOID-SEAT"])
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
