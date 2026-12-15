#!/usr/bin/env python3
"""The hint-queue-target guard (docs/derivations/reg-hint-queue-target.md): the registration parse (form offbulk-v3, law variant, scw= level gauge read as the post-boot median of the path sum, ran present,
direction down, ACTS cells), the session (G A R P M Q), the budget (within the 5 h cap), and row_stat on scw= (the sum over paths per tick, post-boot median)."""
import hermetic  # noqa: F401
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_b1 as b1  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


REG = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-hint-queue-target.md")
reg = po.parse_registration(open(REG, encoding="utf-8").read())
check("form offbulk-v3, law variant, one candidate", reg["form"] == "offbulk-v3" and reg["variant"] == "law", (reg["form"], reg["variant"]))
check("law gauge scw=, ran present, direction down, stat median, ACTS cells",
      reg["law"] == {"token": "scw=", "ran": "present", "direction": "down", "base_reading": None, "stat": "median", "cells": [("A", "c8-100"), ("Q", "c8-100"), ("R", "c2-100"), ("M", "c2-100")]}, reg["law"])
check("core A R P M Q, one session G A R P M Q, exact null, randomised order", reg["core_q"] and po.core_of(reg) == ("A", "R", "P", "M", "Q") and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "P", "M", "Q"]}
      and reg["null"] == "exact" and reg["order_seed"] == 7621, reg.get("sessions"))
bu = po.budget(reg)
check("budget: session worst 15 790 s, LD_HARD launch + 17 100 s, within the cap", [(w, h) for _, w, h in bu["sessions"]] == [(15790, 17100)] and not bu["over_cap"], bu)
check("BASE pin is main's head the registration names", reg["base_commit"].startswith("182b0d87"), reg.get("base_commit"))


def tick(t, scws):
    return f"[DIAG] t={t:.1f}s cum=500/0/500 " + " ".join(f"p{i}:infl=100/1 scw={v}" for i, v in enumerate(scws))


lines = [tick(1.0, [8, 8])] + [tick(5.0 + k, [100, 200]) for k in range(5)] + [tick(11.0, [1000, 2000])]
rs = b1.row_stat(lines, "scw=", "median")
check("row_stat scw= is the median over post-boot ticks of the sum over paths", rs == 300, rs)
check("row_stat scw= is None when no tick prints it", b1.row_stat(["[DIAG] t=6.0s cum=500/0/500 p0:infl=1/1"], "scw=", "median") is None)
print("FAILS", fails)
sys.exit(1 if fails else 0)
