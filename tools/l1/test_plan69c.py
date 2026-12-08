#!/usr/bin/env python3
"""Plan 69c's tables, seats, budgets, scrub, row witnesses, the C witness, D's trigger, the ladder and the qrn / qmin_us readouts (docs/derivations/reg-bbrrs-alone.md). Static and unit checks; the stub runs in
test_stubrun.py execute the envelope, the battery and the parsers end to end. Every behaviour change of the 69c harness has a case here that fails on harness69 `1c225470`."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import json
import os
os.environ.setdefault("LD_MACHINE", "legacy")      # no default in the scorer (ABORT-MACHINE): these tests are the legacy machine unless a check sets another
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bbr48_score as b48  # noqa: E402
import place38_parse as pp  # noqa: E402
import place41b_score as pb  # noqa: E402
import plan69  # noqa: E402
import s69_report  # noqa: E402
import s69_score as s  # noqa: E402
import s69c_report as rc  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:700]) if not ok else ""))
    if not ok:
        fails += 1


def rd(f):
    return open(os.path.join(HERE, f), encoding="utf-8", newline="").read()


C2, C8, C1S, C1D = plan69.C2, plan69.C8, plan69.C1S, plan69.C1D

# ── tables ──
g3 = plan69.g_table("g3")
p38 = [r for r in g3 if r[2] != "Z"]
zs = [r for r in g3 if r[2] == "Z"]
check("G3's table is plan 41d's 96 slots in 41d's order with the 24 Z slots interleaved (120 lines); the P38 slots are exactly plan 41c's", len(g3) == 120 and p38 == list(pp.plan41c()) and len(zs) == 24, (len(g3), len(p38)))
ok_z = True
for g, (seed, rep) in enumerate(pp.BLOCKS41C):
    for cell in (C2, C8):
        idx = [i for i, r in enumerate(g3) if r[0] == cell and r[3] == seed and r[4] == rep]
        arms = [g3[i][2] for i in idx]
        pair = ["BASE", "CAND"] if g % 2 == 0 else ["CAND", "BASE"]
        ok_z = ok_z and idx == list(range(idx[0], idx[0] + 3)) and arms == (pair + ["Z"] if (g // 2) % 2 == 0 else ["Z"] + pair)
check("each group holds one Z row at c2 and one at c8 next to that cell's pair: after it when g // 2 is even, before it when odd; no Z row at c1s / c1d", ok_z and {r[0] for r in zs} == {C2, C8} and sum(1 for r in zs if r[0] == C2) == 12)
check("Z holds no fixed slot: it leads in some groups and trails in others (both positions occur)", {g3[g3.index(z) - 1][2] == "BASE" or g3[g3.index(z) - 1][2] == "CAND" for z in zs} != set() and any(g3[i][2] == "Z" and g3[i - 1][0] != g3[i][0] for i in range(1, 120)) and any(g3[i][2] == "Z" and g3[i - 1][0] == g3[i][0] for i in range(1, 120)))
check("the G3 smoke is a BASE and a CAND row on each of the four cells and a Z row on c2 and on c8 (10 rows); `plan69.py plan 41d g3` prints the table", len(plan69.g_table("g3", True)) == 10 and [r[2] for r in plan69.g_table("g3", True)][-2:] == ["Z", "Z"])
tc = plan69.table("c")
check("stage C: 12 groups of (B, R4) at c1s then c1d (48 slots), the same pair order in both cells of a group: B, R4 on even groups and R4, B on odd ones (plan 41c's rotation), seeds 42 / 7 rep-major",
      len(tc) == 48 and [r[2] for r in tc[:4]] == ["B", "R4", "B", "R4"] and [r[2] for r in tc[4:8]] == ["R4", "B", "R4", "B"] and [r[0] for r in tc[:4]] == [C1S, C1S, C1D, C1D] and [(r[3], r[4]) for r in tc[::4]] == [(("42", "7")[g % 2], g // 2 + 1) for g in range(12)]
      and len({(r[0], r[2], r[3], r[4]) for r in tc}) == 48)
td = plan69.table("d")
check("stage D: 12 groups x (Boff, Zoff, Bon, Zon) = 48 slots at c2, the arm order rotated per group (plan69's _rot), every arm 12 times",
      len(td) == 48 and all(sum(1 for r in td if r[2] == a) == 12 for a in ("Boff", "Zoff", "Bon", "Zon")) and [r[2] for r in td[:4]] == ["Boff", "Zoff", "Bon", "Zon"] and [r[2] for r in td[4:8]] == ["Zoff", "Bon", "Zon", "Boff"] and {r[0] for r in td} == {C2})
check("the Z table (plan 69cz) is the 24 Z slots of G3 in G3's order", plan69.table("z") == zs and plan69.count_rows("69cz") == 24 and plan69.count_rows("69cd") == 48 and plan69.count_rows("69cc") == 48)
check("sessions: 69c1 = G3 then D, 69c2 = C, the rehearsal token 69c smokes all three; seats BASE and CAND only; the plan ids map to stages",
      plan69.stages("69c1") == ["g3", "d"] and plan69.stages("69c2") == ["c"] and plan69.stages("69c") == ["g3", "d", "c"] and plan69.SESSION_SEATS["69c1"] == ("BASE", "CAND") == plan69.SESSION_SEATS["69c2"]
      and plan69.PLAN_STAGE["69cz"] == "z" and plan69.PLAN_STAGE["69cd"] == "d" and plan69.PLAN_STAGE["69cc"] == "c" and plan69.STAGE_PLAN["g3"] == "41d")

# ── seats, arms, specs ──
check("the seats: B-off / B-on run BASE, Z-off / Z-on run CAND (every arm name but B used to land on CAND), R4 CAND, Z CAND",
      [plan69.seat_of("69cd", a) for a in ("Boff", "Zoff", "Bon", "Zon")] == ["BASE", "CAND", "BASE", "CAND"] and plan69.seat_of("69cc", "B") == "BASE" and plan69.seat_of("69cc", "R4") == "CAND" and plan69.seat_of("69cz", "Z") == "CAND"
      and plan69.seat_of("69cc", "Boff") is None and plan69.seat_of("69bk", "B") == "BASE" and plan69.seat_of("41d", "BASE") == "BASE")
check("the arm specs: C = 5 GB / 200 s / Bulk at c1s and c1d, B none and R4 bbr_rs alone; D = c2 Realtime 100 MB / 150 s (plan 64's stage R), the -off arms carry the battery token LD_DIAGS=off and nothing else; Z = c2 / c8 Bulk 600 MB / 200 s, no env",
      plan69.armspec("69cc", C1S, "B") == (5000000000, 200, "bulk", []) and plan69.armspec("69cc", C1D, "R4") == (5000000000, 200, "bulk", ["RWM_QUIC_CC=bbr_rs"]) and plan69.armspec("69cc", C2, "B") is None
      and plan69.armspec("69cd", C2, "Boff") == (100000000, 150, "realtime", ["LD_DIAGS=off"]) and plan69.armspec("69cd", C2, "Zoff")[3] == ["LD_DIAGS=off"] and plan69.armspec("69cd", C2, "Bon")[3] == [] and plan69.armspec("69cd", C2, "Zon")[3] == []
      and plan69.armspec("69cz", C8, "Z") == (600000000, 200, "bulk", []) and plan69.armspec("69cz", C1S, "Z") is None and plan69.DIAGS_OFF == "LD_DIAGS=off")
bat = rd("loopdiag_battery.sh")
check("G3's CAND arm is R4: plan69.G_CAND_ENV['g3'] / G_CAND_ARM['g3'] and the battery's line agree, and G3 is not G1's gate", plan69.G_CAND_ENV["g3"] == ["RWM_QUIC_CC=bbr_rs"] and plan69.G_CAND_ARM["g3"] == "R4"
      and '[ "$W69" = "g3" ] && arm_env=(RWM_QUIC_CC=bbr_rs)' in bat and '[ "$W69" = "g1" ] && arm_env=(RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1)' in bat)
check("the battery accepts g3 wherever g1 | g2 is (LD_WITNESS69), knows the plan ids 69cz / 69cd / 69cc in the P69 case and the plan whitelist, and the parser hook reads g3",
      '"$W69" = "g3" ]; }; }' in bat and "69bk|69ba|69brt|69bl|69bp|69cz|69cd|69cc) P69=1" in bat and bat.count("69cz|69cd|69cc") >= 3 and 'LD_WITNESS69") in ("g1", "g2", "g3")' in rd("place38_parse.py"))
scrub = ["RWM_CC_PACE", "RWM_DELTA", "RWM_MIN_R", "RWM_COPA_DELTA", "RWM_COPA_WIRE", "RWM_COMPLETION_EXPOSURE", "RWM_CC_PACE_HR", "RWM_COPA_FEED", "RWM_COPA_COMPETE", "RWM_INFL_CAP", "RWM_INFL_BDP", "RWM_REACT_CAP"]
m = re.search(r'\[ "\$P69C" = 1 \] && SCRUB_EXTRA\+=\(([^)]*)\)', bat)
check("plan 69c's extra env -u scrub: the twelve knobs of the registration, for G3 and for 69cz / 69cd / 69cc only (SCRUB_EXTRA keeps 69a / 69b and every other plan's list), plus the unconditional RWM_QUIC_CC / RWM_HOFF_GATE",
      m is not None and m.group(1).split(" -u ") == ["-u " + scrub[0]] + scrub[1:] and 'P69C=0; case "$PLAN" in 69cz|69cd|69cc) P69C=1' in bat and '[ "$W69" = "g3" ] && P69C=1' in bat
      and "-u RWM_QUIC_CC" in bat and "-u RWM_PLACE_T -u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS" in bat and bat.index("-u RWM_HOFF_GATE") < bat.index('"${arm_env[@]}" "${evt_env[@]}"'))
check("the per-arm diagnostics switch: a diagnostics-off row drops RWM_DIAG (-u, placed with the scrub: GNU env takes options only before the first NAME=VALUE), RWM_RTOBS and RWM_RDIAG and keeps RWM_GEN=0 and the timeout; every other row's env is the old line (RWM_DIAG=1 from diag_env)",
      'diag_env=(RWM_DIAG=1); diag_scrub=(); instr_env=("${INSTR_ENV[@]}")' in bat and 'diag_env=(); diag_scrub=(-u RWM_DIAG); instr_env=()' in bat and 'RWM_RTOBS=*|RWM_RDIAG=*) ;;' in bat
      and '"${diag_scrub[@]}" "${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}"' in bat and 'RWM_GEN=0 "${diag_env[@]}" "${instr_env[@]}" "${tmo_env[@]}"' in bat and 'LD_DIAGS=off' in bat)
check("G3's Z rows run inside G3's battery run as rows of plan 69cz (the P69 branch, the CAND seat's binary, the s69_score parser, P69ROW in the same ledger), never through place38_parse's pools",
      'if [ "$W69" = "g3" ] && [ "$arm" = "Z" ]; then local PLAN=69cz P69=1; fi' in bat and 'python3 ./plan69.py plan 41d g3' in bat)

# ── budgets, start thresholds, offsets (section 7) ──
check("budgets: 69c1 10 000 s under LD_HARD = launch + 3 h, 69c2 12 100 s under + 3.5 h, the rehearsal 3 600 s; the expected figures are the registered 5 890 s (about 5 900) and 3 500 s; each covers its own arithmetic and the registered worst case",
      plan69.BUDGET_S["69c1"] == 10000 and plan69.BUDGET_S["69c2"] == 12100 and plan69.BUDGET_S["69c1-rehearsal"] == plan69.BUDGET_S["69c2-rehearsal"] == 3600 and plan69.COMPUTED_S["69c1"] == 5890 and plan69.COMPUTED_S["69c2"] == 3500
      and plan69.HARD_OFFSET_S["69c1"] == 10800 and plan69.HARD_OFFSET_S["69c2"] == 12600
      and 900 + (6250 + 600) + (1440 + 600) <= plan69.BUDGET_S["69c1"] <= plan69.HARD_OFFSET_S["69c1"] and 900 + (10320 + 860) <= plan69.BUDGET_S["69c2"] <= plan69.HARD_OFFSET_S["69c2"]
      and plan69.COMPUTED_S["69c1"] <= plan69.BUDGET_S["69c1"] and plan69.COMPUTED_S["69c2"] <= plan69.BUDGET_S["69c2"] and 215 * 48 == 10320)
check("start thresholds: G3 7 000 s, D 2 100 s, C 11 200 s; every other stage keeps plan 67's 1 800 s", [plan69.STAGE_MIN_S[x] for x in ("g3", "d", "c")] == [7000, 2100, 11200] and plan69.MIN_STAGE_S == 1800)
check("the registered constants are seams: N_GROUPS_D and N_GROUPS_C are in REGISTERED (a changed value is ABORT-SEAM without LD_TEST_SEAMS)", plan69.REGISTERED["N_GROUPS_D"] == 12 and plan69.REGISTERED["N_GROUPS_C"] == 12 and plan69.N_GROUPS_D == 12 and plan69.N_GROUPS_C == 12 and plan69.seams(96) == [])
ra = rd("loopdiag_run_all.sh")
pe = rd("loopdiag_p69.sh")
check("run_all knows the tokens 69c1 / 69c2 (P69, the plan list, LD_REHEARSE, the budget guard through plan69.py budget) and the new scorer is in the CRLF guard",
      "69a|69b|69c1|69c2) P69=1" in ra and "69|69a|69b|69c1|69c2) ;;" in ra.replace("65|67|69a|69b|69c1|69c2|70a) ;;", "69|69a|69b|69c1|69c2) ;;") and "s69c_report.py" in ra and "test_plan69c.py" in ra)

# ── the envelope: seats equal 69a's, installs by sha, stage thresholds, session-only rehearsal check ──
check("69c seats must equal 69a's shas (LD_RUN69A: ABORT-SEAT before any row); 69c2 needs LD_RUN69C1's complete ledgers (ABORT-ORDER); the rehearsal-pass check covers only the launched session's stages",
      'ABORT-SEAT plan $PLAN needs LD_RUN69A' in pe and 'ABORT-SEAT plan $PLAN seat $_s: ${P69SHA[$_s]} is not 69a' in pe and "ABORT-ORDER plan 69c2" in pe and 'for _rs in "${P69STAGES[@]}"; do' in pe and "for _rs in g1 g2 k a rt l p" not in pe)
check("a 69c rehearsal installs the saved binaries by sha (it builds nothing new) and refuses a build; the pins ride (LD_BASE_SHA reaches G3); the rehearsal of 69a / 69b still builds",
      'if [ "$REHEARSE" = 1 ] && [ "$P69C" != 1 ] && [ "${P69PRE[$_s]}" = 1 ]' in pe and '{ [ "$REHEARSE" != 1 ] || [ "$P69C" = 1 ]; } && [ "${P69PRE[$_s]}" != 1 ]' in pe and '|| [ "$P69C" = 1 ]; then      # a built seat needs its commit pin' in pe
      and 'g1|g2|g3)' in pe and 'LD_BASE_SHA="${P69PIN[BASE]}"' in pe)
check("G3's Z replacement run (its own cap of 4, its own ledger replz.log) and the 69c stops / scoring are wired: stops g3 / c, scoreg g3 over ld.log repl.log replz.log, the Z slots checked complete",
      'plan69.py replacements 69cz "$dir/ld.log"' in pe and "LD_TAG=replz" in pe and 'stops g3 "$dir/ld.log" "$dir/repl.log" "$dir/replz.log"' in pe and 'stops c "$dir/ld.log"' in pe and 'plan69.py check 69cz "$dir/ld.log"' in pe)

# ── replacement rules ──
check("stage C: a B crash (VOID-RC or NO_DATA) is replaceable once under the cap, an R4 crash never is; 69b's B VOID-RC stays unreplaceable; a witness void is replaceable on every arm",
      plan69.replaceable("VOID-RC", "B", "69cc") and plan69.replaceable("NO_DATA", "B", "69cc") and not plan69.replaceable("VOID-RC", "R4", "69cc") and not plan69.replaceable("NO_DATA", "R4", "69cc") and not plan69.replaceable("VOID-RC", "B", "69bk")
      and plan69.replaceable("VOID-WITNESS", "R4", "69cc") and plan69.replaceable("VOID-WITNESS", "Zoff", "69cd") and plan69.replaceable("VOID-WITNESS", "Z", "69cz"))
tmp = os.path.join(os.environ.get("TMPDIR") or os.environ.get("TEMP") or "/tmp", "t69c-%d" % os.getpid())
os.makedirs(tmp, exist_ok=True)


def led(rows, name):
    path = os.path.join(tmp, name)
    with open(path, "w", newline="\n") as fh:
        for r in rows:
            fh.write("P69ROW " + json.dumps(r, sort_keys=True) + "\n")
        fh.write("LD-BATTERY-DONE tag=ld blocks=1\n")
    return path


def zrow(cell, seed, rep, status="LIVE"):
    return {"cell": cell, "arm": "Z", "seed": seed, "rep": rep, "status": status, "problems": [], "dnf": False, "void69": [], "stop69": []}


zl = led([zrow(C2, "42", 1, "VOID-WITNESS"), zrow(C8, "42", 1), zrow(C2, "7", 1, "VOID-WITNESS"), zrow(C2, "42", 1), zrow(C8, "7", 1, "VOID-INERT")], "z1.log")
check("plan69.py replacements: the Z slots whose one row is a replaceable void, as `cell def Z seed rep` lines (a slot with its replacement is not listed again); at most 4", plan69.replacements("69cz", zl) == ["c2-100 def Z 7 1", "c8-100 def Z 7 1"], plan69.replacements("69cz", zl))
many = led([zrow(C2, str(100 + i), 1, "VOID-WITNESS") for i in range(7)], "z2.log")
check("the Z replacement cap is 4 slots of their own", len(plan69.replacements("69cz", many)) == 4)

# ── row witnesses ──


def W(**kw):
    w = {"cc": "bbr", "gates": [], "hoff_lines": 0, "qcc_block": False, "fs_over": None, "hand_bind": None, "spare_bind": None, "B_max": None, "cod": 5, "cpu_cli_gb": 100.0, "cpu_srv_gb": 100.0, "n_diag": 40, "n_hoff": 0,
         "gate_tok": {"cli": {"RWM_DIAG": "1", "RWM_RDIAG": "1", "RWM_RTOBS": "1", "RWM_HOFF_GATE": "0"}, "srv": {"RWM_DIAG": "1", "RWM_RDIAG": "1", "RWM_RTOBS": "1", "RWM_HOFF_GATE": "0"}}}
    w.update(kw)
    return w


def labs(kind, w, stage, cell=C2, diags=None):
    return sorted({lab for lab, _ in s.witness_problems(kind, cell, w, stage, None, diags)})


check("B rows carry no [QCC] block in the 69c stages (VOID-WITNESS), and 69b's K stage does not ask", labs("B", W(qcc_block=True), "g3") == ["VOID-WITNESS"] and labs("B", W(qcc_block=True), "c") == ["VOID-WITNESS"] and labs("B", W(qcc_block=True), "k") == [])
check("R4 rows carry the [QCC] block in G3 and C (VOID-WITNESS), and K does not ask", labs("R4", W(cc="bbr_rs", gates=["off"], qcc_block=False), "g3") == ["VOID-WITNESS"] and labs("R4", W(cc="bbr_rs", qcc_block=False), "c") == ["VOID-WITNESS"]
      and labs("R4", W(cc="bbr_rs", qcc_block=True), "c") == [] and labs("R4", W(cc="bbr_rs", qcc_block=False), "k") == [])
check("R4 echoes bbr_rs and prints no gate=on; B and Z echo quinn's BBR (G3, Z, C)", labs("R4", W(cc="bbr", qcc_block=True), "g3") == ["VOID-WITNESS"] and labs("R4", W(cc="bbr_rs", gates=["on"], qcc_block=True), "c") == ["VOID-WITNESS"]
      and labs("Z", W(cc="bbr_rs"), "z") == ["VOID-WITNESS"] and labs("Z", W(gates=["on"]), "z") == ["VOID-WITNESS"] and labs("Z", W(qcc_block=True), "z") == ["VOID-WITNESS"] and labs("Z", W(), "z") == [])
row_ok = {"cell": C2, "dnf": False, "mbps": 1.0}
check("a null clause field on a completed G3 row is VOID-WITNESS, a DNF row is exempt (as in G1 / G2)", any("null-clause-field" in t for _, t in s.witness_problems("R4", C2, W(cc="bbr_rs", qcc_block=True), "g3", dict(row_ok, cpu_cli=None, cpu_srv=1.0, cli_lag_E=1.0, srv_lag_E=1.0, inorder_mean=1.0))) and
      not s.witness_problems("R4", C2, W(cc="bbr_rs", qcc_block=True), "g3", dict(row_ok, dnf=True)))
check("stage D's switch: off rows need [GATES] RWM_DIAG / RWM_RDIAG / RWM_RTOBS all 0 on both ends and zero [DIAG] and [HOFF] lines; on rows all 1 and a [DIAG] line",
      labs("B", W(), "d", C2, "on") == [] and labs("B", W(), "d", C2, "off") == ["VOID-WITNESS"] and labs("B", W(n_diag=0), "d", C2, "on") == ["VOID-WITNESS"]
      and labs("B", W(n_diag=0, gate_tok={e: {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0", "RWM_HOFF_GATE": "0"} for e in ("cli", "srv")}), "d", C2, "off") == []
      and labs("B", W(n_diag=3, gate_tok={e: {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0", "RWM_HOFF_GATE": "0"} for e in ("cli", "srv")}), "d", C2, "off") == ["VOID-WITNESS"]
      and labs("B", W(n_diag=0, n_hoff=2, gate_tok={e: {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0", "RWM_HOFF_GATE": "0"} for e in ("cli", "srv")}), "d", C2, "off") == ["VOID-WITNESS"])
check("stage D: one end with a diagnostic gate on voids an off row (RWM_RTOBS left on the server)", labs("B", W(n_diag=0, gate_tok={"cli": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "0", "RWM_HOFF_GATE": "0"}, "srv": {"RWM_DIAG": "0", "RWM_RDIAG": "0", "RWM_RTOBS": "1", "RWM_HOFF_GATE": "0"}}), "d", C2, "off") == ["VOID-WITNESS"])
check("stage D: the hand-off gate echoed on, a wrong controller echo and a null CPU field void a row (controller echo, no hand-off gate, cpu_cli and cpu_srv non-null)",
      labs("Z", W(gate_tok={"cli": {"RWM_DIAG": "1", "RWM_RDIAG": "1", "RWM_RTOBS": "1", "RWM_HOFF_GATE": "1"}, "srv": W()["gate_tok"]["srv"]}), "d", C2, "on") == ["VOID-WITNESS"] and labs("Z", W(cc="bbr_rs"), "d", C2, "on") == ["VOID-WITNESS"]
      and labs("B", W(cpu_cli_gb=None), "d", C2, "on") == ["VOID-WITNESS"] and labs("B", W(cpu_srv_gb=None), "d", C2, "on") == ["VOID-WITNESS"])
check("stage D's arms map to their kinds (B-off is a B row: quinn's BBR, BASE; Z-on is a Z row)", [plan69.ARM_KIND[a] for a in ("Boff", "Zoff", "Bon", "Zon")] == ["B", "Z", "B", "Z"])
for arm in ("Boff", "Zoff", "Bon", "Zon"):
    pass

# ── stops (section 10): a witness failed again after the slot's one replacement ──


def prow(cell, arm, seed="42", rep=1, status="LIVE", dnf=False, void=(), **kw):
    r = {"cell": cell, "arm": arm, "seed": seed, "rep": rep, "status": status, "dnf": dnf, "mbps": 100.0, "cpu_cli": 10.0, "cpu_srv": 10.0, "bytes": 100000000, "store": "def", "problems": [], "void69": list(void), "stop69": [], "w69": {}}
    r.update(kw)
    return r


twice = [prow(C2, "Z", status="VOID-WITNESS", void=["VOID-WITNESS"]), prow(C2, "Z", status="VOID-WITNESS", void=["VOID-WITNESS"])]
check("a slot whose witness fails a second time after its one replacement is a STOP (69c repeat rule); the first failure alone, or a replacement that holds, is not",
      len(s.stop_rows(twice, repeat=True)) == 1 and s.stop_rows(twice) == [] and s.stop_rows(twice[:1], repeat=True) == [] and s.stop_rows([twice[0], prow(C2, "Z")], repeat=True) == [])
shaw = prow(C2, "Z", status="VOID-SEAT", problems=["bin-sha=abc (want def for seat CAND)"])
check("a wrong sha again after the replacement is a STOP too (a seat fault)", len(s.stop_rows([dict(shaw), dict(shaw)], repeat=True)) == 1)
check("a DNF final row is exempt from the witnesses and is not a stop", s.stop_rows([twice[0], prow(C2, "Z", dnf=True, void=["VOID-WITNESS"])], repeat=True) == [])

# ── bbr48_score: qrn and the last qmin_us per leg (real lines of stage K's R4 rows) ──
K_C8 = ("[QCC] t=49.9s p0:qm=B qrt_us=6122 qsr_us=18006 qbw=12853355 qmin_us=6075 qcns=2395/197/7734              qrn=4 qrus=182548 qrb=1531031 qab=534989639 qage_us=4082608 qal=638/160/3467 "
        "p1:qm=B qrt_us=34173 qsr_us=45178 qbw=2547690 qmin_us=34088 qcns=4022/196/11812              qrn=3 qrus=449234 qrb=828402 qab=107076678 qage_us=537693 qal=1166/39/4169")
K_C2_OLD = "[QCC] t=3.0s p0:qm=B qrt_us=8230 qsr_us=22172 qbw=13334820 qmin_us=8207 qcns=4771/11/6743"
q = b48.qcc_series([K_C8, K_C2_OLD])
check("_QCC_BLOCK parses qrn per leg on the real two-leg line of stage K (qrn 4 and 3, after the padded qcns); a block without qrn reads None; the other fields and the unparsed-block count are unchanged",
      q[0][1][0]["qrn"] == 4 and q[0][1][1]["qrn"] == 3 and q[0][1][0]["qmin_us"] == 6075 and q[0][1][1]["qmin_us"] == 34088 and q[0][2] == 0 and q[1][1][0]["qrn"] is None and q[1][1][0]["qcns_mean"] == 6743 and q[1][2] == 0)
one_no_qrn = "[QCC] t=1.0s p0:qm=B qrt_us=1 qsr_us=2 qbw=3 qmin_us=0 qcns=1/2/3 p1:qm=B qrt_us=1 qsr_us=2 qbw=3 qmin_us=7 qcns=1/2/3              qrn=5 qrus=1"
q = b48.qcc_series([one_no_qrn])
check("a block without qrn does not borrow the next block's (leg 0 None, leg 1 5); qmin_us = 0 is read as 0, not as missing", q[0][1][0]["qrn"] is None and q[0][1][1]["qrn"] == 5 and q[0][1][0]["qmin_us"] == 0)
# row_readouts: qrn_last / qmin_us_last per leg, from the LAST [QCC] line of the leg (warm-up lines included)
import stubrun_gen as gen  # noqa: E402
cli = gen.run_lines("c8", True, n=100)
ro, pr = b48.row_readouts(cli + [K_C8.replace("t=49.9s", "t=60.0s"), K_C8.replace("t=49.9s", "t=61.0s").replace("qrn=4", "qrn=7").replace("qmin_us=6075", "qmin_us=0")], [], "c8-100", "CAND")
check("row_readouts carries qrn_last and qmin_us_last per leg, from the leg's last [QCC] line (qmin_us 0 stays 0)", ro["qcc"][0]["qrn_last"] == 7 and ro["qcc"][0]["qmin_us_last"] == 0 and ro["qcc"][1]["qrn_last"] == 3 and ro["qcc"][1]["qmin_us_last"] == 34088, ro["qcc"])


# ── stage C: the collapse witness (section 5) ──
def crow(cell, arm, seed, rep, r2b=0.0, qmin=300, qrn=3, status="LIVE", dnf=False, mbps=1000.0, active=(True, True), **kw):
    n = 1 if cell == C1S else 2
    legs = [{"active_n": 300 if active[i] else 0, "r2a": r2b, "r2b": r2b, "B_med": 0, "wrtt_med": 5.0, "rtt_med": 5.0, "dgq_full": 0, "dgev": 0, "bdp": 250000} for i in range(n)]
    qc = [{"n": 100, "occ": {"S": 0, "D": 0, "B": 1.0, "R": 0}, "qrt_us_med": 2000, "qsr_us_med": 4000, "margin_med": 1.0, "qmin_us_med": qmin, "qcns_mean": 1, "qrn_last": (qrn[i] if isinstance(qrn, (list, tuple)) else qrn), "qmin_us_last": qmin} for i in range(n)]
    b = {"span_s": 120.0, "n_diag": 400, "legs": legs, "r2b": r2b, "qcc": qc, "echo": {}}
    return prow(cell, arm, seed, rep, status=status, dnf=dnf, mbps=mbps, bytes=5000000000, b48=None if status != "LIVE" else b, **kw)


def cset(b_r2b=(0.4, 0.4, 0.4) + (0.0,) * 9, r4_r2b=(0.0,) * 12, qmin=(300,) * 12, qrn=(3,) * 12, cells=(C1S, C1D)):
    rows = []
    for cell in cells:
        for k in range(12):
            seed, rep = ("42", "7")[k % 2], k // 2 + 1
            rows.append(crow(cell, "B", seed, rep, r2b=b_r2b[k]))
            rows.append(crow(cell, "R4", seed, rep, r2b=r4_r2b[k], qmin=qmin[k], qrn=qrn[k]))
    return rows


def wc(rows, **kw):
    return rc.witness_c(rows, **kw)


w = wc(cset())
check("C MET: R4's R2b low on every row, B shows the collapse (3 of 12 rows above 0.25), the latched minimum on 12 of 12 R4 rows (<= 500 us) and qrn >= 2 on every active leg, at both cells -> the overall witness is MET",
      w["cells"][C1S]["state"] == "MET" and w["cells"][C1D]["state"] == "MET" and w["overall"] == "MET", w["cells"][C1S])
check("C NOT MET: R4's median R2b above 0.05 (whatever B reads)", wc(cset(r4_r2b=(0.2,) * 12))["overall"] == "NOT MET" and wc(cset(b_r2b=(0.0,) * 12, r4_r2b=(0.2,) * 12))["cells"][C1S]["state"] == "NOT MET")
check("C NOT MET: any one R4 row above 0.25, even with the median at 0", wc(cset(r4_r2b=(0.26,) + (0.0,) * 11))["overall"] == "NOT MET")
dnf_rows = cset()
dnf_rows[1] = crow(C1S, "R4", "42", 1, dnf=True)
check("C NOT MET: an R4 DNF row (a failed tail at 5 GB)", wc(dnf_rows)["cells"][C1S]["state"] == "NOT MET" and wc(dnf_rows)["overall"] == "NOT MET")
crash_rows = cset()
crash_rows[1] = crow(C1D, "R4", "42", 1, status="VOID-RC")
crash_rows[1]["cell"] = C1D
crash_rows = [r for i, r in enumerate(cset()) if i != 1] + [crow(C1S, "R4", "42", 1, status="NO_DATA")]
check("C NOT MET: an R4 crash row (VOID-RC or NO_DATA: never replaced, counts as a DNF)", wc(crash_rows)["cells"][C1S]["state"] == "NOT MET")
check("C: a B crash is replaced once under the cap and the replacement is the row read (no NOT MET, MET stands)",
      wc(cset() + [crow(C1S, "B", "42", 1, r2b=0.4)], )["cells"][C1S]["state"] == "MET" and wc([crow(C1S, "B", "42", 1, status="VOID-RC")] + cset()[1:] + [crow(C1S, "B", "42", 1, r2b=0.4)])["cells"][C1S]["n_b"] == 12)
check("C UNREAD: B shows no collapse (2 of 12 rows above 0.25, no DNF) even with R4 clean", wc(cset(b_r2b=(0.4, 0.4) + (0.0,) * 10))["overall"] == "UNREAD" and "B shows no collapse" in "; ".join(wc(cset(b_r2b=(0.4, 0.4) + (0.0,) * 10))["cells"][C1S]["reasons"]))
check("C: a B DNF row alone shows the collapse", wc([r if not (r["arm"] == "B" and r["seed"] == "42" and r["rep"] == 1 and r["cell"] == C1S) else crow(C1S, "B", "42", 1, dnf=True) for r in cset(b_r2b=(0.0,) * 12)])["cells"][C1S]["b_collapse"])
check("C UNREAD: the latched minimum on only 2 of 12 R4 rows", wc(cset(qmin=(300, 300) + (900,) * 10))["overall"] == "UNREAD")
check("C: the latched minimum on exactly 3 of 12 R4 rows holds, and qmin_us = 0 counts as a real latched sample", wc(cset(qmin=(300, 300, 500) + (900,) * 9))["overall"] == "MET" and wc(cset(qmin=(0, 0, 0) + (900,) * 9))["overall"] == "MET")
check("C UNREAD: one R4 row with qrn < 2 on an active leg (ProbeRtt not executed), or a qrn that was not read", wc(cset(qrn=(1,) + (3,) * 11))["overall"] == "UNREAD" and wc(cset(qrn=(None,) + (3,) * 11))["overall"] == "UNREAD")
inact = [r for r in cset() if not (r["cell"] == C1D and r["arm"] == "R4" and r["seed"] == "42" and r["rep"] == 1)] + [crow(C1D, "R4", "42", 1, qrn=(3, 0), active=(True, False))]
check("C: qrn is read per ACTIVE leg only (an inactive leg's qrn 0 does not fail the witness); an active leg's does", wc(inact)["cells"][C1D]["state"] == "MET" and wc([r for r in cset() if not (r["cell"] == C1D and r["arm"] == "R4" and r["seed"] == "42" and r["rep"] == 1)] + [crow(C1D, "R4", "42", 1, qrn=(3, 0))])["cells"][C1D]["state"] == "UNREAD")
check("the witness overall: MET iff MET at both cells, NOT MET if NOT MET at either, UNREAD otherwise (a cell with no rows is UNREAD)", wc(cset(cells=(C1S,)))["overall"] == "UNREAD" and wc(cset(cells=(C1S,)) + cset(r4_r2b=(0.3,) * 12, cells=(C1D,)))["overall"] == "NOT MET")
cap_rows = cset() + [crow(C1D, "R4", "7", 7 + i, status="VOID-WITNESS", mbps=None) for i in range(6)]
cap6 = wc([crow(C1S, "B", "42", 100 + i, status="VOID-WITNESS") for i in range(6)] + cset(), )
check("C: more than 4 voided slots makes C UNREAD (the cap), but a NOT MET outranks it", cap6["too_many"] and cap6["overall"] == "UNREAD" and wc([crow(C1S, "B", "42", 100 + i, status="VOID-WITNESS") for i in range(6)] + cset(r4_r2b=(0.3,) * 12))["overall"] == "NOT MET")
check("C: a cut C reads at the rows it reached: MET never comes from a cut, NOT MET evidence already seen survives it", wc(cset(), truncated=True)["overall"] == "UNREAD" and wc(cset(r4_r2b=(0.3,) * 12), truncated=True)["overall"] == "NOT MET")
check("C: a STOP withholds MET and never masks a NOT MET", wc(cset(), stopped=True)["overall"] == "UNREAD" and wc(cset(r4_r2b=(0.3,) * 12), stopped=True)["overall"] == "NOT MET")
voidR4 = [r for r in cset() if not (r["cell"] == C1S and r["arm"] == "R4" and r["seed"] == "42" and r["rep"] == 1)] + [crow(C1S, "R4", "42", 1, status="VOID-WITNESS")]
check("C: an unreplaced void row is UNREAD (the slot has no valid row), never read as evidence", wc(voidR4)["cells"][C1S]["state"] == "UNREAD")
out = []
rc.report_c([led(cset(), "c1.log")], out.append)
txt = "\n".join(out)
check("the C report prints R2b per row, the collapse and exposure lines, 5 GB goodput R4/B, the tail clause, R2a, the R4 gauges, the discriminating-power line (0.82 / 0.93 / 0.76) and the WITNESS69C line",
      "WITNESS69C MET" in txt and "R2B69C c1s-400 B:" in txt and "COLLAPSE69C c1s-400" in txt and "EXPOSURE69C c1d-400" in txt and "GOODPUT69C c1s-400" in txt and "TAIL69C c1d-400" in txt and "R2A69C c1d-400 R4 leg1" in txt and "R4GAUGE69C c1s-400 leg0" in txt
      and "POWER69C" in txt and "= 0.82 at c1s" in txt and "0.93 at c1d" in txt and "both cells read with probability 0.76" in txt, txt[-1200:])
check("the discriminating power is binomial: P(>= 3 of 12) = 0.82 at p = 4/12 and 0.93 at p = 5/12", round(rc._binom_ge(12, 3, 4 / 12), 2) == 0.82 and round(rc._binom_ge(12, 3, 5 / 12), 2) == 0.93)

# ── stage D: the trigger (section 6) ──
check("trigger: FIRED iff r - 1 > max(0.03, q)", rc.trigger_d(0.08, 0.0385) == "FIRED" and rc.trigger_d(0.031, 0.01) == "FIRED" and rc.trigger_d(0.14, 0.0744) == "FIRED" and rc.trigger_d(0.05, 0.06) == "UNRESOLVED")
check("trigger: NOT FIRED iff r - 1 <= 0.03 and q <= 0.03; UNRESOLVED otherwise (a cost between 3 % and q, or a resolution above 3 %)",
      rc.trigger_d(0.02, 0.02) == "NOT FIRED" and rc.trigger_d(0.03, 0.03) == "NOT FIRED" and rc.trigger_d(-0.01, 0.0) == "NOT FIRED" and rc.trigger_d(0.02, 0.04) == "UNRESOLVED" and rc.trigger_d(0.04, 0.05) == "UNRESOLVED" and rc.trigger_d(None, 0.01) == "UNREAD")
# 69b RT's twelve B rows (docs/l1-raw/hoff69/69b/rt/ld.log, DIAG on): cpu_cli/GB and cpu_srv/GB by seed; the registration's resolution basis q95 |x| 0.0385 and 0.0744
RT_B_CLI = {"42": [121.7, 129.4, 122.9, 132.8, 125.0, 122.0], "7": [129.3, 129.0, 124.4, 136.4, 127.4, 129.6]}
RT_B_SRV = {"42": [90.7, 104.7, 95.6, 105.4, 99.2, 91.5], "7": [101.7, 98.4, 94.8, 112.0, 98.0, 103.6]}
check("the half-per-seed q95 |x| reproduces the registration's resolution basis on 69b RT's B rows: 0.0385 (cpu_cli) and 0.0744 (cpu_srv)", abs(rc.q95_halfsplits(RT_B_CLI) - 0.0385) < 0.0005 and abs(rc.q95_halfsplits(RT_B_SRV) - 0.0744) < 0.0005, (rc.q95_halfsplits(RT_B_CLI), rc.q95_halfsplits(RT_B_SRV)))
check("q95 needs at least two rows per seed (else None: UNREAD)", rc.q95_halfsplits({"42": [1.0], "7": [1.0, 2.0]}) is None and rc.q95_halfsplits({}) is None)
check("the rank-sum p is 69b's permutation readout (two-sided, mid-ranks, 20 000 draws, seed 12): clearly separated samples read 1 / 20 001, identical samples 1.0, an empty sample None",
      abs(rc.ranksum_p([1.0, 2, 3, 4, 5, 6], [10.0, 11, 12, 13, 14, 15]) - 0.002) < 0.003 and rc.ranksum_p([1.0] * 6, [1.0] * 6) == 1.0 and rc.ranksum_p([], [1.0]) is None
      and rc.ranksum_p([float(i) for i in range(12)], [100.0 + i for i in range(12)]) == 1 / 20001)


def drow(arm, seed, rep, cli_gb, srv_gb, mbps=70.0, status="LIVE"):
    return prow(C2, arm, seed, rep, status=status, mbps=mbps, cpu_cli=cli_gb * 0.1, cpu_srv=srv_gb * 0.1, bytes=100000000)      # cpu / GB = cpu * 10 for 100 MB


def dset(b_cli, b_srv, z_cli, z_srv, n=12):
    rows = []
    for k in range(n):
        seed, rep = ("42", "7")[k % 2], k // 2 + 1
        for arm, c, sv in (("Boff", b_cli, b_srv), ("Zoff", z_cli, z_srv), ("Bon", b_cli * 1.0, b_srv), ("Zon", z_cli * 1.0, z_srv)):
            j = (k % 5 - 2) * 0.004
            rows.append(drow(arm, seed, rep, c * (1 + j), sv * (1 + j)))
    return rows


def trig(rows):
    out = []
    rc.report_d([led(rows, "d%d.log" % random.randint(0, 10 ** 9))], out.append)
    return out


o = trig(dset(100.0, 100.0, 108.0, 114.0))
check("D FIRED: Z-off / B-off at +8 % and +14 % against a q of about 0.01: the clause lines print r, q and the rank-sum p, and the overall line reads FIRED",
      "TRIGGER69D FIRED" in "\n".join(o) and any(x.startswith("TRIGGER69D-CLAUSE cpu_cli/GB: r = Z-off/B-off median 1.08") and "rank-sum p" in x and x.endswith("-> FIRED") for x in o), o[-6:])
o = trig(dset(100.0, 100.0, 101.0, 100.0))
check("D NOT FIRED: Z-off / B-off at +1 % and 0 % with q <= 0.03", "TRIGGER69D NOT FIRED" in "\n".join(o), o[-4:])
o = trig(dset(100.0, 100.0, 104.0, 100.0))
check("D UNRESOLVED: a +4 % cost against a q of about 0.01 is still FIRED (r - 1 > max(0.03, q)); a cost between 3 % and a larger q is UNRESOLVED", "TRIGGER69D FIRED" in "\n".join(o))
noisy = []
for k in range(12):
    seed, rep = ("42", "7")[k % 2], k // 2 + 1
    j = (k % 6 - 2.5) * 0.04
    noisy += [drow("Boff", seed, rep, 100.0 * (1 + j), 100.0 * (1 + j)), drow("Zoff", seed, rep, 105.0 * (1 + 0.5 * j), 100.0 * (1 + 0.5 * j)), drow("Bon", seed, rep, 100.0, 100.0), drow("Zon", seed, rep, 108.0, 100.0)]
o = trig(noisy)
check("D UNRESOLVED: a +5 % median against a B-off resolution above 5 % is sent to the owner with the numbers", "TRIGGER69D UNRESOLVED" in "\n".join(o) and "sent to the owner" in "\n".join(o), o[-5:])
o = trig(dset(100.0, 100.0, 108.0, 114.0, n=2))
check("D UNREAD: fewer than 4 rows on an arm (a cut D reads at the rows it reached, but no trigger from nothing)", "TRIGGER69D UNREAD" in "\n".join(o))
o = trig(dset(100.0, 100.0, 108.0, 114.0))
check("D prints the arms' medians, Z/B off and on, and the counter price (Z/B on against Z/B off)", any(x.startswith("RATIO69D Z/B off cpu_cli/GB") for x in o) and any(x.startswith("RATIO69D Z/B on cpu_srv/GB") for x in o) and any(x.startswith("COUNTER69D cpu_cli/GB") for x in o) and any(x.startswith("READ69D Boff cpu_cli/GB n=12") for x in o))
capd = dset(100.0, 100.0, 108.0, 114.0) + [drow("Zoff", str(500 + i), 1, 1.0, 1.0, status="VOID-WITNESS") for i in range(6)]
o = trig(capd)
check("D: more than 4 voided slots makes D UNREAD (the cap)", "TRIGGER69D UNREAD" in "\n".join(o) and "CAP69D 6 voided slots" in "\n".join(o), o[-4:])
check("s69_report routes the plans 69cc and 69cd to the 69c reports (no 69b stage tables)", s69_report.report.__code__.co_names.count("s69c_report") >= 1)

# ── the ladder (section 4) ──


def grow(cell, arm, seed, rep, mbps=100.0, r2b=0.0, wrtt=10.0, status="LIVE", dnf=False):
    n = 2 if cell == C8 else 1
    legs = [{"active_n": 300, "r2a": 0, "r2b": r2b, "B_med": 0, "wrtt_med": wrtt, "rtt_med": 5.0, "dgq_full": 0, "dgev": 0, "bdp": 125000} for _ in range(n)]
    return {"cell": cell, "arm": arm, "seed": seed, "rep": rep, "status": status, "dnf": dnf, "mbps": mbps, "store": "def", "b48": {"r2b": r2b, "legs": legs, "qcc": [], "span_s": 50.0}, "problems": []}


def gset(cand_r2b=0.0, cand_mbps=100.0, cand_wrtt=10.0, base_mbps=100.0, base_wrtt=100.0, cand_low=None):
    rows = []
    for cell in (C2, C8):
        for k in range(12):
            seed, rep = ("42", "7")[k % 2], k // 2 + 1
            rows.append(grow(cell, "BASE", seed, rep, mbps=base_mbps, wrtt=base_wrtt))
            m = cand_mbps if not (cand_low and k == 0) else cand_low
            rows.append(grow(cell, "CAND", seed, rep, mbps=m, r2b=cand_r2b, wrtt=cand_wrtt))
    return rows


def lad(g3rows, gate_pass=True, prest=0.2, crows=None, cut=False):
    o = []
    label = rc.ladder_eval(g3rows, gate_pass, prest, crows, cut, o.append)
    return label, o


def cl(r2b=0.0, mbps=1000.0, low=None):
    rows = []
    for cell in (C1S, C1D):
        for k in range(12):
            rows.append(crow(cell, "R4", ("42", "7")[k % 2], k // 2 + 1, r2b=r2b, mbps=low if (low and k == 0) else mbps))
    return rows


check("ladder with C: PROMOTE-ELIGIBLE (G3 PASS, tails hold at all four cells, R2b low)", lad(gset(), True, 0.2, cl())[0] == "PROMOTE-ELIGIBLE")
check("ladder with C: NOT-CONTROLLED from C's R4 rows at c1 (median above 0.05), outranking everything", lad(gset(), True, 0.2, cl(r2b=0.2))[0] == "NOT-CONTROLLED")
check("ladder: NOT-CONTROLLED from G3's R4 rows at c2 / c8 alone, with C absent", lad(gset(cand_r2b=0.2), True, 0.2, None)[0] == "NOT-CONTROLLED")
check("ladder with C: CONTROLLED-WITH-COST (G3 fails, p_rest (v2) > 0.05, goodput >= 0.9 x B, wrtt <= 0.7 x B, tails hold)", lad(gset(cand_mbps=95.0), False, 0.2, cl())[0] == "CONTROLLED-WITH-COST")
check("ladder with C: REGRESSION when step 3 fails (p_rest <= 0.05; goodput below 0.9 x B; wrtt above 0.7 x B)", lad(gset(), False, 0.04, cl())[0] == "REGRESSION" and lad(gset(cand_mbps=80.0), False, 0.2, cl())[0] == "REGRESSION" and lad(gset(cand_wrtt=90.0), False, 0.2, cl())[0] == "REGRESSION")
check("ladder with C: a tail failure at a c1 cell (R4's lowest row under 0.8 x its median) takes PROMOTE-ELIGIBLE away, and CONTROLLED-WITH-COST too", lad(gset(), True, 0.2, cl(low=500.0))[0] == "REGRESSION")
check("ladder, C absent: REGRESSION is printed only where step 3 fails on G3's rows alone (a c2 / c8 condition fails), otherwise LADDER INCOMPLETE (C cut or absent)",
      lad(gset(cand_mbps=80.0), False, 0.2, None)[0] == "REGRESSION" and lad(gset(), False, 0.04, None)[0] == "REGRESSION" and lad(gset(), True, 0.2, None)[0] == "LADDER INCOMPLETE (C cut or absent)" and lad(gset(cand_mbps=95.0), False, 0.2, None)[0] == "LADDER INCOMPLETE (C cut or absent)")
check("ladder, C absent: never PROMOTE-ELIGIBLE or CONTROLLED-WITH-COST", all(lad(g, gp, 0.2, None)[0] not in ("PROMOTE-ELIGIBLE", "CONTROLLED-WITH-COST") for g in (gset(), gset(cand_mbps=95.0)) for gp in (True, False)))
check("ladder, C cut: the c1 parts read UNREAD (no PROMOTE-ELIGIBLE / CONTROLLED-WITH-COST from a cut C) but NOT-CONTROLLED evidence already seen stands", lad(gset(), True, 0.2, cl(), True)[0] == "LADDER INCOMPLETE (C cut or absent)" and lad(gset(), True, 0.2, cl(r2b=0.3), True)[0] == "NOT-CONTROLLED")
check("ladder: a G3 STOP / non-PASS gate takes step 2 away; a DNF R4 row at c2 counts 0 in the tail clause", lad(gset(), False, 0.2, cl())[0] != "PROMOTE-ELIGIBLE" and lad(gset(cand_low=1.0), True, 0.2, cl())[0] != "PROMOTE-ELIGIBLE")
check("ladder: an unread p_rest (None) leaves step 3 unread, never CONTROLLED-WITH-COST", lad(gset(cand_mbps=95.0), False, None, cl())[0] != "CONTROLLED-WITH-COST")
label, o = lad(gset(), True, 0.2, None)
check("the ladder prints each step and ends in one LADDER69C label line", o[-1] == "LADDER69C " + label and any(x.startswith("  1. R2b c2-100") for x in o) and any(x.startswith("  2. PROMOTE-ELIGIBLE") for x in o) and any(x.startswith("  3. CONTROLLED-WITH-COST") for x in o))
check("tri_and: False beats None, None beats True", rc.tri_and(True, None) is None and rc.tri_and(None, False) is False and rc.tri_and(True, True) is True)

# ── G3's report: Z/B, R4/Z, the family split and p_rest (both) on a small ledger ──
check("the family split names are the registered ones (CPU-only 8, non-CPU 14, all but c2 goodput 21) and exclude exactly the clauses they name",
      [n for n, _ in rc.FAMILIES] == ["CPU-only (8)", "non-CPU (14)", "all but c2 goodput (21)"] and rc.FAMILIES[0][1] == ("goodput", "lag_E_cli", "lag_E_srv", "inorder_delay_mean") and rc.FAMILIES[1][1] == ("cpu_cli/GB", "cpu_srv/GB") and rc.FAMILIES[2][1] == (("c2-100", "goodput"),))
defs_n = {c: [d[0] for d in pb.clause_defs(c, "v2")] for c, _ in pb.CELLS_GUARD}
check("clause counts: v2 scores 22 clauses; the CPU-only family keeps 8, non-CPU 14, all-but-c2-goodput 21, p_rest (v2) 20", sum(len(v) for v in defs_n.values()) == 22
      and sum(1 for c, v in defs_n.items() for n in v if n in ("cpu_cli/GB", "cpu_srv/GB")) == 8 and sum(1 for c, v in defs_n.items() for n in v if n not in ("cpu_cli/GB", "cpu_srv/GB")) == 14
      and sum(1 for c, v in defs_n.items() for n in v if (c, n) not in b48.REST_EXCLUDE) == 20)
check("the echo constants and CRASH agree with the scorer's", plan69.CRASH == s.CRASH and rc.R2B_MEDIAN_MAX == 0.05 and rc.R2B_ROW_MAX == 0.25 and rc.QMIN_LATCH_US == 500 and rc.QRN_MIN == 2)

# ── review 2: G3 scores its P38 family on ld.log + repl.log only; an abort token in the Z replacement run's ledger must not mask a FAIL ──
seen = []
_old_sg, _old_g3 = pp._score_guard, rc.g3_report


def _fake_guard(paths, out, cs, rows_fn=None):
    seen.append(list(paths))
    return {"gate": "FAIL"}


pp._score_guard, rc.g3_report = _fake_guard, lambda *a, **k: None
try:
    ld = os.path.join(tmp, "g3ld.log")
    rz = os.path.join(tmp, "replz.log")
    open(ld, "w").write("P38ROW " + json.dumps({"cell": C2, "arm": "CAND", "seed": "42", "rep": 1, "status": "LIVE", "store": "def", "problems": [], "dnf": False, "void69": [], "stop69": []}) + "\nLD-BATTERY-DONE tag=ld blocks=12\n")
    open(rz, "w").write("ABORT-SHA start: x != y -- battery stopped\nABORT-LOCK held\n")
    o3 = []
    s.score69g([ld, os.path.join(tmp, "repl.log"), rz], o3.append, "g3")
finally:
    pp._score_guard, rc.g3_report = _old_sg, _old_g3
check("G3: an ABORT-SHA / ABORT-LOCK line in replz.log (the Z replacement run) does not make GATE-69G3 UNSCOREABLE: the P38 family is scored on ld.log + repl.log only, a FAIL stays a FAIL",
      seen and all(os.path.basename(x) != "replz.log" for x in seen[0]) and [x for x in o3 if x.startswith("GATE-69G3")][-1].startswith("GATE-69G3 FAIL"), (seen, o3[-2:]))
# N1: a cut G3 reads the ladder's goodput and wrtt conditions UNREAD below the design
short = [r for r in gset(cand_mbps=80.0) if r["seed"] == "42" and r["rep"] == 1]
check("ladder: a cut G3 (rows below the design) reads step 3's goodput and wrtt conditions UNREAD: never REGRESSION from partial rows",
      lad(short, False, 0.2, None)[0] == "LADDER INCOMPLETE (C cut or absent)" and lad(gset(cand_mbps=80.0), False, 0.2, None)[0] == "REGRESSION")
check("the envelope's scorer gets LD_BASE_SHA (score.txt names the pinned BASE, not 4926822)", rd("loopdiag_p69.sh").count('LD_BASE_SHA="${P69PIN[BASE]:-}" python3 ./s69_score.py "${scr[@]}"') == 2)

try:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
except OSError:
    pass
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
