#!/usr/bin/env python3
"""The rt-symbol-1200 guard (docs/derivations/reg-rt-symbol-1200.md; a re-run of reg-hint-symbol-size at tag hints-frozen): the registration parse (Realtime-only core R, Q; extension L;
no law gauge; the `symbol-size` row witness), the budget, the core override (a core list without A, P, M), and the witness void (the echo must read 512 on B and 1200 on C)."""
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
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


txt = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-rt-symbol-1200.md"), encoding="utf-8").read()
reg = po.parse_registration(txt)
check("offbulk-v3, no law gauge, witness symbol-size, core R Q (override), extension L, one session R Q L, exact null, order seed 4416",
      reg.get("form") == "offbulk-v3" and reg["law"] is None and reg["witnesses"] == ("symbol-size",) and po.core_of(reg) == ("R", "Q") and po.stages_of(reg) == ["R", "Q", "L"]
      and reg["sessions"] == {"offbulk-1": ["R", "Q", "L"]} and reg["null"] == "exact" and reg["order_seed"] == 4416, reg)
check("budget: worst 5 300 s, LD_HARD launch + 9 000 s, within the cap", [(w, h) for _, w, h in po.budget(reg)["sessions"]] == [(5300, 9000)] and not po.budget(reg)["over_cap"], po.budget(reg))
check("pins: BASE main 730db880, CAND b8bcee71", reg["base_commit"].startswith("730db880") and reg["cand_commit"].startswith("b8bcee71"), (reg.get("base_commit"), reg.get("cand_commit")))
w = {"cod": 5, "rr_med": 1, "fill_coded": 5, "wr_cli": True, "wr_srv": True}
vs = lambda arm, n: [p[0] for p in po.witness_problems("R", "c2-100", arm, dict(w, symbol_size=n), reg, "new") if p[0] == "VOID-SEAT"]  # noqa: E731
check("the witness: B 512 and C 1200 pass; the swapped or missing echo voids the row (VOID-SEAT)", vs("B", 512) == [] and vs("C", 1200) == [] and vs("C", 512) == ["VOID-SEAT"] and vs("B", 1200) == ["VOID-SEAT"] and vs("C", None) == ["VOID-SEAT"])
echo = ["\x1b[2m2026-12-14T19:51:11.713205Z\x1b[0m \x1b[32m INFO\x1b[0m window mode: clamping TUN MTU to fit one packet per symbol \x1b[3mmtu\x1b[0m\x1b[2m=\x1b[0m1196 \x1b[3msymbol_size\x1b[0m\x1b[2m=\x1b[0m1200",
        "INFO connected and handshake complete \x1b[3mlocal_symbol_size\x1b[0m\x1b[2m=\x1b[0m1200 \x1b[3mpeer_symbol_size\x1b[0m\x1b[2m=\x1b[0m512"]
got = [so.symbol_size_echo(echo), so.symbol_size_echo(echo[::-1]), so.symbol_size_echo([echo[0].replace("m1200", "m512")]), so.symbol_size_echo([echo[1]]), so.symbol_size_echo("\n".join(echo)), so.symbol_size_echo(None)]
check("the reader: the clamp line's size with or without ANSI escapes, never the handshake's local_/peer_symbol_size", got == [1200, 1200, 512, None, 1200, None], got)
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
