#!/usr/bin/env python3
"""The idle-restart guard (docs/derivations/reg-idle-restart.md): the registration parse (law gauge qidr=, ran present, ACTS cells TF/f200p100 and R/c2-100, registration stage TF with arms C v B, 12 groups),
the frame cell f200p100 (100 ms period, selectable only by a registration that lists it; old f200 / f400 unchanged), the single-law reader of a member token (qidr= on [QCC], summed over paths on the last tick),
the row maximum qbw_max, the law-only ACTS cell in the scorer, and the host merge rule (c2_merge.py) with PROMOTION L5 and PROMOTION-INFO TF."""
import hermetic  # noqa: F401  (no launch env leaks into a test)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c2_merge as cm  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import plan_offbulk as po  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


FX = os.path.join(HERE, "fixtures", "offbulk")
REG = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-idle-restart.md")
reg = po.parse_registration(open(REG, encoding="utf-8").read())
law = reg["law"]
check("the registration parses: law gauge qidr=, ran present, up, BASE reading 0, ACTS cells TF/f200p100 and R/c2-100",
      law == {"token": "qidr=", "ran": "present", "direction": "up", "base_reading": "0", "cells": [("TF", "f200p100"), ("R", "c2-100")]}, law)
check("the registration: core A R P M (no Q), registration stage TF with arms B and C on the frame cell f200p100, one session G A R P M TF, seat strings, order seed 7316, exact null",
      po.core_of(reg) == ("A", "R", "P", "M") and reg["extra_stages"] == ["TF"] and reg["stage_arms"] == {"TF": ("B", "C")} and reg["tf_cells"] == ("f200p100",)
      and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "P", "M", "TF"]} and reg["seat_strings"] == [("BASE", "forbid", "qidr="), ("CAND", "need", "qidr=")]
      and reg["order_seed"] == 7316 and reg["null"] == "exact" and reg["base_commit"].startswith("c35ba0db"), reg)
check("not a batch-2 registration: no b2 shape, no T-send groups, the single-change rules (flat start threshold, plain rehearsal)",
      not reg["b2"] and not po.tsend(reg) and po.min_stage_s(reg, "TF") == po.MIN_STAGE_S and reg["rehearsal_s"] == po.REHEARSAL_S)
check("stages in run order (plan dirs g a r p m tf)", [po.stage_dir(s) for s in po.all_stage_names(reg)] == list("garpm") + ["tf"] and po.stages_of(reg) == ["A", "R", "P", "M", "TF"])
bu = po.budget(reg)
check("budget: session worst 16 030 s, LD_HARD launch + 17 100 s (4.75 h), within the 5 h cap", [(w, h) for _, w, h in bu["sessions"]] == [(16030, 17100)] and not bu["over_cap"], bu)
check("the rows: TF 24 (12 groups x 2 arms x 1 cell), A 48, R 24, P 24, M 24", [po.rows_per_stage(reg, s) for s in ("TF", "A", "R", "P", "M")] == [24, 48, 24, 24, 24])
check("TF's table: f200p100 only, arms B and C once per group, 12 groups, seeds 42 and 7, order from the seed", len(po.table("TF", reg)) == 24 and {r[0] for r in po.table("TF", reg)} == {"f200p100"}
      and {r[2] for r in po.table("TF", reg)} == {"B", "C"} and {r[3] for r in po.table("TF", reg)} == {"42", "7"} and po.table_groups("TF", reg)[-1][5] == 11
      and [r[2] for r in po.table_groups("TF", reg)] != [r[2] for r in po.table_groups("TF", dict(reg, order_seed=None))])
check("a `Stage groups: TF 6` line overrides; the stub's fast mode still shrinks", po.stage_groups(dict(reg, stage_groups={"TF": 6}), "TF") == 6 and po.stage_groups(dict(reg, stage_groups={}), "A") == po.N_GROUPS)

# ---- the frame cell ------------------------------------------------------------------------------------------------------------------------------
spec = po.armspec(reg, "TF", "f200p100", "C")
check("f200p100: c2-100 topology, Realtime, RWM_PERF_BURST=200/100+70000, (70000 + 200 x 182) symbols of 494 B, timeout 150 s (a row is about 25 s)",
      spec == ((70000 + 200 * 182) * 494, po.plan69.TIMEOUT_RT, "realtime", ["RWM_PERF_BURST=200/100+70000"]) and po.armspec(reg, "TF", "f200p100", "B") == spec and po.topo_cell("f200p100") == po.C2
      and po.ROW_S["TF"] == 40 and spec[0] / 12.5e6 + 182 * 0.1 < po.ROW_S["TF"], spec)
