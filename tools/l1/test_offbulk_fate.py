#!/usr/bin/env python3
"""The fix-fate-span guard (docs/derivations/reg-fix-fate-span.md, its fixture fixtures/offbulk/fate_span_reg.md): the registration parse (law gauge fsp=, ran present, ACTS cells Q c8 and A c8, core A R P M Q,
one session in the order G A R Q P M, seat strings with a need and a forbid on the candidate, order seed, budget), the fixture equal to the registration block, and the fsp= reading (first field of `moved/repairs`)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import re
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


REG = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-fix-fate-span.md")
FIX = os.path.join(HERE, "fixtures", "offbulk", "fate_span_reg.md")
txt = open(REG, encoding="utf-8").read()
reg = po.parse_registration(txt)
check("the registration parses: law gauge fsp=, ran present, up, BASE reading 0, ACTS cells Q c8 and A c8",
      reg["law"] == {"token": "fsp=", "ran": "present", "direction": "up", "base_reading": "0", "cells": [("Q", "c8-100"), ("A", "c8-100")]}, reg["law"])
check("core A R P M Q, no extension, one session in the order G A R Q P M, exact null, order seed 7880",
      reg["core_q"] and po.core_of(reg) == ("A", "R", "P", "M", "Q") and reg["extensions"] == [] and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "Q", "P", "M"]} and reg["null"] == "exact" and reg["order_seed"] == 7880, reg)
check("pins: BASE is main 7c363c1a, the candidate engine commit 46cedc70", reg["base_commit"] == "7c363c1ad03e11cada469ef8612232ed312c02c4" and "46cedc707bd1c67c3098343e199330c5df18c37c" in txt)
check("seat strings: BASE needs RWM_FATE_SPAN (main's switch), CAND needs fsp= and must not hold RWM_FATE_SPAN (switch deleted)",
      po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("need", "RWM_FATE_SPAN")] and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("need", "fsp="), ("forbid", "RWM_FATE_SPAN")], (po.strings(reg, "BASE"), po.strings(reg, "CAND")))
bu = po.budget(reg)
check("budget: session worst 15 790 s, LD_HARD launch + 17 100 s, within the 5 h cap", [(w, h) for _, w, h in bu["sessions"]] == [(15790, 17100)] and not bu["over_cap"], bu)
fx = open(FIX, encoding="utf-8").read()
blk = "## Off-Bulk guard (form:" + txt.split("## Off-Bulk guard (form:", 1)[1].split("\n## ", 1)[0]
check("the fixture is the registration block, byte for byte", fx.strip() == blk.strip())
check("fsp= reads the first field (moved) of the last [DIAG] tick; a log without it reads None",
      og.read_token(["[DIAG] t=1.0 cum=10 fsp=0/2 tpc=0/1", "[DIAG] t=9.0 cum=120 fsp=7/9 tpc=1/4"], "fsp=") == 7 and og.read_token(["[DIAG] t=1.0 cum=10 tpc=0/1"], "fsp=") is None)
lw = reg["law"]
rows = lambda arm, v: [{"arm": arm, "cell": "c8-100", "stage": "Q", "seed": "42", "rep": i + 1, "status": "LIVE", "law": {"fsp": x}} for i, x in enumerate(v)]  # noqa: E731
check("ACTS: BASE prints no fsp= (main prints it only with its switch), every C row above 0; BLIND when C never printed it; INERT when C reads 0 throughout",
      og.law_reads(rows("B", [None] * 12), rows("C", [5, 3, 8, 2, 9, 4, 6, 7, 3, 5, 4, 2]), lw, 2)["reads"] == "ACTS" and og.law_reads(rows("B", [None] * 12), rows("C", [None] * 12), lw, 2)["reads"] == "BLIND"
      and og.law_reads(rows("B", [None] * 12), rows("C", [0] * 12), lw, 2)["reads"] == "INERT")
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
