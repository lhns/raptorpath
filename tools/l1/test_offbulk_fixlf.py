#!/usr/bin/env python3
"""The fix-loss-feed-local guard (docs/derivations/reg-fix-loss-feed-local.md, fixture fixtures/offbulk/fixlf_reg.md): the registration parse (offbulk-v3, law gauge lfm= ran present, ACTS cell Q c8, core A R P M Q,
one session G A R Q P M, seat strings, order seed, budget), the fixture equal to the registration block, and the lfm= reading (a scalar on the last [DIAG] tick)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_gauge as og  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


txt = open(os.path.join(HERE, "..", "..", "docs", "derivations", "reg-fix-loss-feed-local.md"), encoding="utf-8").read()
reg = po.parse_registration(txt)
check("law gauge lfm=, ran present, up, BASE reading 0, ACTS cell Q c8 only", reg["law"] == {"token": "lfm=", "ran": "present", "direction": "up", "base_reading": "0", "cells": [("Q", "c8-100")]}, reg["law"])
check("offbulk-v3, core A R P M Q, one session G A R Q P M, exact null, order seed 6143",
      reg.get("form") == "offbulk-v3" and po.core_of(reg) == ("A", "R", "P", "M", "Q") and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "Q", "P", "M"]} and reg["null"] == "exact" and reg["order_seed"] == 6143, reg)
check("pins: BASE main e0cf6c40, CAND engine commit 92d0a959", reg["base_commit"] == "e0cf6c408821dda49932b1f5ec24a809dd34700f" and "92d0a959473c88f644860edc710e932677fc82f3" in txt)
check("seat strings: BASE forbids lfm= and ldm, CAND needs both", po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("forbid", "lfm="), ("forbid", "ldm")] and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("need", "lfm="), ("need", "ldm")])
check("budget: worst 15 790 s, LD_HARD launch + 17 100 s, within the cap", [(w, h) for _, w, h in po.budget(reg)["sessions"]] == [(15790, 17100)] and not po.budget(reg)["over_cap"])
fx = open(os.path.join(HERE, "fixtures", "offbulk", "fixlf_reg.md"), encoding="utf-8").read()
blk = "## Off-Bulk guard (form:" + txt.split("## Off-Bulk guard (form:", 1)[1].split("\n```", 1)[0]
check("the fixture is the registration block", fx.strip() == blk.strip())
check("lfm= reads the last [DIAG] tick's scalar; a log without it reads None", og.read_token(["[DIAG] t=1 lfm=0", "[DIAG] t=9 lfm=31 ldm1=0/4"], "lfm=") == 31 and og.read_token(["[DIAG] t=1 cum=3"], "lfm=") is None)
lw = reg["law"]
rows = lambda arm, v: [{"arm": arm, "cell": "c8-100", "stage": "Q", "seed": "42", "rep": i + 1, "status": "LIVE", "law": {"lfm": x}} for i, x in enumerate(v)]  # noqa: E731
check("ACTS with BASE silent and C above 0; BLIND when C never printed; INERT when C reads 0",
      og.law_reads(rows("B", [None] * 12), rows("C", [5, 3, 8, 2, 9, 4, 6, 7, 3, 5, 4, 2]), lw, 2)["reads"] == "ACTS" and og.law_reads(rows("B", [None] * 12), rows("C", [None] * 12), lw, 2)["reads"] == "BLIND"
      and og.law_reads(rows("B", [None] * 12), rows("C", [0] * 12), lw, 2)["reads"] == "INERT")
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
