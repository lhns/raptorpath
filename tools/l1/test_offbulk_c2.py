#!/usr/bin/env python3
"""The C2 guard (docs/derivations/reg-c2-probertt-nofull.md): the registration parse (the `;`-terminated Law gauge clauses), the qnfs reader as the law gauge, the ACTS / BLIND reading with BASE's reading 0 by
construction, and the host merge rule (c2_merge.py)."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c2_merge as cm  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


REG = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-c2-probertt-nofull.md")
reg = po.parse_registration(open(REG, encoding="utf-8").read())
law = reg["law"]
check("the registration parses: law gauge qnfs=, ran > 0, up, BASE reading 0, ACTS cells A c2 and M c2 (the `;`-terminated clauses)",
      law == {"token": "qnfs=", "ran": "> 0", "direction": "up", "base_reading": "0", "cells": [("A", "c2-100"), ("M", "c2-100")]}, law)
check("the registration: core A R P M, no extension, one session (G A R P M), seat strings, order seed", reg["extensions"] == [] and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "P", "M"]}
      and reg["seat_strings"] == [("BASE", "forbid", "qnfs="), ("CAND", "need", "qnfs=")] and reg["base_commit"].startswith("c35ba0db") and reg["cand_commit"].startswith("e9efeb08"), reg)
check("an older registration's trailing `ACTS cells` / `BASE reading` still parse (the inflight block)", po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "inflight_main_reg.md"), encoding="utf-8").read())["law"]["cells"] == [("A", "c2-100"), ("M", "c2-100")])

QCC = ["[QCC] t=4.0s p0:qm=S qrt_us=1 qnfs=1 p1:qm=S qrt_us=1 qnfs=0", "[QCC] t=9.0s p0:qm=B qrt_us=1 qnfs=3 p1:qm=B qrt_us=1 qnfs=2"]
check("qnfs reads as the sum over the path blocks of the last [QCC] tick; a log without it reads None", b2.read_member_token("qnfs=", QCC, []) == 5 and b2.read_member_token("qnfs=", ["[QCC] t=4.0s p0:qm=S qrt_us=1"], []) is None)


def rows(arm, vals):
    return [{"arm": arm, "cell": "c2-100", "stage": "A", "seed": "42", "rep": i + 1, "status": "LIVE", "law": {"qnfs": v}} for i, v in enumerate(vals)]


lw = {"token": "qnfs=", "ran": "> 0", "direction": "up", "base_reading": "0"}
acts = og.law_reads(rows("B", [None] * 12), rows("C", [3, 4, 2, 5, 3, 4, 2, 3, 4, 5, 2, 3]), lw, 2)
check("ACTS: BASE prints no qnfs (reads 0 by construction), every C row > 0", acts["reads"] == "ACTS", acts)
blind = og.law_reads(rows("B", [None] * 12), rows("C", [0] * 12), lw, 2)
check("BLIND: every C row reads qnfs = 0 (the VM's legs left Startup before ProbeRtt)", blind["reads"] == "BLIND", blind)


def mk(path, rws):
    import json
    with open(path, "w", encoding="utf-8") as fh:
        for r in rws:
            fh.write("P69ROW " + json.dumps(r) + "\n")


def row(arm, cell, i, mbps, cpu, status="LIVE", dnf=False):
    return {"arm": arm, "cell": cell, "stage": "A", "seed": str(40 + i), "rep": i, "status": status, "dnf": dnf, "rc": 0, "mbps": mbps, "cpu_cli": cpu, "cpu_srv": 1.0, "bytes": 1_000_000_000,
            "inorder_mean": 10.0, "coded_share": 0.1, "w69": {}}


def run(cmult=1.0, gmult=1.0, bad_row=None, label="PASS", low=False):
    d = tempfile.mkdtemp()
    led = {}
    for s in ("A", "R"):
        rs = []
        for i in range(1, 7):
            rs.append(row("B", "c2-100", i, 100.0, 40.0))
            rs.append(row("C", "c2-100", i, 100.0 * gmult, 40.0 * cmult))
        if low and s == "A":
            rs[-1] = row("C", "c2-100", 6, 30.0, 40.0)
        if bad_row and s == "R":
            rs[-1] = row("C", "c2-100", 6, 100.0 * gmult, 40.0 * cmult, **bad_row)
        for r in rs:
            r["stage"] = s
        led[s] = os.path.join(d, s + ".log")
        mk(led[s], rs)
    g = os.path.join(d, "g.txt")
    open(g, "w").write(f"GUARD-VERDICT {label} default_off=no cand=x base=y\n")
    return cm.lines(g, led)


def last(ls):
    return ls[-1]


ok = run()
check("clean rows: L1-L4 HOLD and MERGE", all(" HOLDS " in x for x in ok[:4]) and last(ok).startswith("MERGE-RULE c2=MERGE"), ok)
check("L1 REFUTED when client CPU per GB is 1.20 x B's: NO-MERGE", " REFUTED " in run(cmult=1.20)[0] and last(run(cmult=1.20)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L2 REFUTED when Realtime goodput is 0.90 x B's: NO-MERGE", " REFUTED " in run(gmult=0.90)[1] and last(run(gmult=0.90)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L3 REFUTED when a C row is a DNF: NO-MERGE", " REFUTED " in run(bad_row={"dnf": True})[2] and last(run(bad_row={"dnf": True})).startswith("MERGE-RULE c2=NO-MERGE"))
check("L4 REFUTED when one C row sits below 0.5 x B's median (30 against 100): NO-MERGE", " REFUTED " in run(low=True)[3] and last(run(low=True)).startswith("MERGE-RULE c2=NO-MERGE"), run(low=True))
for lab in ("FAIL", "ABS-FAIL", "HOLD-CONFIRM"):
    check(f"guard verdict {lab} is a refutation: NO-MERGE", last(run(label=lab)).startswith("MERGE-RULE c2=NO-MERGE"))
for lab in ("GUARD-BLIND", "HOLD-UNPREDICTED", "NEEDS-MORE"):
    check(f"guard verdict {lab} does not block: MERGE", last(run(label=lab)).startswith("MERGE-RULE c2=MERGE"))

print("FAILS", fails)
sys.exit(1 if fails else 0)
