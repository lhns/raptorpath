#!/usr/bin/env python3
"""Plan 69's tables, seats, budgets, row witnesses (each void with a positive and a negative case), the null-clause smoke check, the stop reading, the report and the scrub of RWM_HOFF_GATE (static: the stub run
in test_stubrun.py executes it). The registration is reg-handoff-gate.md section 17."""
import json
import os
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
      "[ \"$W69\" = \"g1\" ] && arm_env=(RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1)" in rd("loopdiag_battery.sh") and plan69.G_CAND_ENV == {"g1": ["RWM_QUIC_CC=bbr_rs", "RWM_HOFF_GATE=1"], "g2": []})
check("the stage order: 69a = G1 then G2, 69b = K, A, RT, L, P; the seats of 69b stages L and P are BASE-P and CAND", plan69.stages("69a") == ["g1", "g2"] and plan69.stages("69b") == ["k", "a", "rt", "l", "p"] and plan69.stage_seats("l") == ("BASEP", "CAND"))
check("the echo constants equal bbr48_score's", (s.STOCK_ECHO, s.BRS_ECHO) == (b48.STOCK_ECHO, b48.BRS_ECHO))

# ── budgets (section 17.2) ──
check("budgets: 69a 10 000 s under LD_HARD = launch + 3 h, 69b 12 600 s under + 4 h, and each covers its own arithmetic (computed 7 700 s / 7 820 s, no build)",
      plan69.BUDGET_S["69a"] == 10000 and plan69.BUDGET_S["69b"] == 12600 and plan69.COMPUTED_S == {"69a": 7700, "69b": 7820}
      and all(plan69.COMPUTED_S[k] <= plan69.BUDGET_S[k] <= plan69.HARD_OFFSET_S[k] for k in ("69a", "69b")) and plan69.HARD_OFFSET_S == {"69a": 10800, "69b": 14400} and plan69.MIN_STAGE_S == 1800)
ra = rd("loopdiag_run_all.sh")
check("run_all refuses a launch with less than plan69.py budget left (ABORT-BUDGET, nothing run), the rehearsal with its own figure",
      'python3 ./plan69.py budget "$PLAN$([ "$REHEARSE" = 1 ] && echo -rehearsal)"' in ra and "ABORT-BUDGET plan $PLAN: ${P69_LEFT}s before LD_HARD" in ra)
check("a stage with under 1800 s left is not started and a cut stage reads TRUNCATED (plan 67's truncation rules, in the envelope)", '"$bto" -lt 1800' in rd("loopdiag_p69.sh") and "TRUNCATED stage $name" in rd("loopdiag_p69.sh"))

# ── the scrub ──
bat = rd("loopdiag_battery.sh")
check("RWM_HOFF_GATE is in the battery's unconditional `env -u` list and in the ledger's env header line", re.search(r"-u RWM_QUIC_CC -u RWM_HOFF_GATE -u RWM_STORE_LAW", bat) is not None and "RWM_QUIC_CC RWM_HOFF_GATE RWM_STORE_LAW RWM_RDIAG" in bat)
check("the scrub precedes the arm env on the command line (a G row's own RWM_HOFF_GATE=1 is set after it)", bat.index("-u RWM_HOFF_GATE -u RWM_STORE_LAW") < bat.index('"${arm_env[@]}" "${evt_env[@]}"'))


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
check("VOID-INERT: hand_bind <= 0 (or unread) on a G row at c2 / c8 in G1, K, A; not at c1s / c1d, not in RT / L / P",
      labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "g1") == ["VOID-INERT"] and labels("G", "c8-100", W(**dict(G_OK, hand_bind=None)), "a") == ["VOID-INERT"] and labels("G", "c2-100", W(**dict(G_OK, hand_bind=0.0)), "k") == ["VOID-INERT"]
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
      s.stop_of("G", W(**dict(G_OK, fs_over=2))) == ["fs_over=2"] and s.stop_of("G", W(**dict(G_OK, gates=["off"]))) == ["HARNESS-FAULT gate=on missing"] and s.stop_of("G", W(**G_OK)) == [] and s.stop_of("B", W(fs_over=5)) == [] and s.stop_of("Z", W()) == [])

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
ld = ledger([srow("c2-100", "CAND", stop69=["fs_over=4"], status="WITNESS-FAIL")], "ld.log")
check("stopg: a G row with fs_over > 0 stops the stage even when the row is voided; a clean ledger does not", s.stop_g(ld, lambda x: None) == 1 and s.stop_g(ledger([srow("c2-100", "CAND")], "ld2.log"), lambda x: None) == 0)
check("block1g: a first row that is not LIVE stops the stage, a LIVE first row passes", s.block1_g("g1", ledger([srow("c2-100", "BASE", status="WITNESS-FAIL", problems=["x"])], "b1.log"), lambda x: None) == 1 and s.block1_g("g1", ledger([srow("c2-100", "BASE")], "b2.log"), lambda x: None) == 0)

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
      "READ69 a c2-100 coded_share arm=Z" in txt and "READ69 a c2-100 hand_bind arm=G n=1 med=0.600" in txt and "ZINB69 a c2-100 coded_share Z median 0.100 inside B's row range" in txt and "VOID69 c2-100 Z s7 rep1: VOID-NOREPAIR" in txt, txt[-900:])
out = []
s69_report.report("69bl", [led69([prow("B"), prow("G", B_max=2.0, cod_src=0.025)], "l.log")], out.append)
check("the L report prints repairs per source and B max; the P report spare_bind and coded share",
      any("READ69 l c2-100 repairs_per_source arm=G" in x for x in out) and any("READ69 l c2-100 B_max arm=G n=1 med=2.000" in x for x in out), out[-4:])
out = []
s69_report.report("69bp", [led69([prow("B"), prow("G")], "p.log")], out.append)
check("the P report prints spare_bind and coded share", any("READ69 p c2-100 spare_bind arm=G" in x for x in out) and any("READ69 p c2-100 coded_share arm=B" in x for x in out), out[-3:])
out = []
s69_report.report("69brt", [led69([prow("B"), prow("G"), prow("Z")], "rt.log")], out.append)
check("the RT report prints the in-order delay of B, G and Z with G/B and Z/B", any("READ69 rt c2-100 inorder_delay_ms arm=Z" in x for x in out) and any("RATIO69 rt c2-100 inorder_delay_ms Z/B" in x for x in out))
check("replace(): a precondition void of a B row is replaceable once, a G fs_over STOP or a crashed CAND row is not",
      plan69.replaceable("VOID-WITNESS", "B", "69bk") and plan69.replaceable("VOID-INERT", "G", "69bk") and plan69.replaceable("NO_DATA", "B", "69bk") and not plan69.replaceable("NO_DATA", "G", "69bk") and not plan69.replaceable("VOID-SEAT", "B", "69bk")
      and not plan69.replaceable("LIVE", "B", "69bk"))
check("seams: the registered design shows none; a shrunk constant is named", plan69.seams(96) == [] and plan69.seams(16) == ["G_ROWS69=16(registered 96)"])
check("BASE is pinned to main 3906ac6f (plan69.PIN_PREFIX); the envelope refuses another BASE pin unless the stub marker is set", plan69.PIN_PREFIX == {"BASE": "3906ac6f"} and "is not the registered pin" in rd("loopdiag_p69.sh") and 'plan69.py pin-prefix "$_s"' in rd("loopdiag_p69.sh"))
check("the new files are in the crlf guards of run_all and the battery", all(f in ra and f in bat for f in ("plan69.py", "s69_score.py", "s69_report.py", "test_plan69.py")))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
