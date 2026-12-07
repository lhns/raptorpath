#!/usr/bin/env python3
"""Plan 69's tables, seats, budgets, row witnesses (each void with a positive and a negative case), the null-clause smoke check, the stop reading, the report and the scrub of RWM_HOFF_GATE (static: the stub run
in test_stubrun.py executes it). The registration is reg-handoff-gate.md section 17."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
os.environ.setdefault("LD_MACHINE", "legacy")      # no default in the scorer (ABORT-MACHINE): these tests are the legacy machine unless a check sets another
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan68  # noqa: E402
import plan69  # noqa: E402
import s69_report  # noqa: E402
import s69_score as s  # noqa: E402
import stubrun_gen as gen  # noqa: E402
import bbr48_score as b48  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:600]) if not ok else ""))
    if not ok:
        fails += 1


def rd(f):
    return open(os.path.join(HERE, f), encoding="utf-8", newline="").read()


# ── tables ──
check("stage row counts: G1 / G2 96, K 36, A 36 (B, G, Z), RT 36 (B, G, Z), L 12, P 12; the smoke is 8 rows (G1) and 2 (G2)",
      [plan69.count_rows(p) for p in plan69.PLANS_B] == [36, 36, 36, 12, 12] and len(plan69.g_table("g1")) == 96 and len(plan69.g_table("g1", True)) == 8 and len(plan69.g_table("g2", True)) == 2,
      [plan69.count_rows(p) for p in plan69.PLANS_B])
check("every 69b table holds each (cell, arm) the same number of times (6 per arm per cell; RT 12; L and P 6) and every slot once",
      all(len({(c, a, sd, rp) for c, _, a, sd, rp in plan69.plan(p)}) == plan69.count_rows(p) for p in plan69.PLANS_B)
      and {(p, c, a): n for p in ("69bk", "69ba") for c in (plan69.C2, plan69.C8) for a in plan69.STAGE_ARMS[plan69.PLAN_STAGE[p]] for n in [sum(1 for r in plan69.plan(p) if r[0] == c and r[2] == a)]} == {(p, c, a): 6 for p in ("69bk", "69ba") for c in (plan69.C2, plan69.C8) for a in plan69.STAGE_ARMS[plan69.PLAN_STAGE[p]]}
      and all(sum(1 for r in plan69.plan("69brt") if r[2] == a) == 12 for a in ("B", "G", "Z")))
check("the seats: B runs BASE (BASE-P in L and P), G / R4 / Z run CAND; plan 41d's arms BASE / CAND are the BASE and CAND seats",
      [plan69.seat_of(p, "B") for p in plan69.PLANS_B] == ["BASE", "BASE", "BASE", "BASEP", "BASEP"] and all(plan69.seat_of(p, a) == "CAND" for p in plan69.PLANS_B for a in ("G", "R4", "Z") if a in plan69.STAGE_ARMS[plan69.PLAN_STAGE[p]])
      and plan69.seat_of("69ba", "R4") is None and plan69.seat_of("41d", "BASE") == "BASE" and plan69.seat_of("41d", "CAND") == "CAND")
check("the arm env: B none, G bbr_rs + the gate, R4 bbr_rs, Z none (stage cell env first)",
      plan69.armspec("69bk", plan69.C2, "B")[3] == [] and plan69.armspec("69bk", plan69.C2, "G")[3] == ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"] and plan69.armspec("69bk", plan69.C8, "R4")[3] == ["RWM_QUIC_CC=bbr_rs"]
      and plan69.armspec("69ba", plan69.C2, "Z")[3] == [] and plan69.armspec("69bk", plan69.C2, "Z") is None and plan69.armspec("69bl", plan69.C8, "B") is None)
bytes_ = {p: plan69.armspec(p, plan69.C2, "B")[:3] for p in plan69.PLANS_B}
check("cells: K Bulk 600 MB / 200 s, A Auto 600 MB, RT Realtime 100 MB / 150 s (plan 64's stage R), L and P are plan 68's LR and PC (bytes, timeout, hint, rate and rho = 1 env read from plan68)",
      bytes_["69bk"] == (600000000, 200, "bulk") and bytes_["69ba"] == (600000000, 200, "auto") and bytes_["69brt"] == (100000000, 150, "realtime")
      and plan69.armspec("69bl", plan69.C2, "G")[:3] == (plan68.arm_bytes(plan69.C2, "BLR"), plan68.arm_timeout(plan69.C2, "BLR"), "realtime") and "RWM_C_RELIABLE=1" in plan69.armspec("69bl", plan69.C2, "B")[3]
      and "RWM_PERF_RATE_MBIT=" + plan68.rate_token("BLR") in plan69.armspec("69bl", plan69.C2, "B")[3] and plan69.armspec("69bp", plan69.C2, "B")[:3] == (plan68.arm_bytes(plan69.C2, "BPC"), plan68.arm_timeout(plan69.C2, "BPC"), "auto")
      and "RWM_PERF_RATE_MBIT=70" in plan69.armspec("69bp", plan69.C2, "G")[3], bytes_)
import plan64  # noqa: E402
check("RT's size and timeout are plan 64's stage R", bytes_["69brt"][:2] == (plan64.BYTES_R, plan64.TIMEOUT_R))
check("the battery's two CAND-arm env lines for stage G1 equal plan69.G_CAND_ENV (G1: bbr_rs + the gate; G2: none)",
      "[ \"$W69\" = \"g1\" ] && arm_env=(RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1)" in rd("loopdiag_battery.sh") and plan69.G_CAND_ENV == {"g1": ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"], "g2": [], "g3": ["RWM_QUIC_CC=bbr_rs"]})
check("the stage order: 69a = G1 then G2, 69b = K, A, RT, L, P; the seats of 69b stages L and P are BASE-P and CAND", plan69.stages("69a") == ["g1", "g2"] and plan69.stages("69b") == ["k", "a", "rt", "l", "p"] and plan69.stage_seats("l") == ("BASEP", "CAND"))
check("the echo constants equal bbr48_score's", (s.STOCK_ECHO, s.BRS_ECHO) == (b48.STOCK_ECHO, b48.BRS_ECHO))

# ── budgets (section 17.2) ──
check("budgets: 69a 10 000 s under LD_HARD = launch + 3 h, 69b 12 600 s under + 4 h, and each covers its own arithmetic (computed 7 700 s / 7 820 s, no build)",
      plan69.BUDGET_S["69a"] == 10000 and plan69.BUDGET_S["69b"] == 12600 and {k: plan69.COMPUTED_S[k] for k in ("69a", "69b")} == {"69a": 7700, "69b": 7820}
      and all(plan69.COMPUTED_S[k] <= plan69.BUDGET_S[k] <= plan69.HARD_OFFSET_S[k] for k in ("69a", "69b")) and {k: plan69.HARD_OFFSET_S[k] for k in ("69a", "69b")} == {"69a": 10800, "69b": 14400} and plan69.MIN_STAGE_S == 1800)
ra = rd("loopdiag_run_all.sh")
check("run_all refuses a launch with less than plan69.py budget left (ABORT-BUDGET, nothing run), the rehearsal with its own figure",
      'python3 ./plan69.py budget "$PLAN$([ "$REHEARSE" = 1 ] && echo -rehearsal)"' in ra and "ABORT-BUDGET plan $PLAN: ${P69_LEFT}s before LD_HARD" in ra)
check("a stage with under its start threshold left (1800 s; plan 69c: G3 7000, D 2100, C 11200) is not started and a cut stage reads TRUNCATED (plan 67's truncation rules, in the envelope)", '"$bto" -lt "$minst"' in rd("loopdiag_p69.sh") and 'plan69.py min-stage "$name"' in rd("loopdiag_p69.sh") and "TRUNCATED stage $name" in rd("loopdiag_p69.sh") and plan69.MIN_STAGE_S == 1800)

# ── the scrub ──
bat = rd("loopdiag_battery.sh")
check("RWM_HOFF_GATE is in the battery's unconditional `env -u` list and in the ledger's env header line", "-u RWM_PLACE_T -u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS" in bat and "RWM_STORE_PATH_POOL RWM_PLACE_T RWM_HOFF_GATE RWM_BBR_PROBERTT_ROUNDS RWM_BBRRS_IDLE_RESTART RWM_BBRRS_PROBERTT_NOFULL RWM_HOFF_QWIN_AFTER RWM_FATE_SPAN RWM_TAPER_CADENCE; plan=$PLAN" in bat)      # main's layout (plan 70a): the gate scrub sits at the end of the unconditional list
check("the scrub precedes the arm env on the command line (a G row's own RWM_HOFF_GATE=1 is set after it)", bat.index("-u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS") < bat.index('"${arm_env[@]}" "${evt_env[@]}"'))


# ── witnesses ──
def W(**kw):
    w = {"cc": "bbr", "gates": [], "hoff_lines": 0, "qcc_block": False, "fs_over": None, "hand_bind": None, "spare_bind": None, "B_max": None, "cod": 5, "cod_src": 0.1, "coded_share": 0.1}
    w.update(kw)
    return w


G_OK = dict(cc="bbr_rs", gates=["on"], hoff_lines=100, qcc_block=True, fs_over=0, hand_bind=0.6)


def labels(kind, cell, w, stage, row=None):
    return sorted({lab for lab, _ in s.witness_problems(kind, cell, w, stage, row)})


check("controller echo: G and R4 need bbr_rs, B and Z quinn's BBR (positive and negative cases)",
      labels("G", "c2-100", W(**G_OK), "k") == [] and labels("R4", "c2-100", W(cc="bbr_rs", qcc_block=True), "k") == [] and labels("B", "c2-100", W(), "k") == [] and labels("Z", "c2-100", W(), "a") == []
      and labels("G", "c2-100", W(**dict(G_OK, cc="bbr")), "k") == ["VOID-WITNESS"] and labels("R4", "c2-100", W(cc="bbr"), "k") == ["VOID-WITNESS"] and labels("B", "c2-100", W(cc="bbr_rs"), "k") == ["VOID-WITNESS"]
      and labels("Z", "c2-100", W(cc=None), "a") == ["VOID-WITNESS"])
check("gate token: every G row gate=on; no B, R4 or Z row gate=on; no [QCC] block on a Z row",
      labels("G", "c2-100", W(**dict(G_OK, gates=["off"])), "k") == ["VOID-WITNESS"] and labels("G", "c2-100", W(**dict(G_OK, gates=[], hoff_lines=0)), "k") == ["VOID-WITNESS"] and labels("G", "c2-100", W(**dict(G_OK, gates=["off", "on"])), "k") == ["VOID-WITNESS"]
      and labels("B", "c2-100", W(gates=["on"]), "k") == ["VOID-WITNESS"] and labels("R4", "c2-100", W(cc="bbr_rs", gates=["on"]), "k") == ["VOID-WITNESS"] and labels("R4", "c2-100", W(cc="bbr_rs", gates=["off"]), "k") == []
      and labels("Z", "c2-100", W(gates=["on"]), "a") == ["VOID-WITNESS"] and labels("Z", "c2-100", W(gates=["off"]), "a") == [] and labels("Z", "c2-100", W(qcc_block=True), "a") == ["VOID-WITNESS"] and labels("Z", "c2-100", W(qcc_block=False), "g2") == [])
check("fs_over unreadable on a G row is a void, readable (even 0) is not; B rows never read it",
      labels("G", "c2-100", W(**dict(G_OK, fs_over=None)), "k") == ["VOID-WITNESS"] and labels("G", "c2-100", W(**G_OK), "k") == [] and labels("B", "c2-100", W(fs_over=None), "k") == [])
check("VOID-INERT: hand_bind <= 0 (or unread) on a G row at c2 / c8 in G1 and A only (section 17.2); not at c1s / c1d, not in K, RT, L, P",
      labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "g1") == ["VOID-INERT"] and labels("G", "c8-100", W(**dict(G_OK, hand_bind=None)), "a") == ["VOID-INERT"] and labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "k") == []
      and labels("G", "c8-100", W(**G_OK), "g1") == [] and labels("G", "c1s-400", W(**dict(G_OK, hand_bind=0.0)), "g1") == [] and labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "rt") == [] and labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "l") == [])
check("VOID-NOREPAIR: cod <= 0 on a B or Z row of stage A; a G row, another stage and cod > 0 are clean",
      labels("B", "c2-100", W(cod=0), "a") == ["VOID-NOREPAIR"] and labels("Z", "c8-100", W(cod=None), "a") == ["VOID-NOREPAIR"] and labels("B", "c2-100", W(cod=3), "a") == [] and labels("Z", "c2-100", W(cod=3), "a") == []
      and labels("G", "c2-100", W(**dict(G_OK, cod=0)), "a") == [] and labels("B", "c2-100", W(cod=0), "k") == [] and labels("B", "c2-100", W(cod=0), "rt") == [])
full = {"mbps": 90.0, "cpu_cli": 1.0, "cpu_srv": 1.0, "cli_lag_E": 10.0, "srv_lag_E": 10.0, "inorder_mean": 40.0}
check("null clause fields (G1 / G2 rows that are not DNF): each of the cell's fields null voids the row; a DNF row is exempt; a full row and the stages K..P are clean",
      all(labels("B", "c2-100", W(), "g1", dict(full, cell="c2-100", **{k: None})) == ["VOID-WITNESS"] for k in full)
      and labels("B", "c1s-400", W(), "g1", dict(full, cell="c1s-400", inorder_mean=None)) == [] and labels("B", "c1s-400", W(), "g2", dict(full, cell="c1s-400", mbps=None)) == ["VOID-WITNESS"]
      and labels("B", "c2-100", W(), "g1", dict(full, cell="c2-100", mbps=None, dnf=True)) == [] and labels("B", "c2-100", W(), "g1", dict(full, cell="c2-100")) == [] and labels("B", "c2-100", W(), "k", dict(full, cell="c2-100", mbps=None)) == [])
check("the clause fields: 5 + 5 + 6 + 6 = 22 over c1s, c1d, c2, c8 (place41b_score.clause_defs v2)", [len(s.clause_keys(c)) for c in plan69.GUARD_CELLS] == [5, 5, 6, 6] and sum(len(s.clause_keys(c)) for c in plan69.GUARD_CELLS) == 22)
check("stop reading: fs_over > 0 on a G row, or a G row without gate=on; clean G and every other arm read none",
      s.stop_of("G", W(**dict(G_OK, fs_over=2))) == ["fs_over=2"] and s.stop_of("G", W(**dict(G_OK, gates=["off"]))) == ["HARNESS-FAULT gate=on missing"] and s.stop_of("G", W(**G_OK)) == [] and s.stop_of("B", W(fs_over=5)) == [] and s.stop_of("Z", W()) == []
      and s.stop_of("G", W(**dict(G_OK, gates=[], hoff_lines=0, fs_over=None))) == [] and s.stop_of("G", W(**dict(G_OK, gates=[], hoff_lines=0, fs_over=3))) == ["fs_over=3"])      # a row with no [HOFF] output (a crash) is not a gate fault

# ── the readings, from the stub generator's own lines ──
diag = ["[DIAG] t=%.2fs x" % (0.25 * k) for k in range(1, 5)]
hl = [gen.hoff68(k, 1, True, True) for k in range(1, 9)]
w = s.reading([gen.BRS] + diag + hl + ["[QCC] t=1.0s p0:qm=B"], [], [], {"mbps": 80.0}, None, "c2-100", "G")
check("reading(): the controller echo, gate=on, hand_bind (the max over paths of the post-warm-up mean), fs_over 0 and the [QCC] block are read from the [HOFF] / echo lines",
      w["cc"] == "bbr_rs" and w["gates"] == ["on"] and w["fs_over"] == 0 and (w["hand_bind"] or 0) > 0.5 and w["qcc_block"] and w["hoff_lines"] == 8, w)
w = s.reading([gen.STOCK] + diag, [], [], {}, None, "c2-100", "B")
check("reading(): a quinn-BBR row without [HOFF] reads cc=bbr, no gate token, no fs_over", w["cc"] == "bbr" and w["gates"] == [] and w["fs_over"] is None and not w["qcc_block"], w)

# ── the smoke's null check and the stop check on a ledger ──
fd = tempfile.mkdtemp(prefix="plan69-")


def ledger(rows, name="smoke.log"):
    p = os.path.join(fd, name)
    with open(p, "w", newline="\n") as fh:
        for r in rows:
            fh.write("P38ROW " + json.dumps(r) + "\n")
    return p


def srow(cell, arm, **kw):
    r = {"cell": cell, "store": "def", "arm": arm, "seed": "42", "rep": 1, "status": "LIVE", "problems": [], "dnf": False, "bytes": 600000000 if cell in ("c2-100", "c8-100") else 5000000000,
         "mbps": 90.0, "cpu_cli": 1.0, "cpu_srv": 1.0, "cli_lag_E": 1.0, "srv_lag_E": 1.0, "inorder_mean": 40.0, "w69": {"kind": "B"}, "void69": [], "stop69": []}
    r.update(kw)
    return r


def smoke_rows(which="g1", **over):
    return [srow(c, a, **over.get((c, a), {})) for c, _, a, _, _ in plan69.g_table(which, True)]


out = []
rc = s.smoke69g(ledger(smoke_rows()), "g1", out.append)
check("smoke69g: a G and a B row on each of c1s, c1d, c2, c8 with every witness read and every clause field non-null is SMOKE-PASS", rc == 0 and out[-1] == "SMOKE-PASS", out)
for cell, key in (("c1s-400", "cpu_cli"), ("c1d-400", "srv_lag_E"), ("c2-100", "inorder_mean"), ("c8-100", "mbps")):
    out = []
    rc = s.smoke69g(ledger([srow(c, a, **({key: None} if (c, a) == (cell, "CAND") else {})) for c, _, a, _, _ in plan69.g_table("g1", True)]), "g1", out.append)
    check(f"smoke69g: a null {key} on the G row at {cell} fails the rehearsal", rc == 1 and any(x.startswith("FAIL all of the cell's clause fields") and key in x for x in out), out[-3:])
out = []
rc = s.smoke69g(ledger([srow(c, a, **({"void69": ["VOID-INERT"]} if (c, a) == ("c2-100", "CAND") else {})) for c, _, a, _, _ in plan69.g_table("g1", True)]), "g1", out.append)
check("smoke69g: a witness void on a smoke row fails the rehearsal", rc == 1, out[-2:])
out = []
rc = s.smoke69g(ledger(smoke_rows("g2"), "smoke2.log"), "g2", out.append)
check("smoke69g (G2): a B row and a Z row on c2 pass", rc == 0, out)
def stops_of(rows):
    return [rs for _, rs in s.stop_rows(rows)]


orig_nogate = srow("c2-100", "CAND", stop69=["HARNESS-FAULT gate=on missing"], status="WITNESS-FAIL", void69=["VOID-WITNESS"])
repl_ok = srow("c2-100", "CAND")
repl_bad = srow("c2-100", "CAND", stop69=["HARNESS-FAULT gate=on missing"], status="WITNESS-FAIL", void69=["VOID-WITNESS"])
leak_orig = srow("c2-100", "CAND", stop69=["fs_over=4"], status="WITNESS-FAIL", void69=["VOID-WITNESS"])
two = srow("c2-100", "CAND", stop69=["fs_over=2", "HARNESS-FAULT gate=on missing"], status="WITNESS-FAIL", void69=["VOID-WITNESS"])
dnf_bad = srow("c2-100", "CAND", stop69=["HARNESS-FAULT gate=on missing"], status="LIVE", dnf=True)
check("stop_rows: fs_over > 0 is a stop on ANY row run (a voided original, a DNF included); a gate-off G row is a stop ONLY if its slot WAS replaced and the replacement (the final row, a DNF included) lacks it too: an UNREPLACED gate-off row is an unreplaced void, not a stop; one entry per ROW",
      stops_of([leak_orig, repl_ok]) == [["fs_over=4"]] and stops_of([orig_nogate, repl_ok]) == [] and stops_of([orig_nogate, repl_bad]) == [["HARNESS-FAULT gate=on missing"]] and stops_of([orig_nogate]) == []
      and stops_of([srow("c2-100", "CAND")]) == [] and stops_of([orig_nogate, dnf_bad]) == [["HARNESS-FAULT gate=on missing"]] and stops_of([two]) == [["fs_over=2"]] and stops_of([srow("c2-100", "CAND", stop69=["fs_over=2"]), repl_bad]) == [["fs_over=2"], ["HARNESS-FAULT gate=on missing"]]
      and stops_of([orig_nogate, srow("c2-100", "CAND", stop69=["fs_over=2", "HARNESS-FAULT gate=on missing"], status="WITNESS-FAIL")]) == [["fs_over=2", "HARNESS-FAULT gate=on missing"]])
lg = ledger([orig_nogate, repl_bad, srow("c8-100", "CAND", stop69=["fs_over=1", "HARNESS-FAULT gate=on missing"], status="LIVE")], "ld.log")
check("stops_line (g): one STOPS69 line with the count BY ROW and the rows (two reasons listed, counted once); a clean ledger reads count=0",
      s.stops_line("g", [lg]).startswith("STOPS69 count=2 rows=c2-100/CAND/s42/r1:HARNESS-FAULT") and "c8-100/CAND/s42/r1:fs_over=1" in s.stops_line("g", [lg]) and s.stops_line("g", [ledger([srow("c2-100", "CAND")], "ld2.log")]) == "STOPS69 count=0 rows=none")

check("no block-1 stop is left in plan 69 (section 17 registers two stops only: fs_over > 0 on a G row, a G row without gate=on)",
      not hasattr(s, "block1_g") and not hasattr(s, "block1") and not hasattr(plan69, "block1_n") and "s69_score.py block1" not in bat and "BLOCK1-OK69" not in bat and "G_BLOCK1_N" not in rd("s69_score.py"))

# ── the 69b rows and the report ----
def prow(arm, cell="c2-100", seed="42", rep=1, status="LIVE", **w):
    base = {"cod_src": 0.1, "coded_share": 0.1, "cpu_cli_gb": 10.0, "cpu_srv_gb": 12.0, "inorder_mean_ms": 300.0 if arm == "B" else 40.0, "hand_bind": 0.6 if arm == "G" else None, "spare_bind": 0.02, "B_max": 1.0}
    base.update(w)
    return {"cell": cell, "store": "def", "arm": arm, "seed": seed, "rep": rep, "status": status, "problems": [], "mbps": 90.0, "w69": base, "stop69": []}


def led69(rows, name):
    p = os.path.join(fd, name)
    with open(p, "w", newline="\n") as fh:
        for r in rows:
            fh.write("P69ROW " + json.dumps(r) + "\n")
        fh.write("LD-BATTERY-DONE\n")
    return p


rows = [prow(a, seed=sd, rep=1) for a in ("B", "G", "R4") for sd in ("42", "7")]
rows += [prow(a, cell="c8-100", seed=sd, rep=1) for a in ("B", "G", "R4") for sd in ("42", "7")]
out = []
s69_report.report("69bk", [led69(rows, "k.log")], out.append)
txt = "\n".join(out)
check("the K report prints, per cell, the median and row range of cpu_cli/GB, cpu_srv/GB, goodput and in-order delay for B, G and R4, the ratios G/R4 and R4/B, and no PASS / FAIL / VERDICT token",
      "READ69 k c2-100 cpu_cli/GB arm=G n=2 med=10.000" in txt and "RATIO69 k c2-100 inorder_delay_ms G/R4 = 1.000" in txt and "RATIO69 k c2-100 inorder_delay_ms R4/B = 0.133" in txt and "REPORT69 REPORTED-ONLY stage=k rows=12" in txt
      and not re.search(r"PASS|FAIL|VERDICT", txt), txt[-800:])
rows = [prow(a) for a in ("B", "G", "Z")] + [prow("Z", seed="7", status="VOID-NOREPAIR")]
out = []
s69_report.report("69ba", [led69(rows, "a.log")], out.append)
txt = "\n".join(out)
check("the A report prints coded share and hand_bind, Z against B (inside / outside B's row range) and lists a voided row with its label and the STOP reading",
      "READ69 a c2-100 coded_share arm=Z" in txt and "READ69 a c2-100 hand_bind arm=G n=1 med=0.600" in txt and "TOL69 a c2-100 goodput_mbit Z/B diff=0.000 tol=0.015 inside" in txt and "TOL69 a c2-100 coded_share Z/B diff=0.000 tol=0.025 inside" in txt and "TOL69 a c2-100 inorder_delay_ms Z/B diff=-0.867 tol=0.250 outside" in txt and "ZINB69" not in txt and "VOID69 c2-100 Z s7 rep1: VOID-NOREPAIR" in txt, txt[-900:])
out = []
s69_report.report("69bl", [led69([prow("B"), prow("G", B_max=2.0, cod_src=0.025)], "l.log")], out.append)
check("the L report prints repairs per source, in-order delay and B max with their TOL69 lines (G/B repairs inside max(25 %, 0.005), in-order +-20 % outside, B max on G <= max(2, B's))",
      any("READ69 l c2-100 repairs_per_source arm=G" in x for x in out) and any("READ69 l c2-100 B_max arm=G n=1 med=2.000" in x for x in out)
      and any(x == "TOL69 l c2-100 B_max G vs B: G=2.0 B=1.0 limit=max(2,B) inside" for x in out) and any(x.startswith("TOL69 l c2-100 inorder_delay_ms G/B") and x.endswith("outside") for x in out)
      and any(x.startswith("TOL69 l c2-100 repairs_per_source G/B") for x in out), out[-8:])
out = []
s69_report.report("69bl", [led69([prow("B", B_max=3.0), prow("G", B_max=3.0)], "l3.log")], out.append)
out2 = []
s69_report.report("69bl", [led69([prow("B", B_max=1.0), prow("G", B_max=3.0)], "l4.log")], out2.append)
check("TOL69 B max: G=3 against B=3 is inside max(2, B) (stored 68r rows read 3 on both arms); G=3 against B=1 is outside",
      "TOL69 l c2-100 B_max G vs B: G=3.0 B=3.0 limit=max(2,B) inside" in out and "TOL69 l c2-100 B_max G vs B: G=3.0 B=1.0 limit=max(2,B) outside" in out2, (out[-3:], out2[-3:]))
out = []
s69_report.report("69bp", [led69([prow("B"), prow("G")], "p.log")], out.append)
check("the P report prints spare_bind and coded share, spare_bind of G <= 0.05 inside",
      any("READ69 p c2-100 spare_bind arm=G" in x for x in out) and any("READ69 p c2-100 coded_share arm=B" in x for x in out) and any(x.startswith("TOL69 p c2-100 spare_bind G/B diff=0.020 tol=<=0.05 inside") for x in out), out[-4:])
out = []
s69_report.report("69ba", [led69([prow("B"), prow("G"), prow("Z", coded_share=0.2, mbps=None)], "a2.log")], out.append)
check("TOL69 reads outside when Z's coded share is outside max(25 %, 0.005) of B's", any(x.startswith("TOL69 a c2-100 coded_share Z/B diff=0.100 tol=0.025 outside") for x in out), out[-12:])
out = []
s69_report.report("69brt", [led69([prow("B"), prow("G"), prow("Z")], "rt.log")], out.append)
check("the RT report prints the in-order delay, repairs per source and goodput of B, G and Z, with the G/B 0.12..0.20 band", any("READ69 rt c2-100 inorder_delay_ms arm=Z" in x for x in out) and any("RATIO69 rt c2-100 inorder_delay_ms Z/B" in x for x in out) and any("READ69 rt c2-100 repairs_per_source arm=Z" in x for x in out) and any(x.startswith("TOL69 rt c2-100 inorder_delay_ms G/B") for x in out))
check("replace(): a precondition void of a B row is replaceable once, a G fs_over STOP or a crashed CAND row is not",
      plan69.replaceable("VOID-WITNESS", "B", "69bk") and plan69.replaceable("VOID-INERT", "G", "69bk") and plan69.replaceable("NO_DATA", "B", "69bk") and not plan69.replaceable("NO_DATA", "G", "69bk") and not plan69.replaceable("VOID-SEAT", "B", "69bk")
      and not plan69.replaceable("LIVE", "B", "69bk"))
check("seams: the registered design shows none; a shrunk constant is named", plan69.seams(96) == [] and plan69.seams(16) == ["G_ROWS69=16(registered 96)"])
check("BASE is pinned to main 3906ac6f (plan69.PIN_PREFIX); the envelope refuses another BASE pin unless the stub marker is set", plan69.PIN_PREFIX["BASE"] == "3906ac6f" and "is not the registered pin" in rd("loopdiag_p69.sh") and 'plan69.py pin-prefix "$_s"' in rd("loopdiag_p69.sh"))
pe = rd("loopdiag_p69.sh")
check("harness faults: the envelope's own records (stops, TRUNCATED) go to USER-OWNED sidecars beside the root-owned ledger (stops69.txt, truncated69.txt, the markers), never into it and never through sudo, with the write's exit status checked; an empty stop line is ABORT-SCORE and never a stop (the `*)` branch); an aborting replacement battery / a replacements41c crash is ABORT-REPLACE (not DONE); the 900 s skip ends TRUNCATED; a fault takes precedence over the TRUNCATED return",
      'sidecar_write() {' in pe and 'sudo -n tee' not in pe and "ledger_append" not in pe and 'sidecar_write "$dir/stops69.txt" "$stopsl"' in pe and 'sidecar_write "$dir/truncated69.txt"' in pe and ">> \"$dir/ld.log\"" not in pe
      and pe.index('stops g "$dir/ld.log"') < pe.index('python3 ./s69_score.py "${scr[@]}" "$dir/ld.log" "$dir/repl.log"') and '*) era "ABORT-SCORE stage $name: the stop reader failed (no STOPS69 line): a harness fault, not a stop"; fault=1 ;;' in pe and "ABORT-REPLACE stage $name: replacements41c exited" in pe
      and "the replacement battery exited $rrc: a harness fault" in pe and "for the replacement run (need 900): the voided slots stay unreplaced, the stage reads TRUNCATED" in pe and "ABORT-BATTERY stage" in pe and pe.index('[ "$fault" = 1 ] && return 1') < pe.index('[ -e "$dir/TRUNCATED" ] && return 7') and "stopk" not in pe
      and "head -3" not in pe and "REPORT69|STOPS69 |" in pe)
check("a cut stage (battery rc 124, or the replacement run's) is recorded by the TRUNCATED marker, and the envelope's rc-7 return, the session's TRUNCATED-ALL and score69g read that marker: no reader of the 69 plans keys on an LD-BATTERY-TRUNCATED line in the ledger (only s67's, used by plan 67 and as score69g's second source)",
      'touch "$dir/TRUNCATED"' in pe and pe.count('touch "$dir/TRUNCATED"') == 3 and pe.count('touch "$dir/TRUNCATED-Z"') == 2 and '[ -e "$dir/TRUNCATED" ] && return 7' in pe and "LD-BATTERY-TRUNCATED" not in rd("s69_report.py") and "LD-BATTERY-TRUNCATED" not in rd("plan69.py"))
check("launches refuse a rehearsal run dir with FAILED-ALL or without every stage's REHEARSAL-PASS; an empty pin prefix fails closed (both prefix checks)",
      '[ ! -e "$LD_RUN69R/FAILED-ALL" ]' in pe and 'REHEARSAL-PASS" ] || fail_all' in pe and pe.count("no registered pin prefix (fail closed)") == 2 and 'if [ -n "$_pp" ] && [ "$P69PREFIX_ON" = 1 ]' not in pe)
bm = []
s69_report.report("69bl", [led69([prow("B", B_max=None), prow("G", B_max=3.0)], "l5.log")], bm.append)
bm2 = []
s69_report.report("69bl", [led69([prow("B", B_max=None), prow("G", B_max=4.0)], "l6.log")], bm2.append)
bm3 = []
s69_report.report("69bl", [led69([prow("B", B_max=None), prow("G", B_max=5.0)], "l7.log")], bm3.append)
check("L's B max with B unread (BASE-P prints no [HOFF]): limit = max(2, 4) from 68r's no-gate arms (B max 3-4 on LR), printed `B=- (unread; limit 4 from 68r no-gate arms)`; G=3 and G=4 inside, G=5 outside",
      "TOL69 l c2-100 B_max G vs B: G=3.0 B=- (unread; limit 4 from 68r no-gate arms) limit=max(2,4) inside" in bm and "TOL69 l c2-100 B_max G vs B: G=4.0 B=- (unread; limit 4 from 68r no-gate arms) limit=max(2,4) inside" in bm2
      and "TOL69 l c2-100 B_max G vs B: G=5.0 B=- (unread; limit 4 from 68r no-gate arms) limit=max(2,4) outside" in bm3, (bm[-2:], bm2[-2:], bm3[-2:]))
# a cut recorded as the user-owned TRUNCATED marker beside the ledger reads TRUNCATED; the stop sidecar is echoed by the scorer
_ldir = tempfile.mkdtemp(prefix="plan69-sc-")
_lp = os.path.join(_ldir, "ld.log")
open(_lp, "w").write("P38ROW " + json.dumps(srow("c2-100", "CAND")) + "\n")
open(os.path.join(_ldir, "TRUNCATED"), "w").close()
open(os.path.join(_ldir, "stops69.txt"), "w").write("STOPS69 count=1 rows=c2-100/CAND/s42/r1:fs_over=3\n")
import place38_parse as _pp
_old = _pp._score_guard
_pp._score_guard = lambda paths, out, cs, rows_fn=None: {"gate": "PASS"}
try:
    _o = []
    s.score69g([_lp], _o.append, "g1")
finally:
    _pp._score_guard = _old
check("the TRUNCATED marker beside the ledger makes a PASS read TRUNCATED (the ledger is root-owned: no LD-BATTERY-TRUNCATED line is written into it) and the scorer echoes the stop sidecar as STOPS69-RECORD",
      any(x.startswith("GATE-69G1 TRUNCATED") or x.startswith("GATE-69G1 STOP (computed TRUNCATED") for x in _o) and "STOPS69-RECORD STOPS69 count=1 rows=c2-100/CAND/s42/r1:fs_over=3" in _o, _o[-4:])
check("the engine-freeze check is documented as an operator step on the host in loopdiag_p69.sh", "git diff 3906ac6f main -- raptorpath/" in rd("loopdiag_p69.sh") and "Operator steps on the HOST" in rd("loopdiag_p69.sh"))
pe = rd("loopdiag_p69.sh")
check("rehearsal binding: a rehearsal refuses LD_BIN_PREBUILT_* (ABORT-SEAT); AMENDMENT69.txt is a run_all SENTINEL (a stale one cannot survive); a launch takes the seat shas from AMENDMENT69.txt's BINSHA lines, requires them equal to BINSHA.txt's and the commit= to carry the registered prefix (BASE-P included); LD_TEST_SEAMS=1 disabling the prefix checks is logged",
      "the rehearsal BUILDS every seat" in pe and 'AMENDMENT69.txt STOPPED-ALL"' in ra and 'SENTINELS="DONE-ALL FAILED-ALL TRUNCATED-ALL' in ra and 'grep -a "^BINSHA $_s " "$LD_RUN69R/AMENDMENT69.txt"' in pe and "AMENDMENT69.txt says" in pe and "does not carry the registered prefix" in pe
      and "the registered commit-pin prefix checks are DISABLED" in pe and "LD_PIN_PREFIX_CHECK" in pe and plan69.PIN_PREFIX["BASEP"] == "5bb8c147")
check("the new files are in the crlf guards of run_all and the battery", all(f in ra and f in bat for f in ("plan69.py", "s69_score.py", "s69_report.py", "test_plan69.py")))
# ── the review's items ──
def smoke_with_stop(which, arm_cell):
    rows = [srow(c, a, **({"stop69": ["fs_over=4"]} if (c, a) == arm_cell else {})) for c, _, a, _, _ in plan69.g_table(which, True)]
    return s.smoke69g(ledger(rows, "ss-%s.log" % which), which, lambda x: None)


check("both smokes fail on a stop reading of a smoke row (smoke69g and the 69b smoke)", smoke_with_stop("g1", ("c2-100", "CAND")) == 1 and smoke_with_stop("g1", ("c9-9", "x")) == 0 and smoke_with_stop("g2", ("c2-100", "CAND")) == 1)
pr = [dict(prow(a), stop69=(["fs_over=2"] if a == "G" else [])) for a in ("B", "G", "R4")]
check("smoke (69b) fails when a smoke row carries a stop reading, passes without", s.smoke("69bk", led69([dict(r, status="LIVE", problems=[]) for r in pr], "sk1.log"), lambda x: None) == 1
      and s.smoke("69bk", led69([dict(prow(a), stop69=[], problems=[]) for a in ("B", "G", "R4")], "sk2.log"), lambda x: None) == 0)
check("a stop is a LABEL, not a halt: the battery has no stopg / stopp call and no LD-BATTERY-STOPPED, the envelope has no rc-6 stage abort or FAILED-<stage> for a stop, records STOPS69 (count + rows) in the ledger after the replacement run and marks STOP / STOPPED-ALL; a dying scorer is ABORT-SCORE (a harness fault)",
      "s69_score.py stopg" not in bat and "s69_score.py stopp" not in bat and "LD-BATTERY-STOPPED" not in bat and "LD-BATTERY-STOPPED" not in rd("loopdiag_p69.sh") and "return 6" not in rd("loopdiag_p69.sh") and 'stopped=1' not in rd("loopdiag_p69.sh")
      and 'python3 ./s69_score.py stops g "$dir/ld.log" "$dir/repl.log"' in rd("loopdiag_p69.sh") and 'sidecar_write "$dir/stops69.txt" "$stopsl"' in rd("loopdiag_p69.sh") and "STOPPED-ALL" in rd("loopdiag_p69.sh") and "ABORT-SCORE" in rd("loopdiag_p69.sh")
      and "grep -aq 'LD-BATTERY-DONE'" in rd("loopdiag_p69.sh"))
check("RWM_BBR_PROBERTT_ROUNDS is in the battery's env -u scrub list and its header line", "-u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS" in bat and "RWM_HOFF_GATE RWM_BBR_PROBERTT_ROUNDS" in bat)
check("launches need LD_RUN69R and compare every seat's sha with its seat= line there; the pin prefixes of CAND (0522c480) and BASE-P (5bb8c147) are registered",
      "ABORT-REHEARSAL69" in rd("loopdiag_p69.sh") and "is not the rehearsal's binary" in rd("loopdiag_p69.sh") and plan69.PIN_PREFIX == {"BASE": "3906ac6f", "CAND": "0522c480", "BASEP": "5bb8c147"})
check("a launch is refused when LD_HARD is more than the registered offset (+ 300 s) away: 69a 3 h, 69b 4 h", {k: plan69.HARD_OFFSET_S[k] for k in ("69a", "69b")} == {"69a": 10800, "69b": 14400} and 'plan69.py hard-offset "$PLAN"' in ra and "-le $(( P69_HARD_MAX + 300 ))" in ra)

# score69g's check order and the BAND69 lines
import place38_parse as pp69  # noqa: E402


def score_g(rows, gate, which="g1", extra_lines=()):
    p = ledger(rows, "sg.log")
    if extra_lines:
        open(p, "a").write("\n".join(extra_lines) + "\n")
    old = pp69._score_guard
    pp69._score_guard = lambda paths, out, cs, rows_fn=None: {"gate": gate}
    try:
        o = []
        s.score69g([p], o.append, which)
        return o
    finally:
        pp69._score_guard = old


def last(o):
    return [x for x in o if x.startswith("GATE-69G")][-1]


stop_row = srow("c2-100", "CAND", stop69=["fs_over=3"])
void_row = srow("c2-100", "CAND", status="WITNESS-FAIL", void69=["VOID-INERT"], problems=["x"])
many_void = [srow("c2-100", "CAND", status="WITNESS-FAIL", void69=["VOID-INERT"], seed=str(sd)) for sd in range(5)]
check("score69g: computed class order UNSCOREABLE (abort) > NO VERDICT (more than 4 voided slots, or 41d's) > UNSCOREABLE (unreplaced void) > FAIL > TRUNCATED > PASS; GATE-69G agrees with VERDICT",
      last(score_g([void_row], "FAIL")).startswith("GATE-69G1 UNSCOREABLE") and last(score_g([void_row], "NO VERDICT")).startswith("GATE-69G1 NO VERDICT") and last(score_g(many_void, "PASS")).startswith("GATE-69G1 NO VERDICT")
      and last(score_g([srow("c2-100", "CAND")], "NO VERDICT")).startswith("GATE-69G1 NO VERDICT") and last(score_g([srow("c2-100", "CAND")], "FAIL")).startswith("GATE-69G1 FAIL")
      and last(score_g([srow("c2-100", "CAND")], "PASS", extra_lines=["LD-BATTERY-TRUNCATED at LD_HARD 1"])).startswith("GATE-69G1 TRUNCATED") and last(score_g([srow("c2-100", "CAND")], "PASS")) == "GATE-69G1 PASS"
      and last(score_g([srow("c2-100", "CAND")], "PASS", "g2")) == "GATE-69G2 PASS")
o_stop_pass = score_g([stop_row], "PASS")
o_stop_fail = score_g([stop_row], "FAIL")
check("a stop only withholds PASS: computed PASS reads `GATE-69G1 STOP (computed PASS ...)`; a FAIL, a NO VERDICT and an UNSCOREABLE keep their label (with the stop count); the rank-minp verdict and the STOPS69 line are printed either way",
      last(o_stop_pass).startswith("GATE-69G1 STOP (computed PASS") and last(o_stop_fail).startswith("GATE-69G1 FAIL (GATE-41d FAIL; 1 stop row(s))") and last(score_g([stop_row], "NO VERDICT")).startswith("GATE-69G1 NO VERDICT")
      and last(score_g([stop_row, srow("c2-100", "CAND", status="WITNESS-FAIL", void69=["VOID-INERT"], problems=["x"], seed="7")], "FAIL")).startswith("GATE-69G1 UNSCOREABLE") and any(x.startswith("STOPS69 count=1") for x in o_stop_pass) and any(x.startswith("  STOP69 c2-100 CAND") for x in o_stop_fail), (o_stop_pass[-3:], o_stop_fail[-3:]))
rows_b = [srow("c2-100", "BASE", mbps=90.0, inorder_mean=400.0, cpu_cli=10.0, cpu_srv=12.0, bytes=600000000), srow("c2-100", "CAND", mbps=90.0, inorder_mean=40.0, cpu_cli=11.0, cpu_srv=13.8, bytes=600000000)]
o = score_g(rows_b, "PASS")
check("BAND69 (G1): per cell and clause the median G/B ratio against section 17.3's band: c2 goodput 1.000 outside 0.985..1.005? inside; in-order 0.100 inside 0.08..0.20; cpu_cli 1.100 inside 1.04..1.12; a summary line",
      "BAND69 g1 c2-100 goodput G/B ratio=1.000 band=0.985..1.005 inside" in o and "BAND69 g1 c2-100 inorder_delay_mean G/B ratio=0.100 band=0.08..0.2 inside" in o and "BAND69 g1 c2-100 cpu_cli/GB G/B ratio=1.100 band=1.04..1.12 inside" in o
      and any(x.startswith("BAND69-SUMMARY g1") for x in o) and any(x.startswith("BAND69 g1 c8-100 goodput") and x.endswith("unread") for x in o) and not any(x.startswith("BAND69 g1 c8-100") and x.endswith("outside") for x in o), [x for x in o if "BAND69" in x][:5])
rows_c1s = [srow("c1s-400", "BASE", mbps=90.0, cpu_cli=10.0, cpu_srv=10.0, bytes=None), srow("c1s-400", "CAND", mbps=90.0, cpu_cli=10.5, cpu_srv=11.0, bytes=None)]
for r_ in rows_c1s:
    r_.pop("bytes", None)      # the c1s rows carry no bytes of their own (the battery sets it for c2 / c8 only): place41b_score.value takes the cell's table size
o = score_g(rows_c1s, "PASS")
check("BAND69 reads c1s cpu_cli/GB and cpu_srv/GB with the cell's table size (G/B 1.050 inside 1.0..1.1, 1.100 inside 1.0..1.12), and G2's c1s Z/B ratios print too; a missing median is `unread`, never `outside`",
      "BAND69 g1 c1s-400 cpu_cli/GB G/B ratio=1.050 band=1.0..1.1 inside" in o and "BAND69 g1 c1s-400 cpu_srv/GB G/B ratio=1.100 band=1.0..1.12 inside" in o and "BAND69 g2 c1s-400 cpu_cli/GB Z/B ratio=1.050 band=none (section 17.3 registers bands for G / B only)" in score_g(rows_c1s, "PASS", "g2")
      and "BAND69 g1 c1d-400 goodput G/B ratio=- band=0.98..1.06 unread" in o, [x for x in o if "c1" in x and "BAND69" in x])
o = score_g(rows_b, "PASS", "g2")
check("BAND69 (G2): the Z/B ratios print with no band (section 17.3 registers bands for G / B only)", "BAND69 g2 c2-100 goodput Z/B ratio=1.000 band=none (section 17.3 registers bands for G / B only)" in o and not any(x.startswith("BAND69-SUMMARY") for x in o))

# item 10: make_row's own WITNESS-FAIL on a 69b row is a replaceable VOID-WITNESS
_real = pp69.make_row


def _fake_make_row(cell, arm, seed, rep, rc, wall, drv, cli, srv, cot=0, sha=None, store=None):
    return {"cell": cell, "arm": arm, "seed": seed, "rep": rep, "status": "WITNESS-FAIL", "problems": ["make_row witness"], "dnf": False, "pipe_cli": None, "pipe_srv": None, "mbps": 90.0, "cpu_cli": 1.0, "cpu_srv": 1.0}


pp69.make_row = _fake_make_row
os.environ["LD_SHA_BASE"] = "a" * 64
try:
    rr = s.row_of("69bk", "c2-100", "B", "42", 1, 0, 50, [], [gen.STOCK], [], 0, "a" * 64)
finally:
    pp69.make_row = _real
    os.environ.pop("LD_SHA_BASE", None)
check("a leftover WITNESS-FAIL of the 41d machinery on a 69b row becomes VOID-WITNESS (replaceable); the replacement rule then re-runs it", rr["status"] == "VOID-WITNESS" and plan69.replaceable(rr["status"], "B", "69bk"), (rr["status"], rr["problems"]))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