check("the older cells are unchanged (33 ms period) and a registration that lists neither f200 nor f400 does not run them", po.tf_spec("f200")[3] == ["RWM_PERF_BURST=200/33+70000"] and po.tf_spec("f400")[3] == ["RWM_PERF_BURST=400/33+70000"]
      and po.armspec(reg, "TF", "f200", "B") is None and po.armspec(reg, "TF", "f400", "B") is None and po.TF_CELLS == ("f200", "f400") and not po.valid_slot(reg, "obTF", "f200", "B") and po.valid_slot(reg, "obTF", "f200p100", "C"))
check("batch-2 style registrations (no tf_cells) keep f200 and f400 and their 6 groups", po.stage_cells({"b0_at": [("A", "c2-100")], "stage_arms": {"TF": ("B", "B0")}}, "TF") == ("f200", "f400")
      and po.stage_groups({"stage_arms": {"TF": ("B", "B0")}}, "TF") == 6)
check("armspec verb prints the cell's row spec", po.armspec_of(reg, "obTF", "f200p100", "C")[3] == ["RWM_PERF_BURST=200/100+70000"] and po.armspec_of(reg, "obTF", "f200p100", "Z") is None)
wp = dict(wr_cli=True, wr_srv=True, law=3, burst_echo=True)
check("TF rows need the burst echo and nothing of T-send's (no tsend / RWM_RATE_TSEND witness); CAND needs qidr, BASE is not void for lacking it",
      po.witness_problems("TF", "f200p100", "C", wp, reg, "new") == [] and [p[0] for p in po.witness_problems("TF", "f200p100", "C", dict(wp, burst_echo=False), reg, "new")] == ["VOID-WITNESS"]
      and [p[0] for p in po.witness_problems("TF", "f200p100", "C", dict(wp, law=None), reg, "new")] == ["VOID-INERT"]
      and not [p for p in po.witness_problems("TF", "f200p100", "B", dict(wp, law=None, cod=5, rr_med=1, fill_coded=5), reg, "new") if p[0] == "VOID-INERT"])
try:
    po.parse_registration(open(REG, encoding="utf-8").read().replace("TF (frame f200p100,", "TF (frame f200p77,"))
    bad_cell = False
except ValueError:
    bad_cell = True
check("an unknown frame cell (f200p77) is a parse error, not a silent default", bad_cell)

# ---- the gauge: qidr= on [QCC], the sender's blocks, summed over paths on the last tick ------------------------------------------------------------
QCC_C = ["[QCC] t=1.0s p0:qm=S qrt_us=10000 qsr_us=10000 qbw=9000000 qmin_us=9000 qidr=3 p1:qm=S qrt_us=10000 qsr_us=10000 qbw=8000000 qmin_us=9000 qidr=1",
         "[QCC] t=2.0s p0:qm=B qrt_us=10000 qsr_us=10000 qbw=14000000 qmin_us=9000 qidr=100 p1:qm=B qrt_us=10000 qsr_us=10000 qbw=12000000 qmin_us=9000 qidr=80"]
QCC_B = ["[QCC] t=1.0s p0:qm=S qrt_us=10000 qsr_us=10000 qbw=9000000 qmin_us=9000", "[QCC] t=2.0s p0:qm=B qrt_us=10000 qsr_us=10000 qbw=15500000 qmin_us=9000"]
check("qidr= is a member token; the reader sums the path blocks of the last [QCC] tick; B (no token) reads None", b2.is_member_token("qidr=") and b2.read_member_token("qidr=", QCC_C, []) == 180 and b2.read_member_token("qidr=", QCC_B, []) is None)
check("qbw_max: the maximum over every tick and path block; None without a [QCC] qbw", b2.qbw_max(QCC_C) == 14000000 and b2.qbw_max(QCC_B) == 15500000 and b2.qbw_max(["[DIAG] t=1.0s x=1"]) is None and b2.qbw_max([]) is None)
check("qbw_max rides every stage's row via row_fields, beside (not instead of) TF's own fields", b2.row_fields("P", "C", QCC_C, [])["qbw_max"] == 14000000 and set(b2.row_fields("TF", "C", QCC_C, [])) == {"qbw_max", "tf"}
      and b2.row_fields("R", "B", [], []) == {"qbw_max": None})


