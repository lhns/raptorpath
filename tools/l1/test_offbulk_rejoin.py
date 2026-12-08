#!/usr/bin/env python3
"""Session A of the leg-rejoin guard on the off-Bulk family: the registration fixture parses (identity variant, randomised order, exact null, seat strings, idle witness), the seat strings reach plan_offbulk.strings,
and the `[RJ]` idle witness reads the engine's line (offbulk_rj.py)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_rj as rj  # noqa: E402
import plan_offbulk as po  # noqa: E402

FAILS = 0


def check(name, ok, detail=""):
    global FAILS
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" -- {detail}"))
    FAILS += 0 if ok else 1


reg = po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_reg.md"), encoding="utf-8").read())
check("the registration fixture is the identity variant with a randomised order and the exact null, no extensions, no batch, no default-off arm",
      reg["variant"] == "identity" and reg["order_seed"] is not None and reg["null"] == "exact" and reg["extensions"] == [] and not po.is_batch(reg) and not reg["default_off"] and reg["cand_arm"] == "C", reg)
check("`Seat strings` reach the seat check: BASE forbids [RJ] and rj_bytes, CAND needs them (and both still need RWM_STORE)",
      po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("forbid", "[RJ]"), ("forbid", "rj_bytes")] and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("need", "[RJ]"), ("need", "rj_bytes")], (po.strings(reg, "BASE"), po.strings(reg, "CAND")))
check("a registration without `Seat strings` / `Idle witness` keeps the old seat check and has no witness", po.strings(dict(reg, seat_strings=[]), "BASE") == [("need", "RWM_STORE")] and not po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_reg.md"), encoding="utf-8").read().replace("- Idle witness", "- Idlewitness"))["idle_witness"])
try:
    po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_reg.md"), encoding="utf-8").read().replace("BASE forbids", "BASE bans"))
    check("a malformed seat-strings item is an error, never silently dropped", False)
except ValueError:
    check("a malformed seat-strings item is an error, never silently dropped", True)
line = "[RJ] t=9.0s leg0=gen:1,deaths:2,attempts:3,abandoned:0,rj_bytes:0,swaps:1,swap_live:0,incomings:0,drained:0,unread_dropped:0 leg1=gen:0,deaths:1,attempts:1,abandoned:0 refused=4"
check("the witness reads the LAST [RJ] line, summing the legs; no line reads idle by absence", rj.read_rj(["x", "[RJ] t=1s leg0=gen:0,deaths:0,attempts:0 refused=0", line]) == {"lines": 2, "deaths": 3, "attempts": 4, "refused": 4}
      and rj.read_rj(["[DIAG] t=1"]) == {"lines": 0, "deaths": 0, "attempts": 0, "refused": 0})
check("the two ends of a row merge by sum", rj.merge(rj.read_rj([line]), rj.read_rj([])) == {"lines": 1, "deaths": 3, "attempts": 4, "refused": 4})
_a = open(os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_reg.md"), encoding="utf-8").read().splitlines()
_e = open(os.path.join(HERE, "fixtures", "offbulk", "rejoin_a_e_reg.md"), encoding="utf-8").read().splitlines()
_regE = po.parse_registration(chr(10).join(_e))
check("the stage-E fixture (the guard's own session offbulk-2) is the session-A registration with only the comment, the Stages line (extensions E) and the Budget line changed: same seats, seed, null, seat strings",
      len(_a) == len(_e) and [i for i, (x, y) in enumerate(zip(_a, _e)) if x != y] == [0, 8, 17] and _regE["extensions"] == ["E"] and {k: _regE[k] for k in ("variant", "order_seed", "null", "seat_strings", "base_commit", "cand_commit")} == {k: reg[k] for k in ("variant", "order_seed", "null", "seat_strings", "base_commit", "cand_commit")}, [i for i, (x, y) in enumerate(zip(_a, _e)) if x != y])
print("ALL OK" if not FAILS else f"FAILED {FAILS}")
sys.exit(1 if FAILS else 0)
