#!/usr/bin/env python3
"""The rel-failover core session (docs/derivations/reg-rel-failover.md section 6): the registration parse (offbulk-v3, law variant, stall= gauge up, BASE reading 0, ACTS cell A c8, stages A R P M, seat strings),
the stall member token (`[ETA] site=sender ... stall=<share>`, a float, the last line), and the budget within the 5 h cap."""
import hermetic  # noqa: F401
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_b2 as b2  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


reg = po.parse_registration(open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-rel-failover.md"), encoding="utf-8").read())
check("form offbulk-v3, law variant; gauge stall= ran present, up, BASE reading 0, ACTS cell A c8",
      reg["form"] == "offbulk-v3" and reg["variant"] == "law" and reg["law"] == {"token": "stall=", "ran": "present", "direction": "up", "base_reading": "0", "cells": [("A", "c8-100")]}, reg["law"])
check("stages A R P M (no G, no Q), one session, seat strings, exact null, randomised order", po.stages_of(reg) == ["A", "R", "P", "M"] and reg["sessions"] == {"offbulk-1": ["A", "R", "P", "M"]}
      and reg["seat_strings"] == [("BASE", "forbid", "stall_mean_us="), ("CAND", "need", "stall_mean_us=")] and reg["null"] == "exact" and reg["order_seed"] == 7728, reg.get("sessions"))
bu = po.budget(reg)
check("budget: worst 12 140 s, LD_HARD launch + 14 400 s, under the 5 h cap", [(w, h) for _, w, h in bu["sessions"]] == [(12140, 14400)] and not bu["over_cap"], bu)
eta = "2026-12-15T01:00:00Z  INFO x: [ETA] site=sender fhat_us=1950 n=4 zero=0.2500 place_n=1 cold_r=0 cold_ge=0 ref_fl=0 w_cold=0 w_n=0 w_calls=9 stall=0.0900 stall_mean_us=218000"
check("the stall token reads the last [ETA] value as a float, and None on a log without it", b2.read_member_token("stall=", [eta + "\n" + eta.replace("0.0900", "0.1250")], [], None) == 0.125 and b2.read_member_token("stall=", ["[DIAG] t=1.0s"], [], None) is None)
check("stall_mean_us= is not read as stall=", b2.read_member_token("stall=", ["[ETA] site=sender stall_mean_us=5"], [], None) is None)
print("FAILS", fails)
sys.exit(1 if fails else 0)
