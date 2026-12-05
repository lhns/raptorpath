#!/usr/bin/env python3
"""s_stack.py's row witnesses (registration section 4): the repair witness per arm and hand_bind at P as a reading."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_stack as ps  # noqa: E402
import s_stack as sk  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" -- {detail}"))
    fails += 0 if ok else 1


def w(arm, **kw):
    gate = ps.ARM_KIND[arm] in ("S", "F1")
    base = {"cc": "bbr_rs" if gate or arm == "R4" else "bbr", "gate_echo": {"cli": "1" if gate else "0", "srv": "1" if gate else "0"},
            "timer_tok": {"cli": "1" if arm == "F1" else "0", "srv": "1" if arm == "F1" else "0"}, "qcc_block": arm in ("S", "F1", "R4"),
            "gates": ["on"] if gate else ["off"], "hoff_lines": 10, "fs_over": 0, "hand_bind": 0.01 if gate else None, "timer_wanted": arm == "F1",
            "cod": 3000, "rr_med": 0.02, "fill_coded": 900, "wr_cli": True, "wr_srv": True, "pace_ok": True, "pace_echo": "ok", "pace_gate_cli": "1", "delta_echo": "0.05"}
    base.update(kw)
    return base


def labs(arm, stage, cell=ps.C2, **kw):
    return sorted({lab for lab, _ in sk.witness_problems(arm, stage, cell, w(arm, **kw), False)})


check("every fixture arm is LIVE at A c2 (the fixture is sound)", all(labs(a, "A") == [] for a in ("B", "B2", "Z", "S")), {a: labs(a, "A") for a in ("B", "B2", "Z", "S")})
check("an S row with rr median 0, cod > 0 and fill_coded > 0 is LIVE at A (69b: the gate holds rr at 0 while repair is sent and used)", labs("S", "A", rr_med=0.0) == [], labs("S", "A", rr_med=0.0))
check("the same on F1 at P and R4 at R", labs("F1", "P", rr_med=0.0) == [] and labs("R4", "R", rr_med=0.0) == [], (labs("F1", "P", rr_med=0.0), labs("R4", "R", rr_med=0.0)))
check("B, B2 and Z with rr median 0 are VOID-NOREPAIR", all(labs(a, "A", rr_med=0.0) == ["VOID-NOREPAIR"] for a in ("B", "B2", "Z")), {a: labs(a, "A", rr_med=0.0) for a in ("B", "B2", "Z")})
check("cod 0 voids every arm (VOID-NOREPAIR); fill_coded 0 voids every arm (VOID-NOREPAIR-RX)",
      all(labs(a, "A", cod=0) == ["VOID-NOREPAIR"] and labs(a, "A", fill_coded=0) == ["VOID-NOREPAIR-RX"] for a in ("B", "Z", "S")), {a: (labs(a, "A", cod=0), labs(a, "A", fill_coded=0)) for a in ("B", "Z", "S")})
check("hand_bind 0 on S at P is a reading, not a void; at A, R and M it is VOID-INERT",
      labs("S", "P", hand_bind=0.0) == [] and all(labs("S", s, hand_bind=0.0) == ["VOID-INERT"] for s in ("A", "R", "M")), (labs("S", "P", hand_bind=0.0), [labs("S", s, hand_bind=0.0) for s in "ARM"]))
print("FAILS", fails)
sys.exit(1 if fails else 0)