def rows(arm, vals, stage="TF", cell="f200p100"):
    return [{"arm": arm, "cell": cell, "stage": stage, "seed": "42", "rep": i + 1, "status": "LIVE", "law": {"qidr": v}} for i, v in enumerate(vals)]


lw = {"token": "qidr=", "ran": "present", "direction": "up", "base_reading": "0"}
check("ACTS: C rows read many restarts, B rows (no token) read 0", og.law_reads(rows("B", [None] * 12), rows("C", [180, 170, 175, 181, 160, 190, 179, 180, 182, 171, 169, 188]), lw, 2)["reads"] == "ACTS")
check("BLIND: the token never printed on C", og.law_reads(rows("B", [None] * 12), rows("C", [None] * 12), lw, 2)["reads"] == "BLIND")
check("INERT: it prints 0 everywhere", og.law_reads(rows("B", [None] * 12), rows("C", [0] * 12), lw, 2)["reads"] == "INERT")

# the row path of s_offbulk: a single-law registration whose token is a member token goes through read_member_token
import s_offbulk  # noqa: E402
src = open(os.path.join(HERE, "s_offbulk.py"), encoding="utf-8").read()
check("s_offbulk's single-law branch reads a member token through offbulk_b2 (qidr=), else the generic [DIAG] reader", "b2.is_member_token(law[\"token\"])" in src and "b2.read_member_token(law[\"token\"], cli, srv, law.get(\"field\"))" in src)

# ---- the scorer: the law-only ACTS cell (TF is no family stage) ---------------------------------------------------------------------------------
import copy  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import truth_check as tc  # noqa: E402
rrows, trows = [], []
for i_, r_ in enumerate(rw.load_rows(os.path.join(FX, "hoff_rt.rows"))):
    if r_["arm"] not in ("B", "Z"):
        continue
    r_ = copy.deepcopy(r_)
    r_.update(arm="C" if r_["arm"] == "Z" else "B", stage="R", cell="c2-100")
    r_["law"] = {"qidr": None if r_["arm"] == "B" else 20 + (i_ % 5)}
    rrows.append(r_)
    t_ = copy.deepcopy(r_)
    t_.update(stage="TF", cell="f200p100")
    t_["law"] = {"qidr": None if t_["arm"] == "B" else 170 + (i_ % 5)}
    trows.append(t_)
owed = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
res = fam.score_guard(reg, {"R": rrows, "TF": trows}, owed=owed, n_perm=300)
lo = res.law_only.get(("TF", "f200p100"))
check("score_guard: TF/f200p100 is a law-only ACTS cell (no family pool, not in k), R/c2-100 ACTS, both are the witness", lo is not None and lo["law_reads"] == "ACTS" and lo["live_c"] == 12 and lo["live_b"] == 12
      and ("TF", "f200p100") not in res.stage_cells and sorted(res.acts) == [("R", "c2-100"), ("TF", "f200p100")] and res.k == 1 and not [c for c in res.clauses if c["stage"] == "TF"], (lo, res.acts, res.k))
res2 = fam.score_guard(reg, {"R": [dict(r, law={"qidr": None}) if r["arm"] == "C" else r for r in rrows], "TF": trows}, owed=owed, n_perm=300)
check("TF alone still acts when R is blind (the ACTS cells are alternatives, as a single change's list)", res2.acts == [("TF", "f200p100")] and res2.verdict != "GUARD-BLIND", (res2.acts, res2.verdict))
res3 = fam.score_guard(reg, {"R": rrows}, owed=owed, n_perm=300)
check("no TF rows: no law-only cell, the verdict is R's alone", res3.law_only == {} and res3.acts == [("R", "c2-100")])

# ---- the merge rule (c2_merge.py) ----------------------------------------------------------------------------------------------------------------


def mk(path, rws):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rws:
            fh.write("P69ROW " + json.dumps(r) + "\n")


