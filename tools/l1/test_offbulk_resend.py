#!/usr/bin/env python3
"""The resend-same-rules guard (docs/derivations/reg-resend-same-rules.md): the registration parse (the `;`-terminated Law gauge clauses, stage Q in the core, the session order), stage Q's table and spec (stage R's on c8-100),
the rsf= gauge read as the law gauge, the ACTS / BLIND reading with BASE's reading 0 by construction (BASE rows are not void for a gauge they cannot print), and the host merge rule (c2_merge.py) over A R P M Q."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c2_merge as cm  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


REG = os.path.join(HERE, "..", "..", "docs", "derivations", "reg-resend-same-rules.md")
reg = po.parse_registration(open(REG, encoding="utf-8").read())
law = reg["law"]
check("the registration parses: law gauge rsf=, ran present, up, BASE reading 0, ACTS cells A c8 and Q c8 (the `;`-terminated clauses)",
      law == {"token": "rsf=", "ran": "present", "direction": "up", "base_reading": "0", "cells": [("A", "c8-100"), ("Q", "c8-100")]}, law)
check("the registration: core A R P M Q, no extension, one session in the order G A R Q P M, seat strings, order seed, exact null",
      reg["core_q"] and po.core_of(reg) == ("A", "R", "P", "M", "Q") and reg["extensions"] == [] and reg["sessions"] == {"offbulk-1": ["G", "A", "R", "Q", "P", "M"]}
      and reg["seat_strings"] == [("BASE", "forbid", "rsf="), ("CAND", "need", "rsf=")] and reg["order_seed"] == 7315 and reg["null"] == "exact" and reg["base_commit"].startswith("c35ba0db"), reg)
check("session stages in run order, stage dirs in lower case", po.session_stages(reg) == {"offbulk-1": ["G", "A", "R", "Q", "P", "M"]} and [po.stage_dir(s) for s in po.all_stage_names(reg)] == list("garqpm"))
bu = po.budget(reg)
check("budget: session worst 15 790 s, LD_HARD launch + 17 100 s, within the 5 h cap", [(w, h) for _, w, h in bu["sessions"]] == [(15790, 17100)] and not bu["over_cap"], bu)
check("the rows: Q 24 rows (12 groups x 2 arms x 1 cell), A 48, R 24", [po.rows_per_stage(reg, s) for s in ("Q", "A", "R")] == [24, 48, 24])
tq = po.table("Q", reg)
check("Q's table: c8-100 only, arms B and C once per group, seeds 42 and 7", len(tq) == 24 and {r[0] for r in tq} == {"c8-100"} and {r[2] for r in tq} == {"B", "C"} and {r[3] for r in tq} == {"42", "7"} and all(sorted(x[2] for x in tq[2 * i:2 * i + 2]) == ["B", "C"] for i in range(12)), tq[:4])
grp = po.table_groups("Q", reg)
check("the arm order is randomised from `order: randomised 7315` (not the cyclic rotation) and reproducible",
      [r[2] for r in grp] == [r[2] for r in po.table_groups("Q", reg)] and [r[2] for r in grp] != [r[2] for r in po.table_groups("Q", dict(reg, order_seed=None))] and po.slot_map(reg, "Q", 0) == po.slot_map(reg, "Q", 0))
check("stage Q's spec is stage R's on c8: 100 MB, 150 s, Realtime, rho = 1, no extra env", po.armspec(reg, "Q", "c8-100", "C") == po.armspec(reg, "R", "c2-100", "C") and po.armspec(reg, "Q", "c8-100", "B")[:3] == (po.plan69.BYTES_RT, po.plan69.TIMEOUT_RT, "realtime")
      and po.STAGE_RHO1["Q"] and po.ROW_S["Q"] == po.ROW_S["R"] == 30 and po.armspec(reg, "Q", "c2-100", "B") is None, po.armspec(reg, "Q", "c8-100", "C"))
check("plan token obQ maps to stage Q and back; the seat and the strings", po.STAGE_OF_PLAN["obQ"] == "Q" and po.plan_of_stage("Q") == "obQ" and po.valid_slot(reg, "obQ", "c8-100", "C") and not po.valid_slot(reg, "obR", "c8-100", "C")
      and po.seat_of("C") == "CAND" and po.strings(reg, "CAND") == [("need", "RWM_STORE"), ("need", "rsf=")] and po.strings(reg, "BASE") == [("need", "RWM_STORE"), ("forbid", "rsf=")])
check("Q is a family pool, scored like R", "Q" in fam.FAMILY_STAGES and po.smoke_clauses("Q") == po.smoke_clauses("R"))
check("a registration that does not list Q keeps today's core: no stage Q anywhere", not po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "inflight_main_reg.md"), encoding="utf-8").read())["core_q"]
      and "Q" not in po.stages_of(po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "cleanup_a_reg.md"), encoding="utf-8").read())))
check("an older registration's trailing `ACTS cells` / `BASE reading` still parse (the inflight block)", po.parse_registration(open(os.path.join(HERE, "fixtures", "offbulk", "inflight_main_reg.md"), encoding="utf-8").read())["law"]["cells"] == [("A", "c2-100"), ("M", "c2-100")])

# ---- the witnesses: BASE prints no rsf= (reads 0 by construction), CAND must run it on every row ------------------------------------------------
w_none, w_zero, w_pos = {"cod": 5, "rr_med": 1, "fill_coded": 5, "wr_cli": True, "wr_srv": True, "law": None}, {"cod": 5, "rr_med": 1, "fill_coded": 5, "wr_cli": True, "wr_srv": True, "law": 0.0}, {"wr_cli": True, "wr_srv": True, "law": 3.0}
check("a BASE row without rsf= is not VOID-INERT; a CAND row reading none is (rsf = 0 is a valid reading)", not [p for p in po.witness_problems("Q", "c8-100", "B", w_none, reg, "new") if p[0] == "VOID-INERT"]
      and not [p for p in po.witness_problems("Q", "c8-100", "C", w_zero, reg, "new") if p[0] == "VOID-INERT"] and [p[0] for p in po.witness_problems("Q", "c8-100", "C", dict(w_pos, law=None), reg, "new") if p[0] == "VOID-INERT"] == ["VOID-INERT"]
      and po.witness_problems("Q", "c8-100", "C", w_pos, reg, "new") == [])
QC = {"status": "LIVE", "stage": "Q", "cell": "c8-100"}
check("the family's row status agrees (BASE live without the gauge, CAND live at 0, void-inert only when the token never printed)", fam._status(dict(QC, arm="B", law={}), law) == "LIVE" and fam._status(dict(QC, arm="C", law={"rsf": 0.0}), law) == "LIVE" and fam._status(dict(QC, arm="C", law={"rsf": None}), law) == "VOID-INERT"
      and fam._status(dict(QC, arm="C", law={"rsf": 2.0}), law) == "LIVE")
check("an older law without a BASE reading still voids a BASE row that does not run it", fam._status({"arm": "B", "status": "LIVE", "law": {"infl": None}}, {"token": "infl=", "ran": "> 0", "direction": "up", "base_reading": None}) == "VOID-INERT")
DIAG = ["[DIAG] t=1.0 cum=10 rsf=0", "[DIAG] t=6.0 cum=90 ifd=1/2 rsf=2", "[DIAG] t=9.0 cum=120 rsf=5"]
check("rsf= reads as the last [DIAG] tick's value (the generic token reader, as infl=); a log without it reads None", og.read_token(DIAG, "rsf=") == 5 and og.read_token(["[DIAG] t=1.0 cum=10 ifd=3/4"], "rsf=") is None)


def rows(arm, vals, stage="Q", cell="c8-100"):
    return [{"arm": arm, "cell": cell, "stage": stage, "seed": "42", "rep": i + 1, "status": "LIVE", "law": {"rsf": v}} for i, v in enumerate(vals)]


lw = {"token": "rsf=", "ran": "present", "direction": "up", "base_reading": "0"}
acts = og.law_reads(rows("B", [None] * 12), rows("C", [3, 4, 2, 5, 3, 4, 2, 3, 4, 5, 2, 3]), lw, 2)
check("ACTS: BASE prints no rsf (reads 0 by construction), every C row > 0", acts["reads"] == "ACTS", acts)
blind = og.law_reads(rows("B", [None] * 12), rows("C", [None] * 12), lw, 2)
check("BLIND: the token never printed on a C row", blind["reads"] == "BLIND", blind)
inert = og.law_reads(rows("B", [None] * 12), rows("C", [0] * 12), lw, 2)
check("INERT, not BLIND: every C row prints rsf = 0 (no resend was lost on a two-path leg): the gauge ran and did not act", inert["reads"] == "INERT", inert)
check("the stage-cell key (Q, c8-100) is an ACTS cell and (A, c2-100) is not", ("Q", "c8-100") in [tuple(x) for x in law["cells"]] and ("A", "c2-100") not in [tuple(x) for x in law["cells"]])
cls = tc.classify(rows("B", [None] * 3), rows("C", [1] * 3), "Q/c8-100", tc.load_owed(os.path.join(HERE, "truth_owed.txt")))
check("the truth class Q/c8-100 has no owed row and classifies without a crash (no owed node: never HELD-<node>)", isinstance(cls["verdict"], str) and not cls["verdict"].startswith("HELD-") or cls["node"] is None, cls["verdict"])

# ---- the family at stage Q: stored Realtime rows relabelled as Q / c8-100 (B prints no rsf=, C does) -------------------------------------------------
import copy  # noqa: E402
import offbulk_rows as rw  # noqa: E402
qrows = []
for i_, r_ in enumerate(rw.load_rows(os.path.join(HERE, "fixtures", "offbulk", "hoff_rt.rows"))):
    if r_["arm"] not in ("B", "Z"):
        continue
    r_ = copy.deepcopy(r_)
    r_.update(arm="C" if r_["arm"] == "Z" else "B", stage="Q", cell="c8-100")
    r_["law"] = {"rsf": None if r_["arm"] == "B" else 2.0 + (i_ % 5)}
    qrows.append(r_)
res_q = fam.score_guard(reg, {"Q": qrows}, owed=tc.load_owed(os.path.join(HERE, "truth_owed.txt")), n_perm=500)
cq = res_q.stage_cells.get(("Q", "c8-100"))
check("score_guard at stage Q: the (Q, c8-100) cell is scored, its law reads ACTS with BASE's rows silent, and it is the guard's ACTS witness",
      cq is not None and cq["role"] == "scored" and cq["law_reads"] == "ACTS" and cq["live_b"] == 12 and cq["live_c"] == 12 and res_q.acts == [("Q", "c8-100")], (cq and cq["law_reads"], res_q.acts))

# ---- the merge rule (c2_merge.py) ----------------------------------------------------------------------------------------------------------------


def mk(path, rws):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rws:
            fh.write("P69ROW " + json.dumps(r) + "\n")


def row(arm, cell, i, mbps, cpu, stage, status="LIVE", dnf=False):
    return {"arm": arm, "cell": cell, "stage": stage, "seed": str(40 + i), "rep": i, "status": status, "dnf": dnf, "rc": 0, "mbps": mbps, "cpu_cli": cpu, "cpu_srv": 1.0, "bytes": 1_000_000_000,
            "inorder_mean": 10.0, "coded_share": 0.1, "w69": {}}


def run(cmult=1.0, gmult=1.0, qmult=None, bad_row=None, label="PASS", low=False, with_q=True, qcpu=1.0):
    d = tempfile.mkdtemp()
    led = {}
    for s in ("A", "R", "Q") if with_q else ("A", "R"):
        cell = "c8-100" if s == "Q" else "c2-100"
        gm = (qmult if (s == "Q" and qmult is not None) else gmult)
        rs = []
        for i in range(1, 7):
            rs.append(row("B", cell, i, 100.0, 40.0, s))
            rs.append(row("C", cell, i, 100.0 * gm, 40.0 * (cmult if s != "Q" else qcpu), s))
        if low and s == "A":
            rs[-1] = row("C", cell, 6, 30.0, 40.0, s)
        if bad_row and s == bad_row.get("stage", "R"):
            rs[-1] = row("C", cell, 6, 100.0 * gm, 40.0, s, **{k: v for k, v in bad_row.items() if k != "stage"})
        led[s] = os.path.join(d, s + ".log")
        mk(led[s], rs)
    g = os.path.join(d, "g.txt")
    open(g, "w").write(f"GUARD-VERDICT {label} default_off=no cand=x base=y\n")
    return cm.lines(g, led)


def tag(ls, t):
    return [x for x in ls if x.startswith("PROMOTION " + t + " ")]


def last(ls):
    return ls[-1]


ok = run()
check("clean rows (A, R, Q): L1-L4 HOLD (two L2 lines: R c2-100 and Q c8-100) and MERGE", all(" HOLDS " in x for x in ok[:-1]) and len(tag(ok, "L2")) == 2 and "R c2-100" in tag(ok, "L2")[0] and "Q c8-100" in tag(ok, "L2")[1]
      and last(ok).startswith("MERGE-RULE c2=MERGE"), ok)
noq = run(with_q=False)
check("without Q the output is the C2 guard's: one L2 line at R c2-100, four PROMOTION lines", len(tag(noq, "L2")) == 1 and len([x for x in noq if x.startswith("PROMOTION")]) == 4 and last(noq).startswith("MERGE-RULE c2=MERGE"), noq)
check("L1 REFUTED when client CPU per GB is 1.20 x B's: NO-MERGE", " REFUTED " in tag(run(cmult=1.20), "L1")[0] and last(run(cmult=1.20)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L1 is read at Q c8 too: Q's CPU 1.20 x B's alone REFUTES L1", " REFUTED " in tag(run(qcpu=1.20), "L1")[0] and "Q/c8-100" in tag(run(qcpu=1.20), "L1")[0] and last(run(qcpu=1.20)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L2 REFUTED at R when R's Realtime goodput is 0.90 x B's (Q fine)", " REFUTED " in tag(run(gmult=0.90, qmult=1.0), "L2")[0] and " HOLDS " in tag(run(gmult=0.90, qmult=1.0), "L2")[1] and last(run(gmult=0.90, qmult=1.0)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L2 REFUTED at Q alone when Q's goodput is 0.90 x B's (R fine): NO-MERGE", " HOLDS " in tag(run(qmult=0.90), "L2")[0] and " REFUTED " in tag(run(qmult=0.90), "L2")[1] and last(run(qmult=0.90)).startswith("MERGE-RULE c2=NO-MERGE"))
check("L3 REFUTED when a C row at Q is a DNF: NO-MERGE", " REFUTED " in tag(run(bad_row={"stage": "Q", "dnf": True}), "L3")[0] and last(run(bad_row={"stage": "Q", "dnf": True})).startswith("MERGE-RULE c2=NO-MERGE"))
check("L3 REFUTED when a C row at R is a DNF: NO-MERGE", " REFUTED " in tag(run(bad_row={"dnf": True}), "L3")[0] and last(run(bad_row={"dnf": True})).startswith("MERGE-RULE c2=NO-MERGE"))
check("L4 REFUTED when one C row sits below 0.5 x B's median (30 against 100): NO-MERGE", " REFUTED " in tag(run(low=True), "L4")[0] and last(run(low=True)).startswith("MERGE-RULE c2=NO-MERGE"), run(low=True))
for lab in ("FAIL", "ABS-FAIL", "HOLD-CONFIRM"):
    check(f"guard verdict {lab} is a refutation: NO-MERGE", last(run(label=lab)).startswith("MERGE-RULE c2=NO-MERGE"))
for lab in ("GUARD-BLIND", "HOLD-UNPREDICTED", "NEEDS-MORE"):
    check(f"guard verdict {lab} does not block: MERGE", last(run(label=lab)).startswith("MERGE-RULE c2=MERGE"))

print("FAILS", fails)
sys.exit(1 if fails else 0)
