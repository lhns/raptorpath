#!/usr/bin/env python3
"""Tests for g1_rule16.py (the rule-16 G1 c2 clause). Run: python3 test_g1_rule16.py"""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import sys

import g1_rule16 as g

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    fails += 0 if ok else 1


def row(gp, egress, src):
    return {"goodput_mbit": gp, "egress": egress, "src": src}


B = [row(99.8, [500, 538], 1000)] * 3
check("headroom: 99.8 of 100 Mbit leaves 0.2 %", abs(g.headroom(100, 99.8) - 0.002) < 1e-9)
check("wire_overhead: egress over all legs per source datagram", g.wire_overhead([500, 538], 1000) == 1.038 and g.wire_overhead([], 1000) is None and g.wire_overhead([5], 0) is None)
r = g.c2_clause([row(99.8, [498, 538], 1000)] * 3, B, 100.0, 1.0)
check("c2 busy link (0.2 % headroom): the axis is wire overhead, NOT goodput; S/B 0.998 <= 1.0 holds", r["axis"] == "wire_overhead" and r["ok"] is True and abs(r["ratio"] - 1036 / 1038) < 1e-9, r)
r = g.c2_clause([row(99.8, [510, 538], 1000)] * 3, B, 100.0, 1.0)
check("c2 busy link: S/B wire overhead above the bound fails", r["axis"] == "wire_overhead" and r["ok"] is False, r)
r = g.c2_clause([row(70.0, [500, 538], 1000)] * 3, B, 100.0, 1.0)
check("rule 16: a goodput collapse on a busy link carries NO throughput verdict (the goodput does not enter the clause)", r["axis"] == "wire_overhead" and r["ok"] is True, r)
r = g.c2_clause([row(90.0, [500, 538], 1000)] * 3, [row(80.0, [500, 538], 1000)] * 3, 100.0, 0.97)
check("20 % headroom: goodput S/B 1.125 >= 0.97 is scored on goodput", r["axis"] == "goodput" and r["ok"] is True, r)
r = g.c2_clause([row(70.0, [500, 538], 1000)] * 3, [row(80.0, [500, 538], 1000)] * 3, 100.0, 0.97)
check("20 % headroom: goodput S/B 0.875 < 0.97 fails", r["axis"] == "goodput" and r["ok"] is False, r)
r = g.c2_clause([{"goodput_mbit": 99.8}] * 3, B, 100.0, 1.0)
check("busy link without [TRUTH] egress / src on S: not readable (None), never a pass", r["ok"] is None and r["axis"] == "wire_overhead", r)
check("no baseline rows: the headroom cannot be read (None)", g.c2_clause([], [], 100.0, 1.0)["ok"] is None)
check("the 5 % boundary: exactly 5 % headroom scores goodput (rule 16 is 'below 5 %')", g.c2_clause([row(95.0, [1], 1)], [row(95.0, [1], 1)], 100.0, 1.0)["axis"] == "goodput")
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