def row(arm, cell, i, mbps, cpu, stage, status="LIVE", dnf=False, qbw=None):
    return {"arm": arm, "cell": cell, "stage": stage, "seed": str(40 + i), "rep": i, "status": status, "dnf": dnf, "rc": 0, "mbps": mbps, "cpu_cli": cpu, "cpu_srv": 1.0, "bytes": 1_000_000_000,
            "inorder_mean": 10.0, "coded_share": 0.1, "w69": {}, "qbw_max": qbw}


def run(pb=14.8e6, pc=14.9e6, with_p=True, with_tf=True, tfcpu=1.5, label="PASS", noq=False):
    d = tempfile.mkdtemp()
    led = {}
    for s in ("A", "R", "P") + (("TF",) if with_tf else ()):
        if s == "P" and not with_p:
            continue
        cell = "f200p100" if s == "TF" else "c2-100"
        rs = []
        for i in range(1, 13):
            rs.append(row("B", cell, i, 100.0, 40.0, s, qbw=None if noq else pb + (i % 3) * 1e4))
            rs.append(row("C", cell, i, 100.0, 40.0 * (tfcpu if s == "TF" else 1.0), s, qbw=None if noq else pc + (i % 3) * 1e4))
        led[s] = os.path.join(d, s + ".log")
        mk(led[s], rs)
    g = os.path.join(d, "g.txt")
    open(g, "w").write(f"GUARD-VERDICT {label} default_off=no cand=x base=y\n")
    return cm.lines(g, led)


def tag(ls, t):
    return [x for x in ls if x.startswith("PROMOTION " + t + " ")]


ok = run()
check("clean rows: L1-L5 HOLD, PROMOTION-INFO TF reported, MERGE", all(" HOLDS " in x for x in ok if x.startswith("PROMOTION ")) and len(tag(ok, "L5")) == 1 and any(x.startswith("PROMOTION-INFO TF/f200p100") for x in ok)
      and ok[-1].startswith("MERGE-RULE c2=MERGE"), ok)
check("L1 does not read TF: TF's CPU at 1.5 x B's is reported (PROMOTION-INFO) and refutes nothing", " HOLDS " in tag(ok, "L1")[0] and "TF/" not in tag(ok, "L1")[0] and "1.5000" in [x for x in ok if x.startswith("PROMOTION-INFO TF")][0])
l5 = tag(ok, "L5")[0]
check("L5 prints B's median, C's median, the ratio and the exact one-sided p (C larger)", "C 14910000" in l5 and "B 14810000" in l5 and "C/B 1.0068" in l5 and "p (C larger) " in l5, l5)
big = run(pb=14.8e6, pc=16.0e6)
check("L5 REFUTED when C's median row maximum exceeds 1.24 x 12.5 MB/s (15.5 MB/s): NO-MERGE", " REFUTED " in tag(big, "L5")[0] and big[-1].startswith("MERGE-RULE c2=NO-MERGE"), big)
edge = run(pb=15.5e6, pc=15.49e6)
check("L5 HOLDS at the bound's inside even when B is as high (main's own baseline 14.4-15.5): MERGE", " HOLDS " in tag(edge, "L5")[0] and edge[-1].startswith("MERGE-RULE c2=MERGE"), edge)
un = run(noq=True)
check("L5 UNREAD (not refuted) when no C row carries qbw_max: MERGE", tag(un, "L5")[0].startswith("PROMOTION L5 UNREAD") and un[-1].startswith("MERGE-RULE c2=MERGE"), un)
check("without P: no L5 line (the older registrations' output); without TF: no INFO line", not tag(run(with_p=False), "L5") and not [x for x in run(with_tf=False) if x.startswith("PROMOTION-INFO")])
check("a guard verdict FAIL still refutes", run(label="FAIL")[-1].startswith("MERGE-RULE c2=NO-MERGE"))
check("the docstring says it serves C2, resend-same-rules and idle-restart", all(x in cm.__doc__ for x in ("C2 guard", "resend-same-rules", "idle-restart")))

# ---- the launch lists name this file, not the removed resend test ---------------------------------------------------------------------------------
sh = open(os.path.join(HERE, "loopdiag_run_all.sh"), encoding="utf-8").read()
check("loopdiag_run_all.sh lists test_offbulk_idle.py (crlf guard and P69 tests) and no missing test_offbulk_resend.py", sh.count("test_offbulk_idle.py") == 2 and "test_offbulk_resend" not in sh and "c2_merge.py" in sh)

print("FAILS", fails)
sys.exit(1 if fails else 0)
